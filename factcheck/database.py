"""SQLite repository for analyses and intermediate pipeline artifacts."""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from factcheck.schemas import (
    AnalysisRequest,
    ArticleReport,
    Claim,
    ClaimVerdict,
    EvidenceDocument,
    EvidencePassage,
    JobStatus,
    PipelineResult,
    SearchQuery,
    SearchResult,
)
from factcheck.utils import now_iso


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS analyses (
    analysis_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    article_text TEXT NOT NULL,
    source_url TEXT,
    language TEXT NOT NULL,
    max_claims INTEGER NOT NULL,
    search_depth TEXT NOT NULL,
    freshness_days INTEGER,
    excluded_domains_json TEXT NOT NULL,
    status TEXT NOT NULL,
    risk_level TEXT,
    risk_score REAL,
    overall_verdict TEXT,
    report_json TEXT,
    runtime_seconds REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT NOT NULL,
    analysis_id TEXT NOT NULL,
    original_text TEXT NOT NULL,
    normalized_claim TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    entities_json TEXT NOT NULL,
    numbers_json TEXT NOT NULL,
    time_scope TEXT,
    location_scope TEXT,
    checkability_score REAL NOT NULL,
    importance_score REAL NOT NULL,
    priority_score REAL NOT NULL,
    is_sensitive_domain INTEGER NOT NULL,
    ignored_reason TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, claim_id)
);
CREATE TABLE IF NOT EXISTS search_queries (
    query_id TEXT NOT NULL,
    analysis_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    query TEXT NOT NULL,
    query_type TEXT NOT NULL,
    language TEXT NOT NULL,
    must_include_terms_json TEXT NOT NULL,
    freshness_days INTEGER,
    rationale TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, query_id)
);
CREATE TABLE IF NOT EXISTS search_results (
    result_id TEXT NOT NULL,
    analysis_id TEXT NOT NULL,
    query_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    snippet TEXT NOT NULL,
    published_at TEXT,
    rank INTEGER NOT NULL,
    provider TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_score REAL NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, result_id)
);
CREATE TABLE IF NOT EXISTS evidence_documents (
    doc_id TEXT NOT NULL,
    analysis_id TEXT NOT NULL,
    result_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    fetch_status TEXT NOT NULL,
    error_message TEXT,
    source_type TEXT NOT NULL,
    source_score REAL NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, doc_id)
);
CREATE TABLE IF NOT EXISTS evidence_passages (
    passage_id TEXT NOT NULL,
    analysis_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    text TEXT NOT NULL,
    start_char INTEGER NOT NULL,
    end_char INTEGER NOT NULL,
    bm25_score REAL NOT NULL,
    source_score REAL NOT NULL,
    freshness_score REAL NOT NULL,
    query_match_score REAL NOT NULL,
    final_rank_score REAL NOT NULL,
    rank INTEGER NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, passage_id)
);
CREATE TABLE IF NOT EXISTS verdicts (
    analysis_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    stance_label TEXT NOT NULL,
    confidence REAL NOT NULL,
    fact_explanation TEXT NOT NULL,
    reasoning_summary TEXT NOT NULL,
    evidence_used_json TEXT NOT NULL,
    supporting_points_json TEXT NOT NULL,
    contradicting_points_json TEXT NOT NULL,
    uncertain_points_json TEXT NOT NULL,
    numeric_check_json TEXT NOT NULL,
    recommended_user_action TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (analysis_id, claim_id)
);
CREATE TABLE IF NOT EXISTS logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL,
    level TEXT NOT NULL,
    module TEXT NOT NULL,
    message TEXT NOT NULL,
    payload_json TEXT,
    created_at TEXT NOT NULL
);
"""


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


class Repository:
    """SQLite-backed repository for the full analysis lifecycle."""

    def __init__(self, database_path: str | Path = "data/factcheck.sqlite3") -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def create_analysis(self, request: AnalysisRequest) -> str:
        analysis_id = str(uuid.uuid4())
        now = now_iso()
        title = request.title or "未命名事实核查任务"
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO analyses (
                    analysis_id, title, article_text, source_url, language, max_claims,
                    search_depth, freshness_days, excluded_domains_json, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    title,
                    request.article_text,
                    request.source_url,
                    _enum_value(request.language),
                    request.max_claims,
                    _enum_value(request.search_depth),
                    request.freshness_days,
                    _json(request.excluded_domains),
                    JobStatus.PENDING.value,
                    now,
                    now,
                ),
            )
        return analysis_id

    def update_status(self, analysis_id: str, status: JobStatus, message: str | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE analyses SET status = ?, updated_at = ? WHERE analysis_id = ?",
                (status.value, now_iso(), analysis_id),
            )
        if message:
            self.log(analysis_id, "info", "database", message)

    def save_claims(self, analysis_id: str, claims: list[Claim]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO claims VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.claim_id,
                        analysis_id,
                        c.original_text,
                        c.normalized_claim,
                        _enum_value(c.claim_type),
                        _json(c.entities),
                        _json(c.numbers),
                        c.time_scope,
                        c.location_scope,
                        c.checkability_score,
                        c.importance_score,
                        c.priority_score,
                        int(c.is_sensitive_domain),
                        c.ignored_reason,
                        now,
                    )
                    for c in claims
                ],
            )

    def save_queries(self, analysis_id: str, queries: list[SearchQuery]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO search_queries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        q.query_id,
                        analysis_id,
                        q.claim_id,
                        q.query,
                        _enum_value(q.query_type),
                        _enum_value(q.language),
                        _json(q.must_include_terms),
                        q.freshness_days,
                        q.rationale,
                        now,
                    )
                    for q in queries
                ],
            )

    def save_search_results(self, analysis_id: str, results: list[SearchResult]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO search_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        r.result_id,
                        analysis_id,
                        r.query_id,
                        r.claim_id,
                        r.title,
                        r.url,
                        r.domain,
                        r.snippet,
                        r.published_at,
                        r.rank,
                        _enum_value(r.provider),
                        _enum_value(r.source_type),
                        r.source_score,
                        now,
                    )
                    for r in results
                ],
            )

    def save_documents(self, analysis_id: str, docs: list[EvidenceDocument]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO evidence_documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        d.doc_id,
                        analysis_id,
                        d.result_id,
                        d.claim_id,
                        d.url,
                        d.domain,
                        d.title,
                        d.text,
                        d.published_at,
                        d.fetched_at,
                        _enum_value(d.fetch_status),
                        d.error_message,
                        _enum_value(d.source_type),
                        d.source_score,
                        d.content_hash,
                        now,
                    )
                    for d in docs
                ],
            )

    def save_passages(self, analysis_id: str, passages: list[EvidencePassage]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO evidence_passages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        p.passage_id,
                        analysis_id,
                        p.doc_id,
                        p.claim_id,
                        p.text,
                        p.start_char,
                        p.end_char,
                        p.bm25_score,
                        p.source_score,
                        p.freshness_score,
                        p.query_match_score,
                        p.final_rank_score,
                        p.rank,
                        p.url,
                        p.title,
                        now,
                    )
                    for p in passages
                ],
            )

    def save_verdicts(self, analysis_id: str, verdicts: list[ClaimVerdict]) -> None:
        now = now_iso()
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO verdicts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        analysis_id,
                        v.claim_id,
                        _enum_value(v.stance_label),
                        v.confidence,
                        v.fact_explanation,
                        v.reasoning_summary,
                        _json(v.evidence_used),
                        _json(v.supporting_points),
                        _json(v.contradicting_points),
                        _json(v.uncertain_points),
                        _json(v.numeric_check),
                        v.recommended_user_action,
                        now,
                    )
                    for v in verdicts
                ],
            )

    def finalize_analysis(self, analysis_id: str, report: ArticleReport) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE analyses
                SET status = ?, risk_level = ?, risk_score = ?, overall_verdict = ?,
                    report_json = ?, runtime_seconds = ?, updated_at = ?
                WHERE analysis_id = ?
                """,
                (
                    JobStatus.SUCCEEDED.value,
                    _enum_value(report.risk_level),
                    report.risk_score,
                    report.overall_verdict,
                    report.model_dump_json(),
                    report.runtime_seconds,
                    now_iso(),
                    analysis_id,
                ),
            )

    def fail_analysis(self, analysis_id: str, module: str, message: str) -> None:
        redacted = self._redact(message)
        with self.connect() as conn:
            conn.execute(
                "UPDATE analyses SET status = ?, updated_at = ? WHERE analysis_id = ?",
                (JobStatus.FAILED.value, now_iso(), analysis_id),
            )
        self.log(analysis_id, "error", module, redacted)

    def log(self, analysis_id: str, level: str, module: str, message: str, payload: Any | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO logs (analysis_id, level, module, message, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (analysis_id, level, module, self._redact(message), _json(payload) if payload is not None else None, now_iso()),
            )

    def list_recent_analyses(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT analysis_id, title, status, risk_level, risk_score, runtime_seconds, created_at, updated_at
                FROM analyses ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def load_export_json(self, analysis_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT report_json FROM analyses WHERE analysis_id = ?", (analysis_id,)).fetchone()
        if not row or not row["report_json"]:
            return None
        return json.loads(row["report_json"])

    def save_pipeline_result(self, result: PipelineResult) -> None:
        if result.claims:
            self.save_claims(result.analysis_id, result.claims)
        if result.queries:
            self.save_queries(result.analysis_id, result.queries)
        if result.search_results:
            self.save_search_results(result.analysis_id, result.search_results)
        if result.evidence_documents:
            self.save_documents(result.analysis_id, result.evidence_documents)
        if result.evidence_passages:
            self.save_passages(result.analysis_id, result.evidence_passages)
        if result.verdicts:
            self.save_verdicts(result.analysis_id, result.verdicts)
        if result.article_report:
            self.finalize_analysis(result.analysis_id, result.article_report)

    @staticmethod
    def _redact(message: str) -> str:
        redacted = message
        for token in ("OPENAI_API_KEY", "TAVILY_API_KEY", "DEEPSEEK-V4-API"):
            redacted = redacted.replace(token, f"{token[:3]}***")
        return redacted

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.config import Settings
from factcheck.pipeline import FactCheckPipeline
from factcheck.schemas import AnalysisRequest, JobStatus, PipelineResult, StanceLabel


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _test_database_path() -> Path:
    path = PROJECT_ROOT / "data" / "test_runs" / f"{uuid4().hex}.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_mock_pipeline_runs_full_offline_flow_without_real_llm_or_internet() -> None:
    database_path = _test_database_path()
    settings = Settings(
        DATABASE_PATH=str(database_path),
        SEARCH_PROVIDER="mock",
        OPENAI_API_KEY=None,
        TAVILY_API_KEY=None,
    )
    pipeline = FactCheckPipeline(settings=settings, use_mock=True)
    request = AnalysisRequest(
        article_text=(
            "示例文章称，某种食品三天内可以完全预防某疾病。"
            "该说法涉及健康领域，应通过公开证据谨慎核查。"
        ),
        title="Mock 离线事实核查",
        search_depth="quick",
        max_claims=3,
    )
    progress_events: list[tuple[str, float]] = []

    result = pipeline.run(request, progress_callback=lambda message, ratio: progress_events.append((message, ratio)))

    assert isinstance(result, PipelineResult)
    assert result.status == JobStatus.SUCCEEDED
    assert result.article_report is not None
    assert result.claims
    assert result.queries
    assert result.search_results
    assert result.evidence_documents
    assert result.evidence_passages
    assert result.verdicts
    assert result.article_report.claim_count == len(result.claims)
    assert result.article_report.claim_reports == result.verdicts
    assert progress_events
    assert progress_events[-1][1] == 1.0


def test_mock_pipeline_keeps_verdicts_evidence_grounded() -> None:
    database_path = _test_database_path()
    settings = Settings(DATABASE_PATH=str(database_path), SEARCH_PROVIDER="mock")
    pipeline = FactCheckPipeline(settings=settings, use_mock=True)
    request = AnalysisRequest(
        article_text="示例新闻声称，2024年示例地区某项公共服务覆盖率达到99%，但没有给出来源。",
        title="证据链检查",
        search_depth="quick",
    )

    result = pipeline.run(request)
    passage_ids = {passage.passage_id for passage in result.evidence_passages}

    for verdict in result.verdicts:
        assert verdict.fact_explanation
        assert verdict.reasoning_summary
        assert set(verdict.evidence_used).issubset(passage_ids)
        if verdict.stance_label in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE}:
            assert verdict.confidence <= 0.55

    exported = result.to_export_dict()
    for key in (
        "claims",
        "queries",
        "search_results",
        "evidence_documents",
        "evidence_passages",
        "verdicts",
        "article_report",
    ):
        assert key in exported

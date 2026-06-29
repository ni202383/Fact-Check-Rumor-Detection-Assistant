from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.risk_scorer import RiskScorer
from factcheck.schemas import (
    AnalysisRequest,
    Claim,
    ClaimType,
    ClaimVerdict,
    EvidenceDocument,
    FetchStatus,
    RiskLevel,
    SourceType,
    StanceLabel,
    utc_now_iso,
)


def make_request() -> AnalysisRequest:
    return AnalysisRequest(
        article_text="示例文章称，2024年示例地区新能源占比达到50%，另一项健康声明也被广泛传播。",
        title="示例核查任务",
    )


def make_claim(claim_id: str, importance: float = 0.8, checkability: float = 0.9, sensitive: bool = False) -> Claim:
    return Claim(
        claim_id=claim_id,
        original_text=f"{claim_id} 原始声明文本包含可核查事实。",
        normalized_claim=f"{claim_id} 标准化声明",
        claim_type=ClaimType.HEALTH if sensitive else ClaimType.STATISTIC,
        entities=["示例地区"],
        numbers=["50%"],
        time_scope="2024年",
        location_scope="示例地区",
        checkability_score=checkability,
        importance_score=importance,
        priority_score=round(0.6 * importance + 0.4 * checkability, 4),
        is_sensitive_domain=sensitive,
    )


def make_verdict(claim_id: str, label: StanceLabel, confidence: float = 0.75) -> ClaimVerdict:
    evidence_used = [] if label in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE} else [f"P-{claim_id}"]
    return ClaimVerdict(
        claim_id=claim_id,
        stance_label=label,
        confidence=confidence,
        fact_explanation="基于公开证据形成的事实说明。",
        reasoning_summary="根据证据片段、来源和数字一致性给出该标签。",
        evidence_used=evidence_used,
        supporting_points=["存在相关公开资料"] if evidence_used else [],
        contradicting_points=[],
        uncertain_points=["证据数量有限"] if not evidence_used else [],
        recommended_user_action="阅读证据来源后再传播。",
    )


def make_document(
    doc_id: str,
    fetch_status: FetchStatus = FetchStatus.SUCCESS,
    source_type: SourceType = SourceType.OFFICIAL,
) -> EvidenceDocument:
    return EvidenceDocument(
        doc_id=doc_id,
        result_id=f"R-{doc_id}",
        claim_id="C001",
        url=f"https://example.gov.cn/{doc_id}",
        domain="example.gov.cn",
        title="示例官方公报",
        text="官方公报正文。",
        published_at="2025-01-10",
        fetched_at=utc_now_iso(),
        fetch_status=fetch_status,
        error_message=None if fetch_status == FetchStatus.SUCCESS else "timeout",
        source_type=source_type,
        source_score=0.95,
        content_hash=f"hash-{doc_id}",
    )


def test_risk_scorer_marks_unknown_when_evidence_is_mostly_insufficient() -> None:
    claims = [make_claim("C001"), make_claim("C002")]
    verdicts = [
        make_verdict("C001", StanceLabel.INSUFFICIENT_EVIDENCE, confidence=0.9),
        make_verdict("C002", StanceLabel.UNVERIFIABLE, confidence=0.4),
    ]

    report = RiskScorer().score(make_request(), "A001", claims, verdicts, [], runtime_seconds=1.234)

    assert report.risk_level == RiskLevel.UNKNOWN
    assert report.claim_count == 2
    assert report.stance_counts[StanceLabel.INSUFFICIENT_EVIDENCE.value] == 1
    assert any("证据" in item for item in report.limitations)


def test_risk_scorer_combines_refuted_and_misleading_into_high_or_critical_risk() -> None:
    claims = [make_claim("C001", importance=1.0), make_claim("C002", importance=0.8)]
    verdicts = [
        make_verdict("C001", StanceLabel.REFUTED),
        make_verdict("C002", StanceLabel.MISLEADING),
    ]
    documents = [make_document("D001"), make_document("D002", source_type=SourceType.MAINSTREAM_MEDIA)]

    report = RiskScorer().score(make_request(), "A002", claims, verdicts, documents, runtime_seconds=2.0)

    assert report.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert report.risk_score >= 75 or report.stance_counts[StanceLabel.REFUTED.value] == 1
    assert report.source_summary["source_count"] == 2
    assert report.source_summary["official_count"] == 1
    assert report.source_summary["media_count"] == 1


def test_risk_scorer_reports_fetch_failures_and_sensitive_domain_limitations() -> None:
    claims = [make_claim("C001", sensitive=True)]
    verdicts = [make_verdict("C001", StanceLabel.SUPPORTED)]
    documents = [make_document("D001", FetchStatus.TIMEOUT)]

    report = RiskScorer().score(make_request(), "A003", claims, verdicts, documents, runtime_seconds=0.5)

    assert report.source_summary["failed_fetch_count"] == 1
    assert any("医疗" in item or "专业" in item for item in report.limitations)
    assert report.risk_level == RiskLevel.LOW

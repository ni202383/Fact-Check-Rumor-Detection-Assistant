from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.schemas import (
    AnalysisRequest,
    ArticleReport,
    Claim,
    ClaimType,
    ClaimVerdict,
    EvidenceDocument,
    EvidencePassage,
    FetchStatus,
    JobStatus,
    Language,
    PipelineResult,
    RiskLevel,
    SearchDepth,
    SearchProviderName,
    SearchQuery,
    SearchQueryType,
    SearchResult,
    SourceType,
    StanceLabel,
    utc_now_iso,
)


def make_claim(**overrides: object) -> Claim:
    data = {
        "claim_id": "C001",
        "original_text": "2024年示例地区的新能源发电量占比达到50%。",
        "normalized_claim": "2024年示例地区新能源发电量占比为50%",
        "claim_type": ClaimType.STATISTIC,
        "entities": ["示例地区"],
        "numbers": ["2024", "50%"],
        "time_scope": "2024年",
        "location_scope": "示例地区",
        "checkability_score": 0.9,
        "importance_score": 0.8,
        "priority_score": 0.84,
        "is_sensitive_domain": False,
        "ignored_reason": None,
    }
    data.update(overrides)
    return Claim(**data)


def make_query(**overrides: object) -> SearchQuery:
    data = {
        "query_id": "Q001",
        "claim_id": "C001",
        "query": "2024年 示例地区 新能源发电量占比 50%",
        "query_type": SearchQueryType.PRECISE,
        "language": Language.ZH,
        "must_include_terms": ["示例地区", "50%"],
        "freshness_days": 365,
        "rationale": "直接核查声明中的年份、地点和比例。",
    }
    data.update(overrides)
    return SearchQuery(**data)


def make_result(**overrides: object) -> SearchResult:
    data = {
        "result_id": "R001",
        "query_id": "Q001",
        "claim_id": "C001",
        "title": "示例地区能源统计公报",
        "url": "https://example.gov.cn/report",
        "domain": "example.gov.cn",
        "snippet": "公报显示新能源占比为48%。",
        "published_at": "2025-01-10",
        "rank": 1,
        "provider": SearchProviderName.MOCK,
        "source_type": SourceType.OFFICIAL,
        "source_score": 0.95,
    }
    data.update(overrides)
    return SearchResult(**data)


def make_document(**overrides: object) -> EvidenceDocument:
    data = {
        "doc_id": "D001",
        "result_id": "R001",
        "claim_id": "C001",
        "url": "https://example.gov.cn/report",
        "domain": "example.gov.cn",
        "title": "示例地区能源统计公报",
        "text": "2024年示例地区新能源发电量占全部发电量的48%。",
        "published_at": "2025-01-10",
        "fetched_at": utc_now_iso(),
        "fetch_status": FetchStatus.SUCCESS,
        "error_message": None,
        "source_type": SourceType.OFFICIAL,
        "source_score": 0.95,
        "content_hash": "abc123",
    }
    data.update(overrides)
    return EvidenceDocument(**data)


def make_passage(**overrides: object) -> EvidencePassage:
    data = {
        "passage_id": "P001",
        "doc_id": "D001",
        "claim_id": "C001",
        "text": "2024年示例地区新能源发电量占全部发电量的48%。",
        "start_char": 0,
        "end_char": 28,
        "bm25_score": 0.8,
        "source_score": 0.95,
        "freshness_score": 0.9,
        "query_match_score": 0.85,
        "final_rank_score": 0.87,
        "rank": 1,
        "url": "https://example.gov.cn/report",
        "title": "示例地区能源统计公报",
    }
    data.update(overrides)
    return EvidencePassage(**data)


def make_verdict(**overrides: object) -> ClaimVerdict:
    data = {
        "claim_id": "C001",
        "stance_label": StanceLabel.PARTIALLY_SUPPORTED,
        "confidence": 0.72,
        "fact_explanation": "证据显示存在相近比例，但与原文50%的表述略有差异。",
        "reasoning_summary": "官方来源给出的比例为48%，与声明数值接近但不完全一致。",
        "evidence_used": ["P001"],
        "supporting_points": ["证据确认2024年存在新能源发电占比数据。"],
        "contradicting_points": ["证据数值为48%，不是50%。"],
        "uncertain_points": [],
        "numeric_check": {
            "detected_numbers": ["2024年", "50%"],
            "matched_numbers": ["2024年"],
            "mismatched_numbers": ["50% 与 48% 存在轻微差异"],
            "unit_issues": [],
        },
        "recommended_user_action": "引用时应保留来源中的精确比例。",
    }
    data.update(overrides)
    return ClaimVerdict(**data)


def test_required_enums_keep_documented_values() -> None:
    assert {item.value for item in Language} == {"auto", "zh", "en", "mixed"}
    assert "health" in {item.value for item in ClaimType}
    assert {item.value for item in SearchDepth} == {"quick", "standard", "deep"}
    assert "source_context" in {item.value for item in SearchQueryType}
    assert "mock" in {item.value for item in SearchProviderName}
    assert "blocked" in {item.value for item in FetchStatus}
    assert "official" in {item.value for item in SourceType}
    assert "insufficient_evidence" in {item.value for item in StanceLabel}
    assert "unknown" in {item.value for item in RiskLevel}
    assert "failed" in {item.value for item in JobStatus}


def test_analysis_request_validates_bounds_and_normalizes_domains() -> None:
    request = AnalysisRequest(
        article_text="示例新闻称，2024年示例地区新能源发电量占比达到50%，并引发公众讨论。",
        excluded_domains="Example.COM, news.example.org",
        max_claims=3,
    )

    assert request.article_text.startswith("示例新闻")
    assert request.excluded_domains == ["example.com", "news.example.org"]

    short_request = AnalysisRequest(article_text="太短")
    assert short_request.article_text == "太短"

    with pytest.raises(ValidationError):
        AnalysisRequest(article_text="   ")

    AnalysisRequest(article_text="测" * 11999)

    with pytest.raises(ValidationError):
        AnalysisRequest(article_text="测" * 12000)

    with pytest.raises(ValidationError):
        AnalysisRequest(
            article_text="这是一段足够长的文本，用于触发 max_claims 边界测试。",
            max_claims=16,
        )


def test_core_models_are_serializable_and_traceable() -> None:
    request = AnalysisRequest(article_text="示例新闻称，2024年示例地区新能源发电量占比达到50%，并引发公众讨论。")
    claim = make_claim()
    query = make_query()
    result = make_result()
    document = make_document()
    passage = make_passage()
    verdict = make_verdict()
    report = ArticleReport(
        analysis_id="A001",
        title="示例报告",
        overall_verdict="整体存在轻微数字差异，需要谨慎引用。",
        risk_level=RiskLevel.MEDIUM,
        risk_score=40.0,
        summary="发现一条部分支持的声明。",
        claim_count=1,
        stance_counts={StanceLabel.PARTIALLY_SUPPORTED.value: 1},
        claim_reports=[verdict],
        source_summary={"source_count": 1, "domains": ["example.gov.cn"]},
        limitations=[],
        created_at=utc_now_iso(),
        runtime_seconds=0.1,
    )
    pipeline_result = PipelineResult(
        analysis_id="A001",
        request=request,
        claims=[claim],
        queries=[query],
        search_results=[result],
        evidence_documents=[document],
        evidence_passages=[passage],
        verdicts=[verdict],
        article_report=report,
        status=JobStatus.SUCCEEDED,
    )

    exported = pipeline_result.to_export_dict()

    assert exported["claims"][0]["claim_id"] == "C001"
    assert exported["queries"][0]["claim_id"] == "C001"
    assert exported["search_results"][0]["query_id"] == "Q001"
    assert exported["evidence_documents"][0]["result_id"] == "R001"
    assert exported["evidence_passages"][0]["doc_id"] == "D001"
    assert exported["verdicts"][0]["evidence_used"] == ["P001"]
    assert exported["article_report"]["claim_count"] == 1


def test_claim_priority_and_sensitive_domain_are_enforced() -> None:
    claim = make_claim(
        claim_type=ClaimType.HEALTH,
        checkability_score=0.5,
        importance_score=1.0,
        priority_score=0.0,
        is_sensitive_domain=False,
    )

    assert claim.priority_score == 0.8
    assert claim.is_sensitive_domain is True


def test_verdict_requires_evidence_for_evidence_based_labels_and_caps_insufficient_confidence() -> None:
    capped = ClaimVerdict(
        claim_id="C001",
        stance_label=StanceLabel.INSUFFICIENT_EVIDENCE,
        confidence=0.9,
        fact_explanation="证据不足，不能确认该说法。",
        reasoning_summary="没有足够证据，因此置信度应被限制。",
        evidence_used=[],
        recommended_user_action="等待更多来源。",
    )
    assert capped.confidence == 0.55

    with pytest.raises(ValidationError):
        ClaimVerdict(
            claim_id="C001",
            stance_label=StanceLabel.SUPPORTED,
            confidence=0.9,
            fact_explanation="不能在没有证据的情况下支持声明。",
            reasoning_summary="缺少证据引用。",
            evidence_used=[],
            recommended_user_action="不应传播。",
        )


def test_evidence_passage_rejects_invalid_offsets() -> None:
    with pytest.raises(ValidationError):
        make_passage(start_char=20, end_char=10)

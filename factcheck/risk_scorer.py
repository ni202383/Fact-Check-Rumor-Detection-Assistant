"""Article-level risk scoring and report assembly."""

from __future__ import annotations

from collections import Counter
from typing import Any

from factcheck.language_policy import output_language_for_text
from factcheck.schemas import (
    AnalysisRequest,
    ArticleReport,
    Claim,
    ClaimVerdict,
    EvidenceDocument,
    FetchStatus,
    Language,
    RiskLevel,
    SourceType,
    StanceLabel,
    utc_now_iso,
)


STANCE_RISK = {
    StanceLabel.SUPPORTED: 0.00,
    StanceLabel.PARTIALLY_SUPPORTED: 0.40,
    StanceLabel.MISLEADING: 0.65,
    StanceLabel.OUTDATED: 0.55,
    StanceLabel.REFUTED: 1.00,
    StanceLabel.INSUFFICIENT_EVIDENCE: 0.35,
    StanceLabel.UNVERIFIABLE: 0.25,
}


class RiskScorer:
    """Combine claim-level verdicts into an article-level report."""

    def score(
        self,
        request: AnalysisRequest,
        analysis_id: str,
        claims: list[Claim],
        verdicts: list[ClaimVerdict],
        documents: list[EvidenceDocument],
        runtime_seconds: float,
    ) -> ArticleReport:
        """Return a complete article report following the shared schema."""

        stance_counts = _stance_counts(verdicts)
        risk_score = _overall_risk_score(claims, verdicts)
        risk_level = _risk_level(risk_score, verdicts)
        output_language = output_language_for_text(request.article_text, request.language)
        limitations = _limitations(claims, verdicts, documents, output_language)
        source_summary = _source_summary(documents)

        return ArticleReport(
            analysis_id=analysis_id,
            title=request.title or _default_title(output_language),
            overall_verdict=_overall_verdict(risk_level, risk_score, stance_counts, limitations, output_language),
            risk_level=risk_level,
            risk_score=risk_score,
            summary=_summary(risk_level, stance_counts, len(claims), output_language),
            claim_count=len(claims),
            stance_counts=stance_counts,
            claim_reports=verdicts,
            source_summary=source_summary,
            limitations=limitations,
            created_at=utc_now_iso(),
            runtime_seconds=max(0.0, round(runtime_seconds, 4)),
        )


def _overall_risk_score(claims: list[Claim], verdicts: list[ClaimVerdict]) -> float:
    if not claims or not verdicts:
        return 0.0

    claim_by_id = {claim.claim_id: claim for claim in claims}
    weighted_sum = 0.0
    weight_sum = 0.0

    for verdict in verdicts:
        claim = claim_by_id.get(verdict.claim_id)
        if claim is None:
            continue
        base = STANCE_RISK.get(verdict.stance_label, 0.35)
        weight = max(0.2, claim.importance_score) * max(0.3, claim.checkability_score)
        weighted_sum += base * weight
        weight_sum += weight

    if weight_sum == 0:
        return 0.0
    return round(max(0.0, min(100.0, (weighted_sum / weight_sum) * 100)), 1)


def _risk_level(risk_score: float, verdicts: list[ClaimVerdict]) -> RiskLevel:
    if not verdicts:
        return RiskLevel.UNKNOWN

    labels = [verdict.stance_label for verdict in verdicts]
    uncertain = sum(1 for label in labels if label in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE})
    refuted_or_misleading = sum(1 for label in labels if label in {StanceLabel.REFUTED, StanceLabel.MISLEADING})
    if labels and uncertain / len(labels) >= 0.6 and refuted_or_misleading == 0:
        return RiskLevel.UNKNOWN

    if risk_score < 25:
        return RiskLevel.LOW
    if risk_score < 50:
        return RiskLevel.MEDIUM
    if risk_score < 75:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL


def _stance_counts(verdicts: list[ClaimVerdict]) -> dict[str, int]:
    counter = Counter(verdict.stance_label.value for verdict in verdicts)
    return {label.value: counter.get(label.value, 0) for label in StanceLabel}


def _source_summary(documents: list[EvidenceDocument]) -> dict[str, Any]:
    successful = [doc for doc in documents if doc.fetch_status == FetchStatus.SUCCESS]
    domains = sorted({doc.domain for doc in documents if doc.domain})
    source_types = Counter(doc.source_type.value for doc in documents)
    average_source_score = (
        round(sum(doc.source_score for doc in documents) / len(documents), 4) if documents else 0.0
    )
    return {
        "source_count": len(successful),
        "domains": domains,
        "official_count": source_types.get(SourceType.OFFICIAL.value, 0),
        "academic_count": source_types.get(SourceType.ACADEMIC.value, 0),
        "media_count": source_types.get(SourceType.MAINSTREAM_MEDIA.value, 0),
        "failed_fetch_count": len(documents) - len(successful),
        "source_type_counts": {source_type.value: source_types.get(source_type.value, 0) for source_type in SourceType},
        "average_source_score": average_source_score,
    }


def _limitations(
    claims: list[Claim], verdicts: list[ClaimVerdict], documents: list[EvidenceDocument], language: Language
) -> list[str]:
    limitations: list[str] = []
    if not claims:
        limitations.append(
            "No sufficiently checkable atomic claims were extracted."
            if language == Language.EN
            else "未抽取到足够可核查的原子声明。"
        )
    if not documents:
        limitations.append(
            "No web evidence documents were obtained, so the result can only be treated as insufficient evidence."
            if language == Language.EN
            else "未获得网页证据文档，结果只能标记为证据不足。"
        )
    elif not any(doc.fetch_status == FetchStatus.SUCCESS for doc in documents):
        limitations.append(
            "No web page fetch succeeded, so the system cannot form a strong evidence chain."
            if language == Language.EN
            else "网页抓取均未成功，无法形成强证据链。"
        )

    insufficient = sum(
        1
        for verdict in verdicts
        if verdict.stance_label in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE}
    )
    if verdicts and insufficient / len(verdicts) >= 0.5:
        limitations.append(
            "More than half of the claims have insufficient evidence, so the overall risk level is uncertain."
            if language == Language.EN
            else "超过一半声明证据不足，整体风险等级的不确定性较高。"
        )

    if any(verdict.numeric_check.get("unit_issues") for verdict in verdicts):
        limitations.append(
            "Some numbers or units differ slightly and should be reviewed against the original sources."
            if language == Language.EN
            else "部分数字或单位存在轻微差异，需要人工结合原始来源复核。"
        )
    if any(claim.is_sensitive_domain for claim in claims):
        limitations.append(
            "This system checks public evidence only and does not replace professional medical, legal, or financial advice."
            if language == Language.EN
            else "该系统仅做公开资料核查，不替代医疗、法律或金融等专业意见。"
        )

    return limitations


def _overall_verdict(
    risk_level: RiskLevel,
    risk_score: float,
    stance_counts: dict[str, int],
    limitations: list[str],
    language: Language,
) -> str:
    if language == Language.EN:
        return _overall_verdict_en(risk_level, risk_score, stance_counts, limitations)

    if risk_level == RiskLevel.UNKNOWN:
        return "当前公开证据不足，系统无法可靠判断文章整体真伪，建议继续补充权威来源。"

    risky = (
        stance_counts.get(StanceLabel.REFUTED.value, 0)
        + stance_counts.get(StanceLabel.MISLEADING.value, 0)
        + stance_counts.get(StanceLabel.OUTDATED.value, 0)
    )
    partial = stance_counts.get(StanceLabel.PARTIALLY_SUPPORTED.value, 0)
    supported = stance_counts.get(StanceLabel.SUPPORTED.value, 0)

    if risk_level == RiskLevel.LOW:
        return f"整体风险较低，风险分 {risk_score:.1f}。多数关键声明获得证据支持，但仍需注意来源时间和上下文。"
    if risk_level == RiskLevel.MEDIUM:
        return (
            f"整体风险中等，风险分 {risk_score:.1f}。文章中有 {partial} 条声明只得到部分支持，"
            f"{supported} 条声明获得较明确支持。"
        )
    if risk_level == RiskLevel.HIGH:
        return f"整体风险较高，风险分 {risk_score:.1f}。发现 {risky} 条声明存在反证、误导或过时风险。"

    suffix = "；同时存在证据不足限制" if limitations else ""
    return f"整体风险严重，风险分 {risk_score:.1f}。多条核心声明与证据冲突或具有明显误导性{suffix}。"


def _summary(risk_level: RiskLevel, stance_counts: dict[str, int], claim_count: int, language: Language) -> str:
    if language == Language.EN:
        return _summary_en(risk_level, stance_counts, claim_count)

    if claim_count == 0:
        return "未能从输入文本中提取可核查声明。"

    if risk_level == RiskLevel.UNKNOWN:
        return "证据不足或无法验证的声明占比较高，当前结论应视为不确定。"

    supported = stance_counts.get(StanceLabel.SUPPORTED.value, 0)
    risky = stance_counts.get(StanceLabel.REFUTED.value, 0) + stance_counts.get(StanceLabel.MISLEADING.value, 0)
    partial = stance_counts.get(StanceLabel.PARTIALLY_SUPPORTED.value, 0)
    return (
        f"共核查 {claim_count} 条声明：{supported} 条较受支持，"
        f"{partial} 条部分支持，{risky} 条存在反驳或误导风险。"
    )


def _default_title(language: Language) -> str:
    return "Untitled fact-checking task" if language == Language.EN else "未命名事实核查任务"


def _overall_verdict_en(
    risk_level: RiskLevel, risk_score: float, stance_counts: dict[str, int], limitations: list[str]
) -> str:
    if risk_level == RiskLevel.UNKNOWN:
        return "The available public evidence is insufficient, so the system cannot reliably judge the article overall; more authoritative sources are needed."

    risky = (
        stance_counts.get(StanceLabel.REFUTED.value, 0)
        + stance_counts.get(StanceLabel.MISLEADING.value, 0)
        + stance_counts.get(StanceLabel.OUTDATED.value, 0)
    )
    partial = stance_counts.get(StanceLabel.PARTIALLY_SUPPORTED.value, 0)
    supported = stance_counts.get(StanceLabel.SUPPORTED.value, 0)

    if risk_level == RiskLevel.LOW:
        return f"Overall risk is low, with a risk score of {risk_score:.1f}. Most key claims are supported, but source dates and context still matter."
    if risk_level == RiskLevel.MEDIUM:
        return (
            f"Overall risk is medium, with a risk score of {risk_score:.1f}. "
            f"{partial} claims are only partially supported, while {supported} claims are relatively well supported."
        )
    if risk_level == RiskLevel.HIGH:
        return f"Overall risk is high, with a risk score of {risk_score:.1f}. {risky} claims show refutation, misleading framing, or outdated information."

    suffix = ", and evidence limitations remain" if limitations else ""
    return f"Overall risk is critical, with a risk score of {risk_score:.1f}. Multiple core claims conflict with the evidence or are clearly misleading{suffix}."


def _summary_en(risk_level: RiskLevel, stance_counts: dict[str, int], claim_count: int) -> str:
    if claim_count == 0:
        return "No checkable claims could be extracted from the input text."

    if risk_level == RiskLevel.UNKNOWN:
        return "Insufficient or unverifiable claims make up a large share of the result, so the conclusion should be treated as uncertain."

    supported = stance_counts.get(StanceLabel.SUPPORTED.value, 0)
    risky = stance_counts.get(StanceLabel.REFUTED.value, 0) + stance_counts.get(StanceLabel.MISLEADING.value, 0)
    partial = stance_counts.get(StanceLabel.PARTIALLY_SUPPORTED.value, 0)
    return (
        f"The system checked {claim_count} claims: {supported} are relatively supported, "
        f"{partial} are partially supported, and {risky} show refutation or misleading risk."
    )

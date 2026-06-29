"""Evidence-grounded stance classification for individual claims."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from factcheck.llm_client import LLMClient
from factcheck.language_policy import fields_match_output_language, output_language_for_text
from factcheck.schemas import Claim, ClaimVerdict, EvidencePassage, Language, StanceLabel


class StanceClassifier:
    """Classify a claim only from the evidence passages provided by the pipeline."""

    def __init__(self, llm_client: LLMClient) -> None:
        self.llm_client = llm_client

    def classify(
        self,
        claim: Claim,
        evidence_passages: list[EvidencePassage],
        numeric_check: dict[str, list[str]],
        output_language: Language | None = None,
    ) -> ClaimVerdict:
        """Return a schema-valid verdict for one claim."""

        language = output_language_for_text(claim.normalized_claim, output_language)
        if not evidence_passages:
            return _insufficient_verdict(claim, numeric_check, _no_evidence_reason(language), language)

        response: dict[str, Any] | None = None
        try:
            response = self.llm_client.chat_json(
                system_prompt=(
                    "You classify the stance between a claim and provided evidence passages. "
                    "Use only the passages. Do not use prior knowledge. Return strict JSON only."
                ),
                user_prompt=self._build_prompt(claim, evidence_passages, numeric_check, language),
                schema_name="stance_classification",
            )
        except Exception:
            response = None

        if response:
            verdict = self._parse_response(claim, evidence_passages, numeric_check, response, language)
            if verdict is not None:
                if _needs_rule_review(verdict, claim, evidence_passages, numeric_check):
                    return self._rule_based_verdict(claim, evidence_passages, numeric_check, language)
                return verdict

        return self._rule_based_verdict(claim, evidence_passages, numeric_check, language)

    def _build_prompt(
        self,
        claim: Claim,
        evidence_passages: list[EvidencePassage],
        numeric_check: dict[str, list[str]],
        output_language: Language,
    ) -> str:
        payload = {
            "claim": claim.model_dump(mode="json"),
            "output_language": "English" if output_language == Language.EN else "Chinese",
            "numeric_check": numeric_check,
            "rules": [
                "Base the verdict only on evidence_passages.",
                "If evidence is insufficient, use insufficient_evidence or unverifiable.",
                "If evidence is insufficient, confidence must be <= 0.55.",
                "evidence_used may only contain passage_id values listed in evidence_passages.",
                "Do not cite model knowledge as evidence.",
                "Write fact_explanation, reasoning_summary, points, and recommended_user_action in output_language.",
            ],
            "stance_values": [item.value for item in StanceLabel],
            "evidence_passages": [
                {
                    "passage_id": passage.passage_id,
                    "doc_id": passage.doc_id,
                    "title": passage.title,
                    "url": passage.url,
                    "rank": passage.rank,
                    "text": passage.text[:1200],
                }
                for passage in evidence_passages[:8]
            ],
        }
        return (
            f"STANCE_INPUT_JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
            'Return JSON shape: {"claim_id": "...", "stance_label": "supported|refuted|partially_supported|'
            'misleading|outdated|insufficient_evidence|unverifiable", "confidence": 0.0, '
            '"fact_explanation": "...", "reasoning_summary": "...", "evidence_used": ["P001"], '
            '"supporting_points": [], "contradicting_points": [], "uncertain_points": [], '
            '"numeric_check": {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], '
            '"unit_issues": []}, "recommended_user_action": "..."}'
        )

    def _parse_response(
        self,
        claim: Claim,
        evidence_passages: list[EvidencePassage],
        numeric_check: dict[str, list[str]],
        response: dict[str, Any],
        output_language: Language,
    ) -> ClaimVerdict | None:
        passage_ids = {passage.passage_id for passage in evidence_passages}
        label = _stance_label(response.get("stance_label"))
        if label is None:
            return None

        evidence_used = [item for item in _string_list(response.get("evidence_used")) if item in passage_ids]
        if label not in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE} and not evidence_used:
            evidence_used = [evidence_passages[0].passage_id]

        confidence = _clamp_float(response.get("confidence"), default=0.5)
        if _evidence_is_limited(evidence_passages):
            confidence = min(confidence, 0.55)
            if label == StanceLabel.SUPPORTED:
                label = StanceLabel.PARTIALLY_SUPPORTED

        if _numeric_has_mismatch(numeric_check) and label == StanceLabel.SUPPORTED:
            label = StanceLabel.MISLEADING
            confidence = min(max(confidence, 0.58), 0.75)

        try:
            verdict = ClaimVerdict(
                claim_id=claim.claim_id,
                stance_label=label,
                confidence=confidence,
                fact_explanation=str(response.get("fact_explanation") or _default_explanation(label, output_language)),
                reasoning_summary=str(response.get("reasoning_summary") or _default_reasoning(output_language)),
                evidence_used=evidence_used,
                supporting_points=_string_list(response.get("supporting_points")),
                contradicting_points=_string_list(response.get("contradicting_points")),
                uncertain_points=_string_list(response.get("uncertain_points")),
                numeric_check=_normalize_numeric_check(response.get("numeric_check"), numeric_check),
                recommended_user_action=str(response.get("recommended_user_action") or _recommended_action(label, output_language)),
            )
        except ValidationError:
            return None
        if not fields_match_output_language(
            [verdict.fact_explanation, verdict.reasoning_summary, verdict.recommended_user_action],
            output_language,
        ):
            return None
        return verdict

    def _rule_based_verdict(
        self,
        claim: Claim,
        evidence_passages: list[EvidencePassage],
        numeric_check: dict[str, list[str]],
        output_language: Language,
    ) -> ClaimVerdict:
        evidence_used = [passage.passage_id for passage in evidence_passages[:3]]
        combined_text = "\n".join(passage.text for passage in evidence_passages[:5])
        fact_conflicts = _fact_conflict_points(claim.normalized_claim, evidence_passages[:5], output_language)
        contradiction_score = _contradiction_score(combined_text)
        support_score = _support_score(claim.normalized_claim, combined_text)

        if _numeric_has_mismatch(numeric_check):
            label = StanceLabel.MISLEADING
            confidence = 0.68
            explanation = _numeric_mismatch_explanation(output_language)
            supporting_points: list[str] = []
            contradicting_points = _numeric_contradicting_points(numeric_check, output_language)
            uncertain_points = []
        elif fact_conflicts:
            label = StanceLabel.REFUTED
            confidence = 0.69
            explanation = _fact_conflict_explanation(output_language)
            supporting_points = []
            contradicting_points = fact_conflicts[:3]
            uncertain_points = []
        elif contradiction_score >= 2:
            label = StanceLabel.REFUTED
            confidence = 0.66
            explanation = _contradiction_explanation(output_language)
            supporting_points = []
            contradicting_points = [_short_evidence_point(passage) for passage in evidence_passages[:2]]
            uncertain_points = []
        elif support_score >= 0.28 and len(evidence_passages) >= 2:
            label = StanceLabel.SUPPORTED
            confidence = 0.64
            explanation = _support_explanation(output_language)
            supporting_points = [_short_evidence_point(passage) for passage in evidence_passages[:2]]
            contradicting_points = []
            uncertain_points = []
        elif support_score >= 0.16:
            label = StanceLabel.PARTIALLY_SUPPORTED
            confidence = 0.55 if _evidence_is_limited(evidence_passages) else 0.58
            explanation = _partial_explanation(output_language)
            supporting_points = [_short_evidence_point(evidence_passages[0])]
            contradicting_points = []
            uncertain_points = [_limited_detail_reason(output_language)]
        else:
            return _insufficient_verdict(
                claim,
                numeric_check,
                _low_overlap_reason(output_language),
                output_language,
                evidence_used=evidence_used,
            )

        if _evidence_is_limited(evidence_passages):
            confidence = min(confidence, 0.55)
            if label == StanceLabel.SUPPORTED:
                label = StanceLabel.PARTIALLY_SUPPORTED

        return ClaimVerdict(
            claim_id=claim.claim_id,
            stance_label=label,
            confidence=confidence,
            fact_explanation=explanation,
            reasoning_summary=_rule_reasoning(output_language),
            evidence_used=evidence_used,
            supporting_points=supporting_points,
            contradicting_points=contradicting_points,
            uncertain_points=uncertain_points,
            numeric_check=_normalize_numeric_check(None, numeric_check),
            recommended_user_action=_recommended_action(label, output_language),
        )


def _insufficient_verdict(
    claim: Claim,
    numeric_check: dict[str, list[str]],
    reason: str,
    output_language: Language,
    evidence_used: list[str] | None = None,
) -> ClaimVerdict:
    return ClaimVerdict(
        claim_id=claim.claim_id,
        stance_label=StanceLabel.INSUFFICIENT_EVIDENCE,
        confidence=0.45 if evidence_used else 0.35,
        fact_explanation=_insufficient_explanation(reason, output_language),
        reasoning_summary=_insufficient_reasoning(output_language),
        evidence_used=evidence_used or [],
        supporting_points=[],
        contradicting_points=[],
        uncertain_points=[reason],
        numeric_check=_normalize_numeric_check(None, numeric_check),
        recommended_user_action=_recommended_action(StanceLabel.INSUFFICIENT_EVIDENCE, output_language),
    )


def _stance_label(value: Any) -> StanceLabel | None:
    normalized = str(value or "").strip().lower()
    for item in StanceLabel:
        if item.value == normalized:
            return item
    return None


def _normalize_numeric_check(value: Any, fallback: dict[str, list[str]]) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        value = fallback
    result: dict[str, list[str]] = {}
    for key in ("detected_numbers", "matched_numbers", "mismatched_numbers", "unit_issues"):
        result[key] = _string_list(value.get(key) if isinstance(value, dict) else None)
    return result


def _numeric_has_mismatch(numeric_check: dict[str, list[str]]) -> bool:
    return bool(numeric_check.get("mismatched_numbers") or numeric_check.get("unit_issues"))


def _needs_rule_review(
    verdict: ClaimVerdict,
    claim: Claim,
    evidence_passages: list[EvidencePassage],
    numeric_check: dict[str, list[str]],
) -> bool:
    if not evidence_passages:
        return False

    combined_text = "\n".join(passage.text for passage in evidence_passages[:5])
    has_explicit_conflict = bool(_fact_conflict_points(claim.normalized_claim, evidence_passages[:5], Language.ZH))
    has_numeric_mismatch = _numeric_has_mismatch(numeric_check)
    has_contradiction_markers = _contradiction_score(combined_text) >= 2

    if verdict.stance_label in {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED}:
        return has_explicit_conflict or has_numeric_mismatch or has_contradiction_markers

    if verdict.stance_label not in {StanceLabel.INSUFFICIENT_EVIDENCE, StanceLabel.UNVERIFIABLE}:
        return False

    if _numeric_has_mismatch(numeric_check):
        return True
    if has_explicit_conflict:
        return True
    if has_contradiction_markers:
        return True
    support_score = _support_score(claim.normalized_claim, combined_text)
    best_rank_score = max((passage.final_rank_score for passage in evidence_passages), default=0.0)
    return support_score >= 0.24 or best_rank_score >= 0.72


def _evidence_is_limited(evidence_passages: list[EvidencePassage]) -> bool:
    distinct_docs = {passage.doc_id for passage in evidence_passages}
    return len(evidence_passages) < 2 or len(distinct_docs) < 2


def _contradiction_score(text: str) -> int:
    markers = [
        "不实",
        "谣言",
        "错误",
        "没有证据",
        "并非",
        "否认",
        "辟谣",
        "false",
        "incorrect",
        "no evidence",
        "debunk",
        "refute",
    ]
    lower = text.lower()
    return sum(1 for marker in markers if marker in lower)


def _fact_conflict_points(
    claim_text: str, evidence_passages: list[EvidencePassage], output_language: Language
) -> list[str]:
    """Find explicit evidence-vs-claim conflicts without using external knowledge."""

    conflicts: list[str] = []
    claim_capitals = _capital_relations(claim_text)
    claim_capabilities = _negated_capabilities(claim_text)
    claim_latest_models = _latest_model_mentions(claim_text)

    for passage in evidence_passages:
        evidence_text = passage.text
        for claim_subject, claim_value in claim_capitals:
            for evidence_subject, evidence_value in _capital_relations(evidence_text):
                if _same_subject(claim_subject, evidence_subject) and _different_value(claim_value, evidence_value):
                    if output_language == Language.EN:
                        conflicts.append(
                            f"{passage.passage_id}: the claim says the capital of {claim_subject} is {claim_value}, "
                            f"but the evidence says it is {evidence_value}."
                        )
                    else:
                        conflicts.append(
                            f"{passage.passage_id}: 声明称“{claim_subject}”的首都/首府为“{claim_value}”，"
                            f"但证据称为“{evidence_value}”。"
                        )

        supported_capabilities = _supported_capabilities(evidence_text)
        denied_but_supported = sorted(claim_capabilities & supported_capabilities)
        if denied_but_supported:
            if output_language == Language.EN:
                conflicts.append(
                    f"{passage.passage_id}: the claim denies {', '.join(denied_but_supported)} capability, "
                    "but the evidence says it is supported."
                )
            else:
                conflicts.append(
                    f"{passage.passage_id}: 声明否认 {', '.join(denied_but_supported)} 能力，"
                    "但证据显示这些能力被支持。"
                )

        evidence_latest_models = _latest_model_mentions(evidence_text)
        if claim_latest_models and evidence_latest_models:
            different_models = sorted(evidence_latest_models - claim_latest_models)
            if different_models:
                if output_language == Language.EN:
                    conflicts.append(
                        f"{passage.passage_id}: the claim names {', '.join(sorted(claim_latest_models))} as latest, "
                        f"while the evidence names {', '.join(different_models)}."
                    )
                else:
                    conflicts.append(
                        f"{passage.passage_id}: 声明中的最新模型为 {', '.join(sorted(claim_latest_models))}，"
                        f"证据给出的最新/当前模型为 {', '.join(different_models)}。"
                    )

    return _dedupe_strings(conflicts)


def _capital_relations(text: str) -> list[tuple[str, str]]:
    relations: list[tuple[str, str]] = []
    for match in re.finditer(
        r"(?P<subject>[\u4e00-\u9fffA-Za-z·.\-\s]{2,40}?)(?:的)?(?:首都|首府)(?:是|为|：|:)?\s*(?P<value>[\u4e00-\u9fffA-Za-z·.\-]{2,30})",
        text,
        flags=re.I,
    ):
        relations.append((_clean_relation_text(match.group("subject")), _clean_relation_text(match.group("value"))))
    for match in re.finditer(
        r"(?P<value>[\u4e00-\u9fffA-Za-z·.\-]{2,30})(?:是|为)(?P<subject>[\u4e00-\u9fffA-Za-z·.\-\s]{2,40}?)(?:的)?(?:首都|首府)",
        text,
        flags=re.I,
    ):
        relations.append((_clean_relation_text(match.group("subject")), _clean_relation_text(match.group("value"))))
    for match in re.finditer(
        r"(?:the\s+)?capital(?:\s+city)?\s+of\s+(?P<subject>[A-Z][A-Za-z .\-]{1,40}?)\s+(?:is|was)\s+(?P<value>[A-Z][A-Za-z\-]*(?:\s+[A-Z][A-Za-z\-]*){0,4})",
        text,
    ):
        relations.append((_clean_relation_text(match.group("subject")), _clean_relation_text(match.group("value"))))
    for match in re.finditer(
        r"(?P<subject>[A-Z][A-Za-z .\-]{1,40}?)\s+capital(?:\s+city)?\s+(?:is|was)\s+(?P<value>[A-Z][A-Za-z\-]*(?:\s+[A-Z][A-Za-z\-]*){0,4})",
        text,
    ):
        relations.append((_clean_relation_text(match.group("subject")), _clean_relation_text(match.group("value"))))
    for match in re.finditer(
        r"(?P<value>[A-Z][A-Za-z\-]*(?:\s+[A-Z][A-Za-z\-]*){0,4})\s+(?:is|was)\s+the\s+capital(?:\s+city)?\s+of\s+(?P<subject>[A-Z][A-Za-z .\-]{1,40})",
        text,
    ):
        relations.append((_clean_relation_text(match.group("subject")), _clean_relation_text(match.group("value"))))
    return [(subject, value) for subject, value in relations if subject and value]


def _negated_capabilities(text: str) -> set[str]:
    lower = text.lower()
    has_negation = any(marker in lower for marker in ("不能", "无法", "不支持", "只能处理文本", "cannot", "can't", "does not support", "only text"))
    if not has_negation:
        return set()
    return _capability_terms(lower)


def _supported_capabilities(text: str) -> set[str]:
    lower = text.lower()
    has_support = any(marker in lower for marker in ("支持", "处理", "输入", "理解", "can", "support", "supports", "accept", "input", "process"))
    if not has_support:
        return set()
    return _capability_terms(lower)


def _capability_terms(lower_text: str) -> set[str]:
    terms: set[str] = set()
    patterns = {
        "图片": ("图片", "图像", "image", "images", "vision"),
        "音频": ("音频", "语音", "audio", "speech", "voice"),
        "视频": ("视频", "video", "videos"),
    }
    for label, markers in patterns.items():
        if any(marker in lower_text for marker in markers):
            terms.add(label)
    return terms


def _latest_model_mentions(text: str) -> set[str]:
    lower = text.lower()
    if not any(marker in lower for marker in ("最新", "当前", "目前", "newest", "latest", "current")):
        return set()
    return {match.group(0).strip() for match in re.finditer(r"\b(?:gpt|deepseek|claude|gemini)[-\w.]*\b", text, flags=re.I)}


def _same_subject(left: str, right: str) -> bool:
    left_norm = _relation_key(left)
    right_norm = _relation_key(right)
    return bool(left_norm and right_norm and (left_norm in right_norm or right_norm in left_norm))


def _different_value(left: str, right: str) -> bool:
    return _relation_key(left) != _relation_key(right)


def _clean_relation_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" ，。,:：;；\"'“”")


def _relation_key(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def _dedupe_strings(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _support_score(claim_text: str, evidence_text: str) -> float:
    claim_tokens = set(_tokens(claim_text))
    evidence_tokens = set(_tokens(evidence_text))
    if not claim_tokens or not evidence_tokens:
        return 0.0
    return len(claim_tokens & evidence_tokens) / max(len(claim_tokens), 1)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z][A-Za-z\-]{2,}|\d+(?:\.\d+)?%?", text.lower())


def _short_evidence_point(passage: EvidencePassage) -> str:
    text = re.sub(r"\s+", " ", passage.text).strip()
    if len(text) > 120:
        text = text[:117] + "..."
    return f"{passage.title}: {text}"


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _clamp_float(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(0.0, min(1.0, round(number, 4)))


def _no_evidence_reason(language: Language) -> str:
    return "No evidence passages are available" if language == Language.EN else "没有可用证据片段"


def _low_overlap_reason(language: Language) -> str:
    if language == Language.EN:
        return "The evidence does not overlap enough with the claim's key facts"
    return "证据与声明的关键事实重合度不足"


def _limited_detail_reason(language: Language) -> str:
    return "The available evidence is limited in number or detail" if language == Language.EN else "证据数量或细节覆盖不足"


def _numeric_mismatch_explanation(language: Language) -> str:
    if language == Language.EN:
        return "The evidence gives numbers, dates, or units that differ from the claim, so the original wording may mislead readers."
    return "证据中的数字、时间或单位与声明存在明显差异，因此原说法可能误导。"


def _numeric_contradicting_points(numeric_check: dict[str, list[str]], language: Language) -> list[str]:
    if language == Language.EN:
        return ["The numeric, time, or unit values in the claim differ from the evidence."]
    return numeric_check.get("mismatched_numbers", []) + numeric_check.get("unit_issues", [])


def _fact_conflict_explanation(language: Language) -> str:
    if language == Language.EN:
        return "The evidence provides information that conflicts with the claim's central fact, so the claim is not supported."
    return "证据片段给出了与声明核心事实相冲突的信息，当前证据不支持原声明。"


def _contradiction_explanation(language: Language) -> str:
    if language == Language.EN:
        return "Multiple evidence passages contain refutation, denial, or debunking signals, so the claim is not supported."
    return "多个证据片段出现反证、否定或辟谣信号，当前证据不支持该声明。"


def _support_explanation(language: Language) -> str:
    if language == Language.EN:
        return "The available evidence passages align with the claim's main entities and factual direction."
    return "可用证据片段与声明的主要实体和事实方向基本一致。"


def _partial_explanation(language: Language) -> str:
    if language == Language.EN:
        return "The evidence is relevant to the claim, but it does not fully support every detail or strong conclusion."
    return "证据与声明主题相关，但不足以完整支持声明中的全部细节或强结论。"


def _rule_reasoning(language: Language) -> str:
    if language == Language.EN:
        return "The rule-based review compared only the claim text, evidence passages, and numeric consistency results; it did not use model prior knowledge."
    return "规则判定仅比较声明文本、证据片段和数字一致性结果，没有使用模型自身知识。"


def _default_reasoning(language: Language) -> str:
    if language == Language.EN:
        return "The judgment is based only on the provided evidence passages and numeric consistency checks."
    return "判定仅基于传入证据片段和数字检查结果。"


def _insufficient_explanation(reason: str, language: Language) -> str:
    if language == Language.EN:
        return f"{reason}, so the system cannot confirm whether the claim is true or false."
    return f"{reason}，因此不能确认该声明为真或假。"


def _insufficient_reasoning(language: Language) -> str:
    if language == Language.EN:
        return "Fact-checking must rely on traceable evidence; because the evidence is insufficient, the confidence is capped."
    return "事实核查必须依赖可追溯证据；当前证据不足，按规则降低置信度。"


def _default_explanation(label: StanceLabel, language: Language) -> str:
    if language == Language.EN:
        defaults = {
            StanceLabel.SUPPORTED: "The evidence passages support the claim's main fact.",
            StanceLabel.REFUTED: "The evidence passages refute the claim's main fact.",
            StanceLabel.PARTIALLY_SUPPORTED: "The evidence supports only part of the claim.",
            StanceLabel.MISLEADING: "The evidence shows exaggeration, missing context, or numeric inconsistency.",
            StanceLabel.OUTDATED: "The evidence suggests that the claim may be outdated.",
            StanceLabel.INSUFFICIENT_EVIDENCE: "The evidence is insufficient for a reliable judgment.",
            StanceLabel.UNVERIFIABLE: "The claim cannot currently be verified through public evidence.",
        }
    else:
        defaults = {
            StanceLabel.SUPPORTED: "证据片段支持该声明的主要事实。",
            StanceLabel.REFUTED: "证据片段反驳该声明的主要事实。",
            StanceLabel.PARTIALLY_SUPPORTED: "证据只支持该声明中的部分内容。",
            StanceLabel.MISLEADING: "证据显示该声明存在夸大、遗漏或数字不一致。",
            StanceLabel.OUTDATED: "证据显示该声明可能已经过时。",
            StanceLabel.INSUFFICIENT_EVIDENCE: "证据不足，无法可靠判断。",
            StanceLabel.UNVERIFIABLE: "该声明暂时无法通过公开证据验证。",
        }
    return defaults[label]


def _recommended_action(label: StanceLabel, language: Language) -> str:
    if language == Language.EN:
        if label == StanceLabel.SUPPORTED:
            return "Still check the original source and publication date before sharing the claim out of context."
        if label in {StanceLabel.REFUTED, StanceLabel.MISLEADING}:
            return "Do not share the original wording as true; add the contradictory source or a correction."
        if label == StanceLabel.PARTIALLY_SUPPORTED:
            return "Keep the limitations and context when sharing; do not turn it into a stronger conclusion."
        if label == StanceLabel.OUTDATED:
            return "Look for newer sources to confirm whether the statement still applies."
        return "Do not share or rely on the claim yet; seek more reliable sources for cross-checking."

    if label == StanceLabel.SUPPORTED:
        return "仍建议查看原始来源和发布时间，避免脱离上下文传播。"
    if label in {StanceLabel.REFUTED, StanceLabel.MISLEADING}:
        return "不要按原文传播，建议补充反证来源或更正说明。"
    if label == StanceLabel.PARTIALLY_SUPPORTED:
        return "传播时应保留限定条件，避免扩展成更强结论。"
    if label == StanceLabel.OUTDATED:
        return "查找更新来源，确认该说法是否仍适用。"
    return "暂缓转发，等待更多可靠来源交叉验证。"

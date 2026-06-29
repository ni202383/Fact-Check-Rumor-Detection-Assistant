"""Atomic claim extraction from preprocessed article text."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from factcheck.llm_client import LLMClient
from factcheck.schemas import (
    AnalysisRequest,
    Claim,
    ClaimType,
    CleanedInput,
    IgnoredSentence,
)


CHECKABILITY_THRESHOLD = 0.55


class ClaimExtractor:
    """Extract checkable, atomic claims using an LLM with deterministic fallback."""

    def __init__(self, llm_client: LLMClient) -> None:
        self.llm_client = llm_client

    def extract(self, request: AnalysisRequest, cleaned_input: CleanedInput) -> tuple[list[Claim], list[IgnoredSentence]]:
        """Return high-priority claims and ignored sentences."""

        response = self.llm_client.chat_json(
            system_prompt=(
                "You extract atomic, publicly checkable factual claims from articles. "
                "Do not judge truth. Return strict JSON only."
            ),
            user_prompt=self._build_prompt(request, cleaned_input),
            schema_name="claim_extraction",
        )

        claims, ignored = self._parse_response(response, request)
        if not claims:
            claims, fallback_ignored = self._heuristic_claims(request, cleaned_input)
            ignored.extend(fallback_ignored)

        claims = sorted(claims, key=lambda claim: claim.priority_score, reverse=True)[: request.max_claims]
        return claims, _dedupe_ignored(ignored)

    def _build_prompt(self, request: AnalysisRequest, cleaned_input: CleanedInput) -> str:
        payload = {
            "title": request.title,
            "language": cleaned_input.language.value,
            "max_claims": request.max_claims,
            "required_fields": [
                "claim_id",
                "original_text",
                "normalized_claim",
                "claim_type",
                "entities",
                "numbers",
                "time_scope",
                "location_scope",
                "checkability_score",
                "importance_score",
                "is_sensitive_domain",
                "ignored_reason",
            ],
            "claim_type_values": [item.value for item in ClaimType],
            "rules": [
                "Each claim must be atomic and publicly verifiable.",
                "Ignore opinions, vague advice, slogans, and purely subjective sentences.",
                f"Claims with checkability_score below {CHECKABILITY_THRESHOLD} will be ignored.",
                "Do not use model knowledge to decide whether a claim is true.",
            ],
        }
        sentences = "\n".join(f"{index}. {sentence}" for index, sentence in enumerate(cleaned_input.sentences, start=1))
        return (
            f"INSTRUCTIONS_JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
            f"ARTICLE_TEXT:\n{cleaned_input.normalized_text}\n\n"
            f"SENTENCES:\n{sentences}\n\n"
            'Return JSON shape: {"claims": [...], "ignored_sentences": [{"text": "...", "ignored_reason": "..."}]}'
        )

    def _parse_response(self, response: dict[str, Any], request: AnalysisRequest) -> tuple[list[Claim], list[IgnoredSentence]]:
        raw_claims = response.get("claims") or []
        raw_ignored = response.get("ignored_sentences") or []
        claims: list[Claim] = []
        ignored: list[IgnoredSentence] = []

        for item in raw_ignored:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            reason = str(item.get("ignored_reason") or "不可核查或信息不足").strip()
            if text:
                ignored.append(IgnoredSentence(text=text, ignored_reason=reason))

        for index, item in enumerate(raw_claims, start=1):
            if not isinstance(item, dict):
                continue
            normalized = str(item.get("normalized_claim") or item.get("original_text") or "").strip()
            if not normalized:
                continue

            checkability = _clamp_float(item.get("checkability_score"), default=0.5)
            if checkability < CHECKABILITY_THRESHOLD:
                ignored.append(
                    IgnoredSentence(
                        text=str(item.get("original_text") or normalized),
                        ignored_reason=item.get("ignored_reason") or "checkability_score 低于阈值",
                    )
                )
                continue

            importance = _clamp_float(item.get("importance_score"), default=_importance_guess(normalized))
            claim_type = _claim_type(item.get("claim_type"), normalized)
            try:
                claim = Claim(
                    claim_id=_normalize_claim_id(item.get("claim_id"), index),
                    original_text=str(item.get("original_text") or normalized).strip(),
                    normalized_claim=normalized.strip("。！？!? "),
                    claim_type=claim_type,
                    entities=_string_list(item.get("entities")) or _extract_entities(normalized),
                    numbers=_string_list(item.get("numbers")) or _extract_numbers(normalized),
                    time_scope=_optional_str(item.get("time_scope")) or _extract_time_scope(normalized),
                    location_scope=_optional_str(item.get("location_scope")),
                    checkability_score=checkability,
                    importance_score=importance,
                    priority_score=round(0.6 * importance + 0.4 * checkability, 4),
                    is_sensitive_domain=bool(item.get("is_sensitive_domain") or claim_type in _SENSITIVE_TYPES),
                    ignored_reason=_optional_str(item.get("ignored_reason")),
                )
            except ValidationError:
                continue
            claims.append(claim)

        return _dedupe_claims(claims)[: request.max_claims], ignored

    def _heuristic_claims(
        self, request: AnalysisRequest, cleaned_input: CleanedInput
    ) -> tuple[list[Claim], list[IgnoredSentence]]:
        claims: list[Claim] = []
        ignored: list[IgnoredSentence] = []
        for sentence in cleaned_input.sentences:
            checkability = _heuristic_checkability(sentence)
            if checkability < CHECKABILITY_THRESHOLD:
                ignored.append(IgnoredSentence(text=sentence, ignored_reason="缺少可核查实体、数字、时间或事实谓词"))
                continue

            claim_type = _claim_type(None, sentence)
            importance = _importance_guess(sentence)
            index = len(claims) + 1
            claims.append(
                Claim(
                    claim_id=f"C{index:03d}",
                    original_text=sentence,
                    normalized_claim=sentence.strip("。！？!? "),
                    claim_type=claim_type,
                    entities=_extract_entities(sentence),
                    numbers=_extract_numbers(sentence),
                    time_scope=_extract_time_scope(sentence),
                    location_scope=None,
                    checkability_score=checkability,
                    importance_score=importance,
                    priority_score=round(0.6 * importance + 0.4 * checkability, 4),
                    is_sensitive_domain=claim_type in _SENSITIVE_TYPES,
                    ignored_reason=None,
                )
            )
            if len(claims) >= request.max_claims:
                break
        return claims, ignored


_SENSITIVE_TYPES = {ClaimType.HEALTH, ClaimType.FINANCE, ClaimType.LEGAL}


def _normalize_claim_id(value: Any, index: int) -> str:
    text = str(value or "").strip()
    return text if text else f"C{index:03d}"


def _claim_type(value: Any, text: str) -> ClaimType:
    if value:
        normalized = str(value).strip().lower()
        for item in ClaimType:
            if item.value == normalized:
                return item

    lower = text.lower()
    if any(token in lower for token in ["%", "百分", "增长", "下降", "统计", "数据", "rate"]):
        return ClaimType.STATISTIC
    if any(token in lower for token in ["导致", "造成", "因为", "cause", "caused", "lead to"]):
        return ClaimType.CAUSAL
    if any(token in lower for token in ["研究", "论文", "科学", "study", "research"]):
        return ClaimType.SCIENTIFIC
    if any(token in lower for token in ["政策", "规定", "政府", "policy"]):
        return ClaimType.POLICY
    if any(token in lower for token in ["疾病", "治疗", "疫苗", "药物", "癌", "health", "disease"]):
        return ClaimType.HEALTH
    if any(token in lower for token in ["股价", "金融", "投资", "收益", "finance", "stock"]):
        return ClaimType.FINANCE
    if any(token in lower for token in ["法律", "法院", "违法", "law", "court"]):
        return ClaimType.LEGAL
    if any(token in lower for token in ["高于", "低于", "相比", "超过", "comparison"]):
        return ClaimType.COMPARISON
    return ClaimType.EVENT


def _heuristic_checkability(text: str) -> float:
    score = 0.35
    if _extract_numbers(text):
        score += 0.25
    if _extract_time_scope(text):
        score += 0.12
    if _extract_entities(text):
        score += 0.12
    if re.search(r"显示|发布|宣布|发生|导致|超过|增长|下降|证明|according|reported|study", text, re.I):
        score += 0.18
    return min(0.95, round(score, 4))


def _importance_guess(text: str) -> float:
    lower = text.lower()
    score = 0.55
    if any(token in lower for token in ["疾病", "疫苗", "健康", "法律", "金融", "投资", "风险", "health", "law"]):
        score += 0.25
    if _extract_numbers(text):
        score += 0.1
    if len(text) > 80:
        score += 0.05
    return min(0.95, round(score, 4))


def _extract_entities(text: str) -> list[str]:
    candidates = re.findall(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9·.\-]{1,24}", text)
    result: list[str] = []
    for candidate in candidates:
        if candidate in result or len(candidate) < 2:
            continue
        if re.fullmatch(r"[年月日百分之一二三四五六七八九十百千万亿]+", candidate):
            continue
        result.append(candidate)
        if len(result) >= 8:
            break
    return result


def _extract_numbers(text: str) -> list[str]:
    pattern = (
        r"\d+(?:\.\d+)?\s*(?:%|％|个百分点|万人|亿元|亿美元|元|年|月|日|倍|例|个|项)?"
        r"|[一二三四五六七八九十百千万亿]+(?:个|项|例|年|月|日|倍)?"
    )
    return [match.strip() for match in re.findall(pattern, text) if match.strip()]


def _extract_time_scope(text: str) -> str | None:
    match = re.search(r"(20\d{2}年?|19\d{2}年?|今年|去年|明年|近日|目前|过去\d+年|近\d+年|未来\d+年)", text)
    return match.group(0) if match else None


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clamp_float(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(0.0, min(1.0, round(number, 4)))


def _dedupe_claims(claims: list[Claim]) -> list[Claim]:
    seen: set[str] = set()
    result: list[Claim] = []
    for claim in claims:
        key = re.sub(r"\W+", "", claim.normalized_claim.lower())
        if key in seen:
            continue
        seen.add(key)
        result.append(claim)
    return result


def _dedupe_ignored(items: list[IgnoredSentence]) -> list[IgnoredSentence]:
    seen: set[str] = set()
    result: list[IgnoredSentence] = []
    for item in items:
        key = item.text.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result

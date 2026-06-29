"""Search query generation for extracted claims."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from factcheck.llm_client import LLMClient
from factcheck.schemas import (
    AnalysisRequest,
    Claim,
    Language,
    SearchDepth,
    SearchQuery,
    SearchQueryType,
)


class QueryGenerator:
    """Generate precise, neutral, and counter-evidence queries per claim."""

    def __init__(self, llm_client: LLMClient) -> None:
        self.llm_client = llm_client

    def generate(self, request: AnalysisRequest, claims: list[Claim]) -> list[SearchQuery]:
        """Return validated search queries for every claim."""

        all_queries: list[SearchQuery] = []
        for claim in claims:
            response = self._call_llm(request, claim)
            claim_queries = self._parse_response(response, request, claim)
            claim_queries = self._ensure_required_query_types(request, claim, claim_queries)
            all_queries.extend(self._depth_limit(request.search_depth, claim_queries))

        return _renumber_queries(all_queries)

    def _call_llm(self, request: AnalysisRequest, claim: Claim) -> dict[str, Any]:
        payload = {
            "claim_id": claim.claim_id,
            "normalized_claim": claim.normalized_claim,
            "claim_type": claim.claim_type.value,
            "entities": claim.entities,
            "numbers": claim.numbers,
            "time_scope": claim.time_scope,
            "language": _language_value(request.language, claim.normalized_claim),
            "search_depth": request.search_depth.value,
            "freshness_days": request.freshness_days,
            "required_query_types": ["precise", "neutral", "counter"],
            "rules": [
                "Generate queries for public web search.",
                "Do not make a final truth judgment.",
                "precise should include distinctive entities/numbers.",
                "neutral should use official or background wording.",
                "counter should search for refutation, correction, or contrary evidence.",
            ],
        }
        return self.llm_client.chat_json(
            system_prompt="You generate search queries for evidence-based fact checking. Return strict JSON only.",
            user_prompt=(
                f"CLAIM_JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
                'Return JSON shape: {"queries": [{"query_id": "...", "claim_id": "...", '
                '"query": "...", "query_type": "precise|neutral|counter|source_context", '
                '"language": "zh|en|mixed", "must_include_terms": [], "freshness_days": null, '
                '"rationale": "..."}]}'
            ),
            schema_name="query_generation",
        )

    def _parse_response(
        self, response: dict[str, Any], request: AnalysisRequest, claim: Claim
    ) -> list[SearchQuery]:
        raw_queries = response.get("queries") or []
        queries: list[SearchQuery] = []
        for index, item in enumerate(raw_queries, start=1):
            if not isinstance(item, dict):
                continue
            query_type = _query_type(item.get("query_type"))
            if query_type is None:
                continue

            query_text = _clean_query(str(item.get("query") or ""))
            if len(query_text) < 5:
                continue

            try:
                queries.append(
                    SearchQuery(
                        query_id=str(item.get("query_id") or f"Q-{claim.claim_id}-{index}"),
                        claim_id=claim.claim_id,
                        query=query_text,
                        query_type=query_type,
                        language=_query_language(item.get("language"), request.language),
                        must_include_terms=_string_list(item.get("must_include_terms")),
                        freshness_days=_freshness(item.get("freshness_days"), request.freshness_days),
                        rationale=str(item.get("rationale") or _default_rationale(query_type)),
                    )
                )
            except ValidationError:
                continue
        return queries

    def _ensure_required_query_types(
        self, request: AnalysisRequest, claim: Claim, queries: list[SearchQuery]
    ) -> list[SearchQuery]:
        by_type: dict[SearchQueryType, SearchQuery] = {}
        for query in queries:
            by_type.setdefault(query.query_type, query)

        for query_type in (SearchQueryType.PRECISE, SearchQueryType.NEUTRAL, SearchQueryType.COUNTER):
            if query_type not in by_type:
                queries.append(_fallback_query(request, claim, query_type, len(queries) + 1))

        if request.source_url and request.search_depth == SearchDepth.DEEP:
            queries.append(_fallback_query(request, claim, SearchQueryType.SOURCE_CONTEXT, len(queries) + 1))

        return queries

    @staticmethod
    def _depth_limit(search_depth: SearchDepth, queries: list[SearchQuery]) -> list[SearchQuery]:
        required_types = {SearchQueryType.PRECISE, SearchQueryType.NEUTRAL, SearchQueryType.COUNTER}
        required = [query for query in queries if query.query_type in required_types]
        extras = [query for query in queries if query.query_type not in required_types]

        if search_depth == SearchDepth.QUICK:
            return required[:3]
        if search_depth == SearchDepth.STANDARD:
            return required[:3] + extras[:1]
        return required[:3] + extras[:3]


def _fallback_query(
    request: AnalysisRequest, claim: Claim, query_type: SearchQueryType, index: int
) -> SearchQuery:
    claim_text = claim.normalized_claim
    keywords = _keywords(claim_text, claim.entities, claim.numbers)
    if query_type == SearchQueryType.PRECISE:
        query = " ".join(keywords[:6] or [claim_text])
        rationale = "使用声明中的关键实体、数字和结论直接检索"
    elif query_type == SearchQueryType.NEUTRAL:
        query = f"{claim_text} 官方 数据 背景"
        rationale = "寻找中立背景、官方数据或权威说明"
    elif query_type == SearchQueryType.COUNTER:
        query = f"{claim_text} 不实 辟谣 反证 correction"
        rationale = "寻找反证、辟谣、纠错或不同结论"
    else:
        query = f"{claim_text} 原文 上下文"
        rationale = "结合原始来源查找上下文"

    return SearchQuery(
        query_id=f"Q-{claim.claim_id}-{index}",
        claim_id=claim.claim_id,
        query=_clean_query(query),
        query_type=query_type,
        language=_request_language(request, claim_text),
        must_include_terms=keywords[:4] if query_type == SearchQueryType.PRECISE else [],
        freshness_days=request.freshness_days,
        rationale=rationale,
    )


def _query_type(value: Any) -> SearchQueryType | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    for item in SearchQueryType:
        if item.value == normalized:
            return item
    return None


def _query_language(value: Any, fallback: Language) -> Language:
    if value:
        normalized = str(value).strip().lower()
        for item in Language:
            if item.value == normalized:
                return item
    return _coerce_auto_language(fallback)


def _request_language(request: AnalysisRequest, text: str = "") -> Language:
    return _infer_language_from_text(text, request.language)


def _coerce_auto_language(language: Language) -> Language:
    return _infer_language_from_text("", language)


def _language_value(language: Language, text: str = "") -> str:
    return _infer_language_from_text(text, language).value


def _infer_language_from_text(text: str, fallback: Language) -> Language:
    if fallback != Language.AUTO:
        return fallback
    has_zh = bool(re.search(r"[\u4e00-\u9fff]", text))
    has_en = bool(re.search(r"[A-Za-z]", text))
    if has_zh and has_en:
        return Language.MIXED
    if has_zh:
        return Language.ZH
    if has_en:
        return Language.EN
    return Language.ZH


def _freshness(value: Any, fallback: int | None) -> int | None:
    if value is None:
        return fallback
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    if number < 1:
        return fallback
    return min(number, 3650)


def _keywords(text: str, entities: list[str], numbers: list[str]) -> list[str]:
    tokens = entities + numbers + re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z][A-Za-z\-]{2,}", text)
    result: list[str] = []
    for token in tokens:
        token = token.strip()
        if not token or token in result:
            continue
        result.append(token)
        if len(result) >= 8:
            break
    return result


def _clean_query(query: str) -> str:
    cleaned = re.sub(r"\s+", " ", query).strip()
    if len(cleaned) > 300:
        cleaned = cleaned[:300].rsplit(" ", 1)[0].strip() or cleaned[:300]
    if len(cleaned) < 5:
        cleaned = f"{cleaned} 事实核查".strip()
    return cleaned


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _default_rationale(query_type: SearchQueryType) -> str:
    labels = {
        SearchQueryType.PRECISE: "直接检索声明中的关键事实",
        SearchQueryType.NEUTRAL: "检索中立背景信息",
        SearchQueryType.COUNTER: "检索反证或纠错信息",
        SearchQueryType.SOURCE_CONTEXT: "检索原始上下文",
    }
    return labels[query_type]


def _renumber_queries(queries: list[SearchQuery]) -> list[SearchQuery]:
    renumbered: list[SearchQuery] = []
    for index, query in enumerate(queries, start=1):
        renumbered.append(query.model_copy(update={"query_id": f"Q{index:03d}"}))
    return renumbered

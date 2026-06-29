"""Search orchestration, filtering, and deduplication."""

from __future__ import annotations

import hashlib
from collections import defaultdict

from factcheck.config import Settings, get_settings
from factcheck.schemas import (
    AnalysisRequest,
    SearchDepth,
    SearchProviderName,
    SearchQuery,
    SearchResult,
    SourceType,
)
from factcheck.search_providers import SearchProvider
from factcheck.utils import domain_from_url, normalize_url


class SearchManager:
    """Run structured search queries through one configured provider."""

    def __init__(self, provider: SearchProvider, settings: Settings | None = None) -> None:
        self.provider = provider
        self.settings = settings or get_settings()
        self.errors: list[str] = []

    def search(self, request: AnalysisRequest, queries: list[SearchQuery]) -> list[SearchResult]:
        if not queries:
            return []

        max_results = _max_results_for_depth(request.search_depth)
        excluded_domains = {domain.lower().strip() for domain in request.excluded_domains if domain.strip()}
        seen: set[tuple[str, str]] = set()
        by_claim_rank: dict[str, int] = defaultdict(int)
        merged: list[SearchResult] = []
        by_claim_first_query: dict[str, SearchQuery] = {}
        for query in queries:
            by_claim_first_query.setdefault(query.claim_id, query)

        if request.source_url:
            for query in by_claim_first_query.values():
                result = _source_url_result(request, query)
                if result is None:
                    continue
                seen.add((result.claim_id, normalize_url(result.url)))
                by_claim_rank[result.claim_id] += 1
                merged.append(result.model_copy(update={"rank": by_claim_rank[result.claim_id]}))

        for query in queries:
            per_query_limit = max_results
            if query.query_type.value == "source_context":
                per_query_limit = min(2, max_results)
            try:
                raw_results = self.provider.search(query, max_results=per_query_limit)
            except Exception as exc:
                self.errors.append(f"{query.query_id}: {exc}")
                continue
            provider_errors = list(getattr(self.provider, "last_errors", []) or [])
            if provider_errors:
                self.errors.extend(f"{query.query_id}: {message}" for message in provider_errors)

            for result in raw_results:
                normalized_url = normalize_url(result.url)
                domain = domain_from_url(normalized_url)
                if _is_excluded_domain(domain, excluded_domains):
                    continue
                dedupe_key = (result.claim_id, normalized_url)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                by_claim_rank[result.claim_id] += 1
                merged.append(
                    result.model_copy(
                        update={
                            "url": normalized_url,
                            "domain": domain,
                            "rank": by_claim_rank[result.claim_id],
                        }
                    )
                )

        if not merged:
            self.errors.append("未获得可用搜索结果；请检查搜索服务、网络连接或换用更具体的声明。")
        return merged


def _max_results_for_depth(search_depth: SearchDepth) -> int:
    if search_depth == SearchDepth.QUICK:
        return 3
    if search_depth == SearchDepth.DEEP:
        return 8
    return 5


def _is_excluded_domain(domain: str, excluded_domains: set[str]) -> bool:
    if not excluded_domains:
        return False
    normalized = domain.lower().strip()
    return any(normalized == blocked or normalized.endswith(f".{blocked}") for blocked in excluded_domains)


def _source_url_result(request: AnalysisRequest, query: SearchQuery) -> SearchResult | None:
    if not request.source_url:
        return None
    normalized_url = normalize_url(request.source_url)
    domain = domain_from_url(normalized_url)
    if not domain:
        return None
    digest = hashlib.sha256(f"{query.claim_id}:{normalized_url}".encode("utf-8")).hexdigest()[:12]
    title = request.title or "原文来源"
    return SearchResult(
        result_id=f"SRC-{digest}",
        query_id=query.query_id,
        claim_id=query.claim_id,
        title=f"原文来源：{title}",
        url=normalized_url,
        domain=domain,
        snippet="用户提供的原文 URL，用于辅助查看上下文；其本身不等同于独立反证。",
        published_at=None,
        rank=1,
        provider=SearchProviderName.AUTO,
        source_type=SourceType.UNKNOWN,
        source_score=0.25,
    )

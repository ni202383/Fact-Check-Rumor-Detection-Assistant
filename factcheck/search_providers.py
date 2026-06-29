"""Search provider implementations for evidence discovery."""

from __future__ import annotations

import hashlib
import re
from typing import Protocol
from urllib.parse import parse_qs, quote_plus, unquote, urljoin, urlparse

from factcheck.config import Settings
from factcheck.schemas import (
    SearchProviderName,
    SearchQuery,
    SearchResult,
    SourceType,
)
from factcheck.utils import classify_source, domain_from_url, normalize_url, source_score


class SearchProvider(Protocol):
    """Provider protocol used by SearchManager and tests."""

    name: SearchProviderName

    def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        """Return search results for one structured query."""


class SearchProviderError(RuntimeError):
    """Raised when a provider cannot complete a query."""


def _result_id(query_id: str, url: str, provider: SearchProviderName) -> str:
    digest = hashlib.sha256(f"{query_id}:{provider.value}:{normalize_url(url)}".encode("utf-8")).hexdigest()[:16]
    return f"sr_{digest}"


def _coerce_result(
    *,
    query: SearchQuery,
    title: str,
    url: str,
    snippet: str,
    rank: int,
    provider: SearchProviderName,
    published_at: str | None = None,
) -> SearchResult | None:
    try:
        normalized = normalize_url(url)
        domain = domain_from_url(normalized)
        source_type = classify_source(domain, title)
        return SearchResult(
            result_id=_result_id(query.query_id, normalized, provider),
            query_id=query.query_id,
            claim_id=query.claim_id,
            title=(title or domain or "Untitled result").strip()[:300],
            url=normalized,
            domain=domain,
            snippet=(snippet or "").strip()[:1000],
            published_at=published_at,
            rank=max(rank, 1),
            provider=provider,
            source_type=source_type,
            source_score=source_score(source_type),
        )
    except Exception:
        return None


class TavilySearchProvider:
    """Tavily search provider using tavily-python when configured."""

    name = SearchProviderName.TAVILY

    def __init__(self, api_key: str | None, search_depth: str = "basic") -> None:
        self.api_key = api_key
        self.search_depth = search_depth

    def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        if not self.api_key:
            raise SearchProviderError("Tavily API key is not configured")
        try:
            from tavily import TavilyClient
        except Exception as exc:  # pragma: no cover - depends on optional package availability
            raise SearchProviderError("tavily-python is not available") from exc

        client = TavilyClient(api_key=self.api_key)
        kwargs: dict[str, object] = {
            "query": query.query,
            "max_results": max_results,
            "search_depth": self.search_depth,
            "include_answer": False,
            "include_raw_content": False,
        }
        if query.freshness_days:
            kwargs["days"] = query.freshness_days

        try:
            payload = client.search(**kwargs)
        except Exception as exc:
            raise SearchProviderError(f"Tavily search failed: {exc}") from exc

        raw_results = payload.get("results", []) if isinstance(payload, dict) else []
        results: list[SearchResult] = []
        for index, item in enumerate(raw_results[:max_results], start=1):
            if not isinstance(item, dict):
                continue
            result = _coerce_result(
                query=query,
                title=str(item.get("title") or ""),
                url=str(item.get("url") or ""),
                snippet=str(item.get("content") or item.get("snippet") or ""),
                rank=index,
                provider=self.name,
                published_at=item.get("published_date") or item.get("published_at"),
            )
            if result:
                results.append(result)
        return results


class DuckDuckGoSearchProvider:
    """DuckDuckGo provider with lazy dependency import."""

    name = SearchProviderName.DUCKDUCKGO

    def __init__(self, timeout: int = 12) -> None:
        self.timeout = timeout
        self.last_errors: list[str] = []

    def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        self.last_errors = []
        try:
            from duckduckgo_search import DDGS
        except Exception as exc:
            self.last_errors.append(f"duckduckgo_search unavailable: {exc}")
            return self._search_html(query, max_results=max_results)

        timelimit = _duckduckgo_timelimit(query.freshness_days)
        try:
            with DDGS(timeout=self.timeout) as ddgs:
                raw_results = list(
                    ddgs.text(
                        query.query,
                        safesearch="moderate",
                        timelimit=timelimit,
                        max_results=max_results,
                    )
                )
        except Exception as exc:
            self.last_errors.append(f"DuckDuckGo package search failed: {exc}")
            html_results = self._search_html(query, max_results=max_results)
            if html_results:
                return html_results
            raise SearchProviderError(f"DuckDuckGo search failed: {exc}") from exc

        results: list[SearchResult] = []
        for index, item in enumerate(raw_results[:max_results], start=1):
            if not isinstance(item, dict):
                continue
            result = _coerce_result(
                query=query,
                title=str(item.get("title") or ""),
                url=str(item.get("href") or item.get("url") or ""),
                snippet=str(item.get("body") or item.get("snippet") or ""),
                rank=index,
                provider=self.name,
            )
            if result:
                results.append(result)
        if results:
            return results

        self.last_errors.append("DuckDuckGo package search returned no results")
        return self._search_html(query, max_results=max_results)

    def _search_html(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        """Fallback that avoids a hard dependency on duckduckgo_search."""

        simplified = _simplified_search_text(query)

        for query_text in _dedupe_texts([query.query, simplified]):
            try:
                results = self._search_html_once(query, query_text, max_results=max_results)
            except Exception as exc:
                self.last_errors.append(str(exc))
                results = []
            if results:
                return results

        try:
            results = self._search_bing_html(query, simplified or query.query, max_results=max_results)
        except Exception as exc:
            self.last_errors.append(str(exc))
            results = []
        if results:
            return results

        try:
            return self._search_wikipedia_api(query, simplified or query.query, max_results=max_results)
        except Exception as exc:
            self.last_errors.append(str(exc))
            return []

    def _search_html_once(self, query: SearchQuery, query_text: str, max_results: int = 5) -> list[SearchResult]:
        """Run one DuckDuckGo HTML request and parse organic results."""

        try:
            import httpx
            from bs4 import BeautifulSoup
        except Exception as exc:  # pragma: no cover - dependencies are listed in requirements
            raise SearchProviderError("DuckDuckGo HTML fallback dependencies are not available") from exc

        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query_text)}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
                response = client.get(url)
                response.raise_for_status()
        except Exception as exc:
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers, verify=False) as client:
                    response = client.get(url)
                    response.raise_for_status()
            except Exception as retry_exc:
                raise SearchProviderError(f"DuckDuckGo HTML search failed: {retry_exc}") from exc

        soup = BeautifulSoup(response.text, "lxml")
        items = soup.select(".result")
        results: list[SearchResult] = []
        for item in items:
            link = item.select_one("a.result__a") or item.find("a", href=True)
            if not link:
                continue
            raw_url = str(link.get("href") or "")
            resolved_url = _resolve_duckduckgo_url(raw_url)
            title = link.get_text(" ", strip=True)
            snippet_node = item.select_one(".result__snippet")
            snippet = snippet_node.get_text(" ", strip=True) if snippet_node else item.get_text(" ", strip=True)
            result = _coerce_result(
                query=query,
                title=title,
                url=resolved_url,
                snippet=snippet,
                rank=len(results) + 1,
                provider=self.name,
            )
            if result:
                results.append(result)
            if len(results) >= max_results:
                break
        return results

    def _search_bing_html(self, query: SearchQuery, query_text: str, max_results: int = 5) -> list[SearchResult]:
        """Final HTML fallback when DuckDuckGo is unavailable or challenged."""

        try:
            import httpx
            from bs4 import BeautifulSoup
        except Exception as exc:  # pragma: no cover - dependencies are listed in requirements
            raise SearchProviderError("Bing HTML fallback dependencies are not available") from exc

        url = f"https://www.bing.com/search?q={quote_plus(query_text)}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
                response = client.get(url)
                response.raise_for_status()
        except Exception as exc:
            raise SearchProviderError(f"Bing HTML fallback failed: {exc}") from exc

        soup = BeautifulSoup(response.text, "lxml")
        results: list[SearchResult] = []
        for item in soup.select("li.b_algo"):
            link = item.find("a", href=True)
            if not link:
                continue
            snippet_node = item.select_one(".b_caption p") or item.find("p")
            result = _coerce_result(
                query=query,
                title=link.get_text(" ", strip=True),
                url=str(link.get("href") or ""),
                snippet=snippet_node.get_text(" ", strip=True) if snippet_node else item.get_text(" ", strip=True),
                rank=len(results) + 1,
                provider=self.name,
            )
            if result:
                results.append(result)
            if len(results) >= max_results:
                break
        return results

    def _search_wikipedia_api(self, query: SearchQuery, query_text: str, max_results: int = 5) -> list[SearchResult]:
        """No-key encyclopedia fallback for stable public reference discovery."""

        try:
            import httpx
            from bs4 import BeautifulSoup
        except Exception as exc:  # pragma: no cover - dependencies are listed in requirements
            raise SearchProviderError("Wikipedia fallback dependencies are not available") from exc

        languages = ["zh", "en"] if query.language.value == "zh" else ["en", "zh"]
        headers = {"User-Agent": "NLP-VeriLens/1.0 (https://example.com; contact: student@example.com)"}
        results: list[SearchResult] = []
        for language in languages:
            endpoint = f"https://{language}.wikipedia.org/w/api.php"
            params = {
                "action": "query",
                "list": "search",
                "srsearch": query_text,
                "format": "json",
                "srlimit": max_results,
            }
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=True, headers=headers) as client:
                    response = client.get(endpoint, params=params)
                    response.raise_for_status()
                    payload = response.json()
            except Exception:
                continue
            for item in payload.get("query", {}).get("search", []):
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                snippet = BeautifulSoup(str(item.get("snippet") or ""), "lxml").get_text(" ", strip=True)
                url = f"https://{language}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
                result = _coerce_result(
                    query=query,
                    title=f"Wikipedia: {title}",
                    url=url,
                    snippet=snippet,
                    rank=len(results) + 1,
                    provider=self.name,
                )
                if result:
                    results.append(result)
                if len(results) >= max_results:
                    return results
        return results


class MockSearchProvider:
    """Deterministic offline provider used by tests and demos."""

    name = SearchProviderName.MOCK

    def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        terms = " ".join(query.must_include_terms[:4]) or query.query
        templates = [
            (
                "Mock official evidence",
                "This official-style mock source discusses the claim and includes structured public evidence.",
                SourceType.OFFICIAL,
            ),
            (
                "Mock independent report",
                "This independent mock report provides context, caveats, and possible disagreement.",
                SourceType.MAINSTREAM_MEDIA,
            ),
            (
                "Mock data reference",
                "This mock data reference includes numbers, dates, and comparison points for offline tests.",
                SourceType.DATA_PORTAL,
            ),
        ]
        results: list[SearchResult] = []
        for index, (title_prefix, snippet, source_type) in enumerate(templates[:max_results], start=1):
            slug = hashlib.sha256(f"{query.query_id}:{index}:{query.query}".encode("utf-8")).hexdigest()[:12]
            url = f"https://mock.factcheck.example/evidence/{query.claim_id}/{slug}"
            title = f"{title_prefix}: {terms[:80]}"
            results.append(
                SearchResult(
                    result_id=_result_id(query.query_id, url, self.name),
                    query_id=query.query_id,
                    claim_id=query.claim_id,
                    title=title,
                    url=url,
                    domain=domain_from_url(url),
                    snippet=snippet,
                    published_at=None,
                    rank=index,
                    provider=self.name,
                    source_type=source_type,
                    source_score=source_score(source_type),
                )
            )
        return results


class FallbackSearchProvider:
    """Try providers in order and return the first non-empty result set."""

    name = SearchProviderName.AUTO

    def __init__(self, providers: list[SearchProvider]) -> None:
        self.providers = providers
        self.last_errors: list[str] = []

    def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        self.last_errors = []
        for provider in self.providers:
            try:
                results = provider.search(query, max_results=max_results)
            except Exception as exc:
                self.last_errors.append(f"{provider.name.value}: {exc}")
                continue
            if results:
                return results
        return []


def _duckduckgo_timelimit(freshness_days: int | None) -> str | None:
    if freshness_days is None:
        return None
    if freshness_days <= 1:
        return "d"
    if freshness_days <= 7:
        return "w"
    if freshness_days <= 31:
        return "m"
    return "y"


def _resolve_duckduckgo_url(raw_url: str) -> str:
    if not raw_url:
        return raw_url
    absolute = urljoin("https://duckduckgo.com", raw_url)
    parsed = urlparse(absolute)
    params = parse_qs(parsed.query)
    if "uddg" in params and params["uddg"]:
        return unquote(params["uddg"][0])
    return absolute


def _simplified_search_text(query: SearchQuery) -> str:
    relation_query = _relation_search_text(query.query)
    if relation_query:
        return relation_query

    stopwords = {
        "a",
        "an",
        "the",
        "that",
        "this",
        "article",
        "claims",
        "claim",
        "says",
        "said",
        "viral",
        "post",
        "report",
        "evidence",
        "source",
        "sources",
        "official",
        "data",
        "background",
        "false",
        "debunk",
        "correction",
        "证据",
        "来源",
        "官方",
        "数据",
        "背景",
        "文章称",
        "不实",
        "辟谣",
        "反证",
        "纠错",
    }
    tokens = []
    for token in [*query.must_include_terms, *re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z][A-Za-z\-]{2,}|\d+(?:\.\d+)?%?", query.query)]:
        normalized = token.strip()
        if not normalized:
            continue
        if normalized.lower() in stopwords or normalized in stopwords:
            continue
        if normalized not in tokens:
            tokens.append(normalized)
        if len(tokens) >= 10:
            break
    return " ".join(tokens)[:180].strip()


def _relation_search_text(text: str) -> str:
    for pattern in (
        r"(?:the\s+)?capital(?:\s+city)?\s+of\s+(?P<subject>[A-Z][A-Za-z .\-]{1,40}?)\s+(?:is|was)\s+[A-Z][A-Za-z .\-]{1,30}",
        r"(?P<subject>[A-Z][A-Za-z .\-]{1,40}?)\s+capital(?:\s+city)?\s+(?:is|was)\s+[A-Z][A-Za-z .\-]{1,30}",
    ):
        match = re.search(pattern, text)
        if match:
            subject = re.sub(r"\s+", " ", match.group("subject")).strip(" .,-")
            if subject:
                return f"capital of {subject}"

    match = re.search(
        r"(?P<subject>[\u4e00-\u9fffA-Za-z·.\-]{2,30})(?:的)?(?:首都|首府)(?:是|为|：|:)?\s*[\u4e00-\u9fffA-Za-z·.\-]{2,30}",
        text,
        flags=re.I,
    )
    if match:
        subject = re.sub(r"\s+", "", match.group("subject")).strip("，。,:：;；")
        if subject:
            return f"{subject} 首都"

    return ""


def _dedupe_texts(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = (item or "").strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result


def build_search_provider(settings: Settings, force_mock: bool = False) -> SearchProvider:
    """Build the configured search provider without requiring network access at import time."""

    if force_mock or settings.search_provider == SearchProviderName.MOCK:
        return MockSearchProvider()
    if settings.search_provider == SearchProviderName.TAVILY:
        return TavilySearchProvider(settings.tavily_api_key)
    if settings.search_provider == SearchProviderName.DUCKDUCKGO:
        return DuckDuckGoSearchProvider(timeout=settings.request_timeout_seconds)

    providers: list[SearchProvider] = []
    if settings.tavily_api_key:
        providers.append(TavilySearchProvider(settings.tavily_api_key))
    providers.append(DuckDuckGoSearchProvider(timeout=settings.request_timeout_seconds))
    return FallbackSearchProvider(providers)

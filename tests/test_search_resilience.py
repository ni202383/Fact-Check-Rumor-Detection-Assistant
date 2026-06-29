from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from factcheck.config import Settings
from factcheck.page_fetcher import PageFetcher
from factcheck.schemas import (
    AnalysisRequest,
    FetchStatus,
    Language,
    SearchProviderName,
    SearchQuery,
    SearchQueryType,
    SearchResult,
    SourceType,
)
from factcheck.search_manager import SearchManager
from factcheck.search_providers import DuckDuckGoSearchProvider, _simplified_search_text


def _query() -> SearchQuery:
    return SearchQuery(
        query_id="Q001",
        claim_id="C001",
        query="Japan capital Tokyo",
        query_type=SearchQueryType.PRECISE,
        language=Language.EN,
        must_include_terms=["Japan", "Tokyo"],
        rationale="test",
    )


def _result(snippet: str) -> SearchResult:
    return SearchResult(
        result_id="SR001",
        query_id="Q001",
        claim_id="C001",
        title="Capital of Japan",
        url="https://example.com/capital-of-japan",
        domain="example.com",
        snippet=snippet,
        published_at=None,
        rank=1,
        provider=SearchProviderName.DUCKDUCKGO,
        source_type=SourceType.ENCYCLOPEDIA,
        source_score=0.7,
    )


def test_duckduckgo_html_fallback_parses_results(monkeypatch) -> None:
    html = """
    <html><body>
      <div class="result">
        <a class="result__a" href="/l/?uddg=https%3A%2F%2Fen.wikipedia.org%2Fwiki%2FCapital_of_Japan">
          Capital of Japan - Wikipedia
        </a>
        <a class="result__snippet">Tokyo is commonly treated as the capital of Japan.</a>
      </div>
    </body></html>
    """

    class FakeResponse:
        text = html

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str) -> FakeResponse:
            assert "html.duckduckgo.com" in url
            return FakeResponse()

    monkeypatch.setattr(httpx, "Client", FakeClient)

    results = DuckDuckGoSearchProvider(timeout=1)._search_html(_query(), max_results=3)

    assert len(results) == 1
    assert results[0].url == "https://en.wikipedia.org/wiki/Capital_of_Japan"
    assert "Tokyo" in results[0].snippet
    assert results[0].provider == SearchProviderName.DUCKDUCKGO


def test_duckduckgo_empty_package_results_continue_to_html_fallback(monkeypatch) -> None:
    calls: list[str] = []
    provider = DuckDuckGoSearchProvider(timeout=1)

    class FakeDDGS:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self) -> "FakeDDGS":
            return self

        def __exit__(self, *args) -> None:
            return None

        def text(self, *args, **kwargs) -> list[dict[str, str]]:
            return []

    monkeypatch.setitem(sys.modules, "duckduckgo_search", type("FakeModule", (), {"DDGS": FakeDDGS}))

    def fake_html(query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
        calls.append(query.query)
        return [_result("Tokyo is the capital of Japan.")]

    monkeypatch.setattr(provider, "_search_html", fake_html)

    results = provider.search(_query(), max_results=3)

    assert calls == ["Japan capital Tokyo"]
    assert results
    assert "no results" in " ".join(provider.last_errors)


def test_simplified_search_text_preserves_capital_relation_subject() -> None:
    query = _query().model_copy(update={"query": "The capital of Japan is Osaka evidence source"})

    assert _simplified_search_text(query) == "capital of Japan"


def test_page_fetcher_uses_search_snippet_when_fetch_fails(monkeypatch) -> None:
    settings = Settings(REQUEST_TIMEOUT_SECONDS=1)
    fetcher = PageFetcher(settings)

    def fail_download(url: str) -> tuple[str, str]:
        raise RuntimeError("network blocked")

    monkeypatch.setattr(fetcher, "_download", fail_download)
    doc = fetcher.fetch(_result("Tokyo is commonly treated as the capital of Japan in public references."))

    assert doc.fetch_status == FetchStatus.SUCCESS
    assert "搜索结果摘要证据" in doc.text
    assert doc.error_message is not None
    assert "低权重证据" in doc.error_message
    assert doc.source_score <= 0.35


def test_page_fetcher_does_not_use_short_snippet_as_evidence(monkeypatch) -> None:
    settings = Settings(REQUEST_TIMEOUT_SECONDS=1)
    fetcher = PageFetcher(settings)

    def fail_download(url: str) -> tuple[str, str]:
        raise RuntimeError("network blocked")

    monkeypatch.setattr(fetcher, "_download", fail_download)
    doc = fetcher.fetch(_result("too short"))

    assert doc.fetch_status == FetchStatus.FAILED
    assert not doc.text


def test_page_fetcher_accepts_short_factual_chinese_snippet(monkeypatch) -> None:
    settings = Settings(REQUEST_TIMEOUT_SECONDS=1)
    fetcher = PageFetcher(settings)

    def fail_download(url: str) -> tuple[str, str]:
        raise RuntimeError("network blocked")

    monkeypatch.setattr(fetcher, "_download", fail_download)
    doc = fetcher.fetch(_result("东京是日本首都。"))

    assert doc.fetch_status == FetchStatus.SUCCESS
    assert "东京是日本首都" in doc.text
    assert doc.source_score <= 0.35


def test_page_fetcher_keeps_search_snippet_when_page_fetch_succeeds(monkeypatch) -> None:
    settings = Settings(REQUEST_TIMEOUT_SECONDS=1)
    fetcher = PageFetcher(settings)

    def fake_download(url: str) -> tuple[str, str]:
        return "<html><body><main>正文中只有长篇背景材料。</main></body></html>", url

    monkeypatch.setattr(fetcher, "_download", fake_download)
    doc = fetcher.fetch(_result("Tokyo is the capital of Japan."))

    assert doc.fetch_status == FetchStatus.SUCCESS
    assert "搜索结果摘要" in doc.text
    assert "Tokyo is the capital of Japan" in doc.text
    assert "网页正文" in doc.text


def test_search_manager_seeds_user_source_url_as_traceable_context() -> None:
    class EmptyProvider:
        name = SearchProviderName.MOCK

        def search(self, query: SearchQuery, max_results: int = 5) -> list[SearchResult]:
            return []

    request = AnalysisRequest(
        article_text="测试文章称某产品在2026年已经覆盖所有城市，需要核查公开证据是否支持该说法。",
        title="测试原文",
        source_url="https://news.example.com/story?id=42",
    )

    results = SearchManager(EmptyProvider()).search(request, [_query()])

    assert len(results) == 1
    assert results[0].url == "https://news.example.com/story?id=42"
    assert results[0].claim_id == "C001"
    assert results[0].source_score == 0.25

"""Safe web page fetching and text extraction."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable

from factcheck.config import Settings, get_settings
from factcheck.schemas import EvidenceDocument, FetchStatus, SearchResult
from factcheck.utils import domain_from_url, is_safe_http_url, normalize_url, normalize_whitespace, now_iso, sha256_text


class PageFetcher:
    """Fetch search results into evidence documents with safe failure states."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def fetch_all(self, search_results: Iterable[SearchResult]) -> list[EvidenceDocument]:
        documents: list[EvidenceDocument] = []
        for result in search_results:
            documents.append(self.fetch(result))
        return documents

    def fetch(self, result: SearchResult) -> EvidenceDocument:
        normalized_url = normalize_url(result.url)
        if result.domain == "mock.factcheck.example" or domain_from_url(normalized_url) == "mock.factcheck.example":
            return self._mock_document(result, normalized_url)

        is_safe, reason = is_safe_http_url(normalized_url)
        if not is_safe:
            return self._failure_document(result, normalized_url, FetchStatus.BLOCKED, reason or "blocked URL")

        try:
            html, final_url = self._download(normalized_url)
        except TimeoutError as exc:
            return self._snippet_or_failure_document(result, normalized_url, FetchStatus.TIMEOUT, str(exc))
        except Exception as exc:
            return self._snippet_or_failure_document(result, normalized_url, FetchStatus.FAILED, _safe_error(exc))

        final_safe, final_reason = is_safe_http_url(final_url)
        if not final_safe:
            return self._failure_document(result, final_url, FetchStatus.BLOCKED, final_reason or "blocked redirect URL")

        text = extract_main_text(html, final_url)
        if not text:
            return self._snippet_or_failure_document(
                result,
                final_url,
                FetchStatus.FAILED,
                "no readable main text extracted",
            )

        text = _prepend_snippet_context(result, text)
        return EvidenceDocument(
            doc_id=_doc_id(result.result_id, final_url),
            result_id=result.result_id,
            claim_id=result.claim_id,
            url=final_url,
            domain=domain_from_url(final_url),
            title=result.title,
            text=text,
            published_at=result.published_at,
            fetched_at=now_iso(),
            fetch_status=FetchStatus.SUCCESS,
            error_message=None,
            source_type=result.source_type,
            source_score=result.source_score,
            content_hash=sha256_text(text),
        )

    def _download(self, url: str) -> tuple[str, str]:
        try:
            import httpx
        except Exception as exc:  # pragma: no cover - dependency is part of requirements
            raise RuntimeError("httpx is not available") from exc

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; VeriLensFactCheck/1.0; "
                "+https://example.invalid/verilens)"
            )
        }
        timeout = self.settings.request_timeout_seconds
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
                response = client.get(url)
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise TimeoutError("request timed out") from exc

        content = response.content[: self.settings.max_fetch_bytes]
        encoding = response.encoding or "utf-8"
        return content.decode(encoding, errors="ignore"), str(response.url)

    def _mock_document(self, result: SearchResult, url: str) -> EvidenceDocument:
        text = normalize_whitespace(
            "\n".join(
                [
                    result.title,
                    result.snippet,
                    "Offline mock evidence is used only for tests and local demos.",
                    "The passage contains the query topic, possible supporting context, and uncertainty notes.",
                    "Numeric values, dates, and named entities are preserved when present in the search snippet.",
                ]
            )
        )
        return EvidenceDocument(
            doc_id=_doc_id(result.result_id, url),
            result_id=result.result_id,
            claim_id=result.claim_id,
            url=url,
            domain=domain_from_url(url),
            title=result.title,
            text=text,
            published_at=result.published_at,
            fetched_at=now_iso(),
            fetch_status=FetchStatus.SUCCESS,
            error_message=None,
            source_type=result.source_type,
            source_score=result.source_score,
            content_hash=sha256_text(text),
        )

    def _snippet_or_failure_document(
        self,
        result: SearchResult,
        url: str,
        status: FetchStatus,
        message: str,
    ) -> EvidenceDocument:
        snippet = normalize_whitespace(result.snippet)
        if not _snippet_has_evidence_value(snippet):
            return self._failure_document(result, url, status, message)

        text = normalize_whitespace(
            "\n".join(
                [
                    result.title,
                    "搜索结果摘要证据：",
                    snippet,
                    (
                        "说明：目标网页未能成功抓取或正文抽取失败，本证据仅来自搜索结果摘要，"
                        "权重较低，需要人工打开原网页复核。"
                    ),
                ]
            )
        )
        return EvidenceDocument(
            doc_id=_doc_id(result.result_id, f"{url}#search-snippet"),
            result_id=result.result_id,
            claim_id=result.claim_id,
            url=url,
            domain=domain_from_url(url),
            title=f"{result.title}（搜索摘要）",
            text=text,
            published_at=result.published_at,
            fetched_at=now_iso(),
            fetch_status=FetchStatus.SUCCESS,
            error_message=f"{status.value}: {message[:420]}；已使用搜索摘要作为低权重证据。",
            source_type=result.source_type,
            source_score=min(result.source_score, 0.35),
            content_hash=sha256_text(text),
        )

    def _failure_document(
        self,
        result: SearchResult,
        url: str,
        status: FetchStatus,
        message: str,
    ) -> EvidenceDocument:
        return EvidenceDocument(
            doc_id=_doc_id(result.result_id, url),
            result_id=result.result_id,
            claim_id=result.claim_id,
            url=url,
            domain=domain_from_url(url) if "://" in url else result.domain,
            title=result.title,
            text="",
            published_at=result.published_at,
            fetched_at=now_iso(),
            fetch_status=status,
            error_message=message[:500],
            source_type=result.source_type,
            source_score=result.source_score,
            content_hash=sha256_text(f"{status.value}:{url}:{message}"),
        )


def extract_main_text(html: str, url: str) -> str:
    """Extract readable text with trafilatura first and BeautifulSoup as fallback."""

    extracted = ""
    try:
        import trafilatura

        extracted = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        ) or ""
    except Exception:
        extracted = ""

    if not extracted:
        extracted = _beautifulsoup_text(html)
    return normalize_whitespace(extracted)


def _prepend_snippet_context(result: SearchResult, text: str) -> str:
    snippet = normalize_whitespace(result.snippet)
    if not _snippet_has_evidence_value(snippet):
        return text
    return normalize_whitespace(
        "\n".join(
            [
                result.title,
                "搜索结果摘要：",
                snippet,
                "网页正文：",
                text,
            ]
        )
    )


def _beautifulsoup_text(html: str) -> str:
    try:
        from bs4 import BeautifulSoup
    except Exception:  # pragma: no cover - dependency is part of requirements
        return ""

    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav", "form"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    return main.get_text("\n", strip=True)


def _doc_id(result_id: str, url: str) -> str:
    digest = hashlib.sha256(f"{result_id}:{url}".encode("utf-8")).hexdigest()[:16]
    return f"doc_{digest}"


def _safe_error(exc: Exception) -> str:
    message = str(exc) or exc.__class__.__name__
    return message.replace("\n", " ")[:500]


def _snippet_has_evidence_value(snippet: str) -> bool:
    if not snippet:
        return False
    tokens = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z][A-Za-z\-]{2,}|\d+(?:\.\d+)?%?", snippet)
    if len(snippet) >= 30:
        return True
    evidence_patterns = (r"\d", r"首都|首府|capital", r"支持|不支持|cannot|support|supports")
    if any(re.search(pattern, snippet, flags=re.I) for pattern in evidence_patterns):
        return bool(tokens)
    return len(tokens) >= 4

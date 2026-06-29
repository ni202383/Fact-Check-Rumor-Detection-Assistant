from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.passage_ranker import PassageRanker
from factcheck.schemas import (
    Claim,
    ClaimType,
    EvidenceDocument,
    FetchStatus,
    Language,
    SearchDepth,
    SearchQuery,
    SearchQueryType,
    SourceType,
)


def _claim() -> Claim:
    return Claim(
        claim_id="C001",
        original_text="The capital of Japan is Osaka.",
        normalized_claim="The capital of Japan is Osaka.",
        claim_type=ClaimType.EVENT,
        entities=["Japan", "Osaka"],
        numbers=[],
        checkability_score=0.8,
        importance_score=0.7,
        priority_score=0.74,
        is_sensitive_domain=False,
    )


def _query() -> SearchQuery:
    return SearchQuery(
        query_id="Q001",
        claim_id="C001",
        query="capital of Japan",
        query_type=SearchQueryType.PRECISE,
        language=Language.EN,
        must_include_terms=["Japan", "capital"],
        rationale="test",
    )


def _doc(doc_id: str, title: str, text: str) -> EvidenceDocument:
    return EvidenceDocument(
        doc_id=doc_id,
        result_id=doc_id.replace("D", "R"),
        claim_id="C001",
        url=f"https://example.com/{doc_id}",
        domain="example.com",
        title=title,
        text=text,
        fetched_at="2026-01-01T00:00:00+00:00",
        fetch_status=FetchStatus.SUCCESS,
        source_type=SourceType.ENCYCLOPEDIA,
        source_score=0.62,
        content_hash=doc_id,
    )


def test_passage_ranker_prioritizes_direct_relation_evidence() -> None:
    direct = _doc(
        "D001",
        "Capital of Japan",
        "搜索结果摘要：The capital of Japan is Tokyo. Throughout history, the national capital of Japan changed.",
    )
    noisy = _doc(
        "D002",
        "Capital punishment in Japan",
        ("Capital punishment is a legal penalty in Japan. " * 80).strip(),
    )

    passages = PassageRanker().rank([_claim()], [_query()], [noisy, direct], SearchDepth.QUICK)

    assert passages
    assert passages[0].doc_id == "D001"
    assert "Tokyo" in passages[0].text


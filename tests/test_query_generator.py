from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.llm_client import MockLLMClient
from factcheck.query_generator import QueryGenerator
from factcheck.schemas import AnalysisRequest, Claim, ClaimType, Language


def test_query_generator_infers_english_language_when_request_is_auto() -> None:
    request = AnalysisRequest(
        article_text="The capital of Japan is Osaka. This factual geography claim needs public evidence.",
        language=Language.AUTO,
    )
    claim = Claim(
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

    queries = QueryGenerator(MockLLMClient()).generate(request, [claim])

    assert queries
    assert {query.language for query in queries} == {Language.EN}


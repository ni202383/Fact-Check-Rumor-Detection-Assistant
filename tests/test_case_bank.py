from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.preprocessor import Preprocessor
from factcheck.schemas import AnalysisRequest
from tests.factcheck_case_bank import CASE_BANK


def test_case_bank_has_required_size_and_coverage() -> None:
    assert len(CASE_BANK) >= 80
    families = Counter(str(case["family"]) for case in CASE_BANK)
    for family in ("supported", "refuted", "misleading", "outdated", "numeric", "insufficient", "mixed"):
        assert families[family] >= 10
    assert any(case["title"] and not case["source_url"] for case in CASE_BANK)
    assert any(case["source_url"] and not case["title"] for case in CASE_BANK)
    assert any(case["title"] and case["source_url"] for case in CASE_BANK)
    assert any(not case["title"] and not case["source_url"] for case in CASE_BANK)


@pytest.mark.parametrize("case", CASE_BANK, ids=lambda case: str(case["case_id"]))
def test_case_bank_requests_are_schema_valid_and_preprocessable(case: dict[str, str | None]) -> None:
    request = AnalysisRequest(
        article_text=str(case["text"]),
        title=case["title"],
        source_url=case["source_url"],
        max_claims=5,
        search_depth="quick",
    )
    cleaned = Preprocessor().process(request)

    assert cleaned.normalized_text
    assert 0 < len(cleaned.normalized_text) < 12000
    assert cleaned.language.value in {"zh", "en", "mixed"}

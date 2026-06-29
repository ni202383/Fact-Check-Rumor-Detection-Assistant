from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.numeric_checker import NumericChecker
from factcheck.schemas import Claim, ClaimType, EvidencePassage, SourceType


def make_claim(text: str, normalized: str | None = None) -> Claim:
    return Claim(
        claim_id="C001",
        original_text=text,
        normalized_claim=normalized or text,
        claim_type=ClaimType.STATISTIC,
        entities=["示例地区"],
        numbers=[],
        time_scope=None,
        location_scope="示例地区",
        checkability_score=0.9,
        importance_score=0.8,
        priority_score=0.84,
        is_sensitive_domain=False,
    )


def make_passage(text: str, passage_id: str = "P001") -> EvidencePassage:
    return EvidencePassage(
        passage_id=passage_id,
        doc_id="D001",
        claim_id="C001",
        text=text,
        start_char=0,
        end_char=len(text),
        bm25_score=0.8,
        source_score=0.9 if SourceType.OFFICIAL else 0.9,
        freshness_score=0.9,
        query_match_score=0.8,
        final_rank_score=0.85,
        rank=1,
        url="https://example.gov.cn/report",
        title="示例统计公报",
    )


def test_numeric_checker_detects_percentages_counts_years_and_money() -> None:
    claim = make_claim("2024年收入达到12.5亿元，覆盖300万人，占比50%。")

    check = NumericChecker().check(claim, [])

    detected = " ".join(check["detected_numbers"])
    assert "2024" in detected
    assert "12.5亿元" in detected
    assert "300万人" in detected
    assert "50%" in detected


def test_numeric_checker_matches_numbers_within_five_percent() -> None:
    claim = make_claim("2024年示例地区新能源占比达到50%。")
    passages = [make_passage("官方公报显示，2024年示例地区新能源占比为48%。")]

    check = NumericChecker().check(claim, passages)

    assert any("50%" in item and "48%" in item for item in check["matched_numbers"])
    assert check["unit_issues"] == []


def test_numeric_checker_flags_large_numeric_differences() -> None:
    claim = make_claim("示例地区新能源占比达到50%。")
    passages = [make_passage("官方公报显示，示例地区新能源占比为30%。")]

    check = NumericChecker().check(claim, passages)

    assert any("50%" in item and "30%" in item for item in check["mismatched_numbers"])


def test_numeric_checker_flags_unit_mismatches() -> None:
    claim = make_claim("该项目覆盖50万人。")
    passages = [make_passage("官方资料显示，该项目覆盖50亿元资金规模。")]

    check = NumericChecker().check(claim, passages)

    assert any("50万人" in item and "50亿元" in item for item in check["unit_issues"])


def test_numeric_checker_flags_year_conflicts() -> None:
    claim = make_claim("2023年示例地区新增病例为100例。")
    passages = [make_passage("2024年官方通报显示，示例地区新增病例为100例。")]

    check = NumericChecker().check(claim, passages)

    assert any("2023" in item and "2024" in item for item in check["mismatched_numbers"])

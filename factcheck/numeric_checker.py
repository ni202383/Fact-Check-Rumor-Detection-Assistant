"""Numeric, percentage, date, and unit consistency checks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from factcheck.schemas import Claim, EvidencePassage


@dataclass(frozen=True)
class NumericMention:
    raw: str
    value: float | None
    unit: str
    kind: str
    context: str


class NumericChecker:
    """Compare numeric mentions in a claim with numeric mentions in evidence."""

    def check(self, claim: Claim, evidence_passages: list[EvidencePassage]) -> dict[str, list[str]]:
        claim_mentions = _extract_mentions(claim.normalized_claim)
        passage_mentions: list[NumericMention] = []
        for passage in evidence_passages:
            passage_mentions.extend(_extract_mentions(passage.text, prefix=f"{passage.passage_id}: "))

        result = {
            "detected_numbers": [_format_mention(mention) for mention in claim_mentions],
            "matched_numbers": [],
            "mismatched_numbers": [],
            "unit_issues": [],
        }
        if not claim_mentions:
            return result
        if not passage_mentions:
            result["mismatched_numbers"].append("声明包含数字，但证据片段中未找到可比较数字")
            return result

        for claim_mention in claim_mentions:
            comparable = [mention for mention in passage_mentions if _same_kind_or_unit(claim_mention, mention)]
            if not comparable:
                same_value = [
                    mention
                    for mention in passage_mentions
                    if claim_mention.value is not None
                    and mention.value is not None
                    and math.isclose(claim_mention.value, mention.value)
                ]
                if same_value:
                    best_unit_conflict = same_value[0]
                    result["unit_issues"].append(
                        f"{claim_mention.raw} 与证据 {best_unit_conflict.context}{best_unit_conflict.raw} 单位不同"
                    )
                else:
                    result["unit_issues"].append(f"{claim_mention.raw}: 证据中缺少相同类型或单位的数字")
                continue

            best = min(comparable, key=lambda mention: _relative_gap(claim_mention.value, mention.value))
            if claim_mention.value is None or best.value is None:
                if claim_mention.raw == best.raw:
                    result["matched_numbers"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 一致")
                else:
                    result["unit_issues"].append(f"{claim_mention.raw}: 无法进行数值化比较")
                continue

            if claim_mention.kind == "date" and best.kind == "date" and claim_mention.value != best.value:
                result["mismatched_numbers"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 年份或日期不一致")
                continue
            if claim_mention.kind == "date" and best.kind == "date" and claim_mention.value == best.value:
                result["matched_numbers"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 一致")
                continue

            if _units_conflict(claim_mention, best):
                result["unit_issues"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 单位不同")
                continue

            gap = _relative_gap(claim_mention.value, best.value)
            if gap <= 0.05:
                result["matched_numbers"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 基本一致")
            elif gap >= 0.20:
                result["mismatched_numbers"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 差异较大")
            else:
                result["unit_issues"].append(f"{claim_mention.raw} 与证据 {best.context}{best.raw} 存在轻微差异，需人工复核")

        return result


def _extract_mentions(text: str, prefix: str = "") -> list[NumericMention]:
    mentions: list[NumericMention] = []
    occupied_spans: list[tuple[int, int]] = []
    for match in re.finditer(
        r"(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>%|％|个百分点|万人|亿元|亿美元|万元|元|年|月|日|倍|例|个|项|人)?",
        text,
    ):
        raw = match.group(0).strip()
        if not raw:
            continue
        number = float(match.group("number"))
        unit = _normalize_unit(match.group("unit") or "")
        kind = _kind(unit, raw)
        mentions.append(
            NumericMention(
                raw=raw,
                value=number,
                unit=unit,
                kind=kind,
                context=prefix + _context_window(text, match.start(), match.end()),
            )
        )
        occupied_spans.append((match.start(), match.end()))

    for match in re.finditer(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", text):
        if any(match.start() >= start and match.end() <= end for start, end in occupied_spans):
            continue
        raw = match.group(1)
        mentions.append(
            NumericMention(
                raw=raw,
                value=float(raw),
                unit="year",
                kind="date",
                context=prefix + _context_window(text, match.start(), match.end()),
            )
        )

    return _dedupe_mentions(mentions)


def _normalize_unit(unit: str) -> str:
    mapping = {
        "％": "%",
        "%": "%",
        "个百分点": "percentage_point",
        "万人": "10k_people",
        "亿元": "100m_yuan",
        "亿美元": "100m_usd",
        "万元": "10k_yuan",
        "元": "yuan",
        "年": "year_suffix",
        "月": "month_suffix",
        "日": "day_suffix",
        "倍": "times",
        "例": "cases",
        "个": "count",
        "项": "count",
        "人": "people",
    }
    return mapping.get(unit, unit)


def _kind(unit: str, raw: str) -> str:
    if unit in {"%", "percentage_point"}:
        return "percentage"
    if unit in {"year", "year_suffix", "month_suffix", "day_suffix"} or re.fullmatch(r"19\d{2}|20\d{2}", raw):
        return "date"
    if unit in {"100m_yuan", "100m_usd", "10k_yuan", "yuan"}:
        return "money"
    if unit in {"people", "10k_people", "cases"}:
        return "people_or_cases"
    return "number"


def _same_kind_or_unit(left: NumericMention, right: NumericMention) -> bool:
    return left.kind == right.kind or (left.unit and left.unit == right.unit)


def _units_conflict(left: NumericMention, right: NumericMention) -> bool:
    if not left.unit or not right.unit:
        return False
    equivalent = {left.unit, right.unit}
    if equivalent <= {"%", "percentage_point"}:
        return False
    return left.unit != right.unit


def _relative_gap(left: float | None, right: float | None) -> float:
    if left is None or right is None:
        return math.inf
    baseline = max(abs(left), 1.0)
    return abs(left - right) / baseline


def _context_window(text: str, start: int, end: int, width: int = 24) -> str:
    left = max(0, start - width)
    right = min(len(text), end + width)
    return text[left:right].strip()


def _format_mention(mention: NumericMention) -> str:
    return mention.raw if not mention.unit else f"{mention.raw} ({mention.kind})"


def _dedupe_mentions(mentions: list[NumericMention]) -> list[NumericMention]:
    seen: set[tuple[str, str, str]] = set()
    result: list[NumericMention] = []
    for mention in mentions:
        key = (mention.raw, mention.unit, mention.context)
        if key in seen:
            continue
        seen.add(key)
        result.append(mention)
    return result

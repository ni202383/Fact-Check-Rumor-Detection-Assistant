"""Output language policy shared by report and verdict generation."""

from __future__ import annotations

import re

from factcheck.schemas import Language


def output_language_for_text(text: str, requested: Language | None = None) -> Language:
    """Return the user-facing answer language.

    English-only input receives English output. Chinese and mixed input receive
    Chinese output so bilingual questions still get a stable Chinese report.
    """

    if requested == Language.EN:
        return Language.EN
    if requested in {Language.ZH, Language.MIXED}:
        return Language.ZH

    has_zh = bool(re.search(r"[\u4e00-\u9fff]", text or ""))
    has_en = bool(re.search(r"[A-Za-z]", text or ""))
    if has_en and not has_zh:
        return Language.EN
    return Language.ZH


def text_matches_output_language(text: str, language: Language) -> bool:
    """Conservative check for generated user-facing prose."""

    if not text.strip():
        return False
    has_zh = bool(re.search(r"[\u4e00-\u9fff]", text))
    has_en = bool(re.search(r"[A-Za-z]", text))
    if language == Language.EN:
        return has_en and not has_zh
    return has_zh


def fields_match_output_language(fields: list[str], language: Language) -> bool:
    """Check all non-empty prose fields against the target output language."""

    checked = [field for field in fields if field.strip()]
    return bool(checked) and all(text_matches_output_language(field, language) for field in checked)

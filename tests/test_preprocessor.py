from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.preprocessor import Preprocessor
from factcheck.schemas import AnalysisRequest, Language


def test_preprocessor_normalizes_whitespace_preserves_original_and_detects_zh() -> None:
    text = "  示例新闻称，2024年示例地区新能源发电量占比达到50%。\n\n\n这一说法随后被多家媒体转载。  "
    request = AnalysisRequest(article_text=text)

    cleaned = Preprocessor().process(request)

    assert cleaned.original_text == request.article_text
    assert cleaned.normalized_text == "示例新闻称，2024年示例地区新能源发电量占比达到50%。\n\n这一说法随后被多家媒体转载。"
    assert cleaned.language == Language.ZH
    assert len(cleaned.sentences) >= 2
    assert all(sentence.strip() == sentence for sentence in cleaned.sentences)


def test_preprocessor_splits_chinese_and_english_sentences() -> None:
    text = (
        "示例公司称该药物三天内可以完全预防某疾病。"
        "Experts said the evidence remains limited. "
        "2024年相关机构发布了新的提示。"
    )
    request = AnalysisRequest(article_text=text)

    cleaned = Preprocessor().process(request)

    assert cleaned.language == Language.MIXED
    assert any("该药物三天内" in sentence for sentence in cleaned.sentences)
    assert any("Experts said" in sentence for sentence in cleaned.sentences)
    assert any("2024年相关机构" in sentence for sentence in cleaned.sentences)


def test_preprocessor_respects_explicit_language_setting() -> None:
    request = AnalysisRequest(
        article_text="This article says the city reduced emissions by 35 percent in 2024.",
        language=Language.EN,
    )

    cleaned = Preprocessor().process(request)

    assert cleaned.language == Language.EN
    assert cleaned.sentences == ["This article says the city reduced emissions by 35 percent in 2024."]


def test_preprocessor_rejects_text_over_runtime_limit() -> None:
    request = AnalysisRequest(article_text="这是一段足够长的测试文本，确保请求模型本身可以通过校验。")

    with pytest.raises(ValueError):
        Preprocessor(max_input_chars=10).process(request)

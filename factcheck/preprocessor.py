"""Input normalization, sentence splitting, and language detection."""

from __future__ import annotations

import re

from factcheck.schemas import AnalysisRequest, CleanedInput, Language
from factcheck.utils import normalize_whitespace


class Preprocessor:
    """Prepare raw article text for claim extraction."""

    def __init__(self, max_input_chars: int = 12000) -> None:
        self.max_input_chars = max_input_chars

    def process(self, request: AnalysisRequest) -> CleanedInput:
        """Clean text, split it into sentence-like units, and detect language."""

        text = request.article_text.strip()
        if not text or len(text) >= self.max_input_chars:
            raise ValueError(f"请输入非空且少于 {self.max_input_chars} 字符的文本")

        normalized = normalize_whitespace(text)
        normalized = self._normalize_punctuation_runs(normalized)
        sentences = self.split_sentences(normalized)
        language = self.detect_language(normalized) if request.language == Language.AUTO else request.language

        return CleanedInput(
            original_text=request.article_text,
            normalized_text=normalized,
            sentences=sentences,
            language=language,
        )

    @staticmethod
    def detect_language(text: str) -> Language:
        """Detect zh/en/mixed using a conservative character-ratio heuristic."""

        if not text.strip():
            return Language.AUTO

        chinese_count = len(re.findall(r"[\u4e00-\u9fff]", text))
        latin_count = len(re.findall(r"[A-Za-z]", text))
        if chinese_count and latin_count:
            return Language.MIXED
        total = chinese_count + latin_count
        if total == 0:
            return Language.AUTO

        chinese_ratio = chinese_count / total
        latin_ratio = latin_count / total
        if chinese_ratio >= 0.65:
            return Language.ZH
        if latin_ratio >= 0.75:
            return Language.EN
        return Language.MIXED

    @staticmethod
    def split_sentences(text: str) -> list[str]:
        """Split Chinese/English text into stable chunks without dropping text."""

        normalized = normalize_whitespace(text)
        if not normalized:
            return []

        pieces = re.split(r"(?<=[。！？!?；;])\s*|\n+", normalized)
        sentences: list[str] = []
        buffer = ""

        for raw_piece in pieces:
            piece = normalize_whitespace(raw_piece)
            if not piece:
                continue

            candidate = f"{buffer} {piece}".strip() if buffer else piece
            if _is_short_fragment(candidate):
                buffer = candidate
                continue

            sentences.append(candidate)
            buffer = ""

        if buffer:
            if sentences and len(buffer) < 80:
                sentences[-1] = f"{sentences[-1]} {buffer}".strip()
            else:
                sentences.append(buffer)

        return _split_very_long_sentences(sentences)

    @staticmethod
    def _normalize_punctuation_runs(text: str) -> str:
        text = re.sub(r"([。！？!?；;]){2,}", r"\1", text)
        text = re.sub(r"\s+([。！？!?；;,.，、])", r"\1", text)
        return text.strip()


def _is_short_fragment(text: str) -> bool:
    if re.search(r"[\u4e00-\u9fff]", text):
        return len(re.findall(r"[\u4e00-\u9fff]", text)) < 8
    return len(re.findall(r"[A-Za-z]+", text)) < 5


def _split_very_long_sentences(sentences: list[str], max_chars: int = 450) -> list[str]:
    """Keep prompt chunks manageable while preserving original order."""

    result: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            result.append(sentence)
            continue

        parts = re.split(r"(?<=[，,、:：])\s*", sentence)
        current = ""
        for part in parts:
            if not part:
                continue
            if len(current) + len(part) + 1 <= max_chars:
                current = f"{current}{part}" if not current else f"{current} {part}"
            else:
                if current:
                    result.append(current.strip())
                current = part
        if current:
            result.append(current.strip())
    return result

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.schemas import Claim, ClaimType, EvidencePassage, StanceLabel
from factcheck.stance_classifier import StanceClassifier


class FailingLLMClient:
    def chat_json(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise RuntimeError("LLM intentionally unavailable in this unit test")


class InsufficientLLMClient:
    def chat_json(self, *args: object, **kwargs: object) -> dict[str, object]:
        return {
            "claim_id": "C001",
            "stance_label": "insufficient_evidence",
            "confidence": 0.35,
            "fact_explanation": "LLM says evidence is insufficient.",
            "reasoning_summary": "LLM fallback fixture.",
            "evidence_used": [],
            "supporting_points": [],
            "contradicting_points": [],
            "uncertain_points": ["fixture"],
            "numeric_check": {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []},
            "recommended_user_action": "manual review",
        }


class SupportedLLMClient:
    def chat_json(self, *args: object, **kwargs: object) -> dict[str, object]:
        return {
            "claim_id": "C001",
            "stance_label": "supported",
            "confidence": 0.8,
            "fact_explanation": "Fixture incorrectly supports the claim.",
            "reasoning_summary": "Fixture response should be rule-reviewed.",
            "evidence_used": ["P001"],
            "supporting_points": ["fixture"],
            "contradicting_points": [],
            "uncertain_points": [],
            "numeric_check": {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []},
            "recommended_user_action": "manual review",
        }


def _claim(text: str, claim_id: str = "C001") -> Claim:
    return Claim(
        claim_id=claim_id,
        original_text=text,
        normalized_claim=text,
        claim_type=ClaimType.EVENT,
        entities=[],
        numbers=[],
        checkability_score=0.8,
        importance_score=0.7,
        priority_score=0.74,
        is_sensitive_domain=False,
    )


def _passage(text: str, passage_id: str = "P001", doc_id: str = "D001") -> EvidencePassage:
    return EvidencePassage(
        passage_id=passage_id,
        doc_id=doc_id,
        claim_id="C001",
        text=text,
        start_char=0,
        end_char=len(text),
        bm25_score=0.8,
        source_score=0.7,
        freshness_score=0.8,
        query_match_score=0.8,
        final_rank_score=0.8,
        rank=1,
        url="https://example.com/evidence",
        title="Evidence",
    )


def test_rule_based_stance_detects_capital_fact_conflict() -> None:
    classifier = StanceClassifier(FailingLLMClient())
    claim = _claim("The capital of Japan is Osaka.")
    passages = [
        _passage("Tokyo is the capital of Japan and the seat of the national government."),
        _passage("Japan's capital city is Tokyo.", passage_id="P002", doc_id="D002"),
    ]

    verdict = classifier.classify(claim, passages, {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []})

    assert verdict.stance_label == StanceLabel.REFUTED
    assert verdict.confidence > 0.55
    assert verdict.evidence_used
    assert verdict.contradicting_points


def test_rule_based_stance_detects_denied_multimodal_capability_conflict() -> None:
    classifier = StanceClassifier(FailingLLMClient())
    claim = _claim("某科技文章称，目前所有主流AI产品都只能处理文本，不能处理图片、音频或视频。")
    passages = [
        _passage("官方文档称该模型支持文本、图片、音频和视频输入，可用于多模态理解。"),
        _passage("The product supports image, audio, and video inputs.", passage_id="P002", doc_id="D002"),
    ]

    verdict = classifier.classify(claim, passages, {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []})

    assert verdict.stance_label == StanceLabel.REFUTED
    conflict_text = " ".join(verdict.contradicting_points)
    assert all(term in conflict_text for term in ("图片", "音频", "视频"))
    assert verdict.evidence_used


def test_llm_insufficient_is_reviewed_when_evidence_has_explicit_conflict() -> None:
    classifier = StanceClassifier(InsufficientLLMClient())
    claim = _claim("日本的首都是大阪。")
    passages = [
        _passage("东京是日本的首都，也是日本政治和行政中心。"),
        _passage("日本首都为东京。", passage_id="P002", doc_id="D002"),
    ]

    verdict = classifier.classify(claim, passages, {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []})

    assert verdict.stance_label == StanceLabel.REFUTED
    assert verdict.confidence > 0.55
    assert verdict.evidence_used


def test_llm_supported_is_reviewed_when_evidence_has_explicit_conflict() -> None:
    classifier = StanceClassifier(SupportedLLMClient())
    claim = _claim("The capital of Japan is Osaka.")
    passages = [
        _passage("Tokyo is the capital of Japan and the seat of the national government."),
        _passage("Japan's capital city is Tokyo.", passage_id="P002", doc_id="D002"),
    ]

    verdict = classifier.classify(claim, passages, {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []})

    assert verdict.stance_label == StanceLabel.REFUTED
    assert verdict.confidence > 0.55
    assert verdict.contradicting_points

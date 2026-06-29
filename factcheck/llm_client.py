"""LLM client abstractions and deterministic mock responses."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

from factcheck.config import Settings


class LLMOutputParseError(RuntimeError):
    """Raised when an LLM response cannot be parsed as a JSON object."""


class LLMClient(Protocol):
    """Minimal interface used by NLP modules."""

    def chat_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict[str, Any]:
        """Return a parsed JSON object from a chat completion."""


class OpenAICompatibleLLMClient:
    """OpenAI-compatible client that accepts only strict JSON object output."""

    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY or DEEPSEEK-V4-API is required for real LLM calls")
        if not settings.openai_model:
            raise RuntimeError("OPENAI_MODEL is required for real LLM calls")

        from openai import OpenAI

        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)

    def chat_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict[str, Any]:
        """Call the model and parse a JSON object, retrying repair prompts twice."""

        prompt = user_prompt
        last_output = ""
        last_error = ""
        for attempt in range(3):
            if attempt:
                prompt = (
                    user_prompt
                    + "\n\nThe previous response was not valid JSON. "
                    "Return only one strict JSON object, without Markdown, prose, or code fences."
                    + f"\nParse error: {last_error}"
                    + f"\nPrevious response excerpt: {last_output[:700]}"
                )

            last_output = self._complete(system_prompt, prompt)
            try:
                parsed = json.loads(_extract_json_object(last_output))
            except Exception as exc:  # noqa: BLE001 - stored for a repair prompt.
                last_error = str(exc)
                continue

            if isinstance(parsed, dict):
                return parsed
            last_error = "JSON root must be an object"

        raise LLMOutputParseError(f"{schema_name} JSON parse failed after 3 attempts")

    def _complete(self, system_prompt: str, user_prompt: str) -> str:
        response = self.client.chat.completions.create(
            model=self.settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        system_prompt
                        + "\nYou must return strict JSON only. Do not include Markdown or explanations."
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or "{}"


class MockLLMClient:
    """Deterministic LLM substitute for offline tests and demos."""

    def chat_json(self, system_prompt: str, user_prompt: str, schema_name: str) -> dict[str, Any]:
        if schema_name == "claim_extraction":
            return self._mock_claim_extraction(user_prompt)
        if schema_name == "query_generation":
            return self._mock_query_generation(user_prompt)
        if schema_name == "stance_classification":
            return self._mock_stance_classification(user_prompt)
        if schema_name == "article_report":
            return {
                "overall_verdict": "基于可用证据，文章中部分说法需要谨慎核查，不能只按标题或单一来源传播。",
                "summary": "系统已根据检索证据、数字一致性和声明级判定生成整体风险提示。",
                "limitations": ["MockLLMClient 仅用于离线测试，不代表真实外部检索结论。"],
            }
        return {}

    def _mock_claim_extraction(self, user_prompt: str) -> dict[str, Any]:
        article = _extract_block(user_prompt, "ARTICLE_TEXT")
        sentences = _split_sentences(article)
        candidates = [sentence for sentence in sentences if _looks_checkable(sentence)]
        if not candidates and sentences:
            candidates = sentences[:1]
        if not candidates:
            candidates = ["示例地区今年新增病例比去年下降 20%"]

        claims: list[dict[str, Any]] = []
        ignored: list[dict[str, str]] = []
        for index, sentence in enumerate(sentences):
            if sentence not in candidates:
                ignored.append({"text": sentence, "ignored_reason": "缺少明确事实主张或难以公开核查"})

        for index, sentence in enumerate(candidates[:5], start=1):
            claim_type = _guess_claim_type(sentence)
            checkability = 0.88 if _contains_number_or_date(sentence) else 0.68
            importance = 0.82 if claim_type in {"health", "finance", "legal"} else 0.68
            claims.append(
                {
                    "claim_id": f"C{index:03d}",
                    "original_text": sentence,
                    "normalized_claim": sentence.strip("。！？!? "),
                    "claim_type": claim_type,
                    "entities": _extract_entities(sentence),
                    "numbers": _extract_number_strings(sentence),
                    "time_scope": _extract_time_scope(sentence),
                    "location_scope": None,
                    "checkability_score": checkability,
                    "importance_score": importance,
                    "is_sensitive_domain": claim_type in {"health", "finance", "legal"},
                    "ignored_reason": None,
                }
            )

        return {"claims": claims, "ignored_sentences": ignored}

    def _mock_query_generation(self, user_prompt: str) -> dict[str, Any]:
        claim_id = _json_field(user_prompt, "claim_id") or "C001"
        claim = _json_field(user_prompt, "normalized_claim") or "示例声明"
        language = _json_field(user_prompt, "language") or "zh"
        return {
            "queries": [
                {
                    "query_id": f"Q-{claim_id}-precise",
                    "claim_id": claim_id,
                    "query": f"{claim} 证据 来源",
                    "query_type": "precise",
                    "language": language,
                    "must_include_terms": _keywords(claim, limit=4),
                    "rationale": "直接检索原声明中的关键实体、数字和结论",
                },
                {
                    "query_id": f"Q-{claim_id}-neutral",
                    "claim_id": claim_id,
                    "query": f"{claim} 官方 数据 背景",
                    "query_type": "neutral",
                    "language": language,
                    "must_include_terms": [],
                    "rationale": "检索中立背景资料和权威来源",
                },
                {
                    "query_id": f"Q-{claim_id}-counter",
                    "claim_id": claim_id,
                    "query": f"{claim} 不实 辟谣 反证",
                    "query_type": "counter",
                    "language": language,
                    "must_include_terms": [],
                    "rationale": "检索反证、辟谣或不同结论",
                },
            ]
        }

    def _mock_stance_classification(self, user_prompt: str) -> dict[str, Any]:
        claim_id = _json_field(user_prompt, "claim_id") or "C001"
        payload = _extract_json_payload(user_prompt, "STANCE_INPUT_JSON")
        passage_ids = re.findall(r'"passage_id"\s*:\s*"([^"]+)"', payload)
        mismatch_count = len(re.findall(r'"mismatched_numbers"\s*:\s*\[[^\]]*[^ \]]', payload))
        evidence_text = " ".join(re.findall(r'"text"\s*:\s*"([^"]*)"', payload)).lower()

        if not passage_ids:
            return {
                "claim_id": claim_id,
                "stance_label": "insufficient_evidence",
                "confidence": 0.35,
                "fact_explanation": "没有可用证据片段，因此不能确认该声明。",
                "reasoning_summary": "判定仅允许基于证据片段；当前证据为空。",
                "evidence_used": [],
                "supporting_points": [],
                "contradicting_points": [],
                "uncertain_points": ["未获得可核查来源"],
                "numeric_check": _empty_numeric_check(),
                "recommended_user_action": "暂缓转发，等待更多可靠来源。",
            }

        if mismatch_count or any(token in evidence_text for token in ["不实", "谣言", "false", "refute"]):
            label = "misleading"
            confidence = 0.64 if len(passage_ids) >= 2 else 0.55
            explanation = "证据片段显示该声明可能包含夸大、数字不一致或与来源内容不完全相符。"
            reasoning = "证据中出现反证或数字冲突，因此不能按原文完整支持。"
            support = []
            contradict = ["证据与原声明存在不一致或反证信号"]
        else:
            label = "supported" if len(passage_ids) >= 2 else "insufficient_evidence"
            confidence = 0.66 if len(passage_ids) >= 2 else 0.55
            explanation = (
                "多个证据片段与该声明的主要事实方向一致。"
                if len(passage_ids) >= 2
                else "目前只有较少证据，不能给出高置信度结论。"
            )
            reasoning = "判定依据来自传入的证据片段，而非模型自身知识。"
            support = ["证据片段与声明主题和关键事实存在重合"]
            contradict = []

        return {
            "claim_id": claim_id,
            "stance_label": label,
            "confidence": confidence,
            "fact_explanation": explanation,
            "reasoning_summary": reasoning,
            "evidence_used": passage_ids[:3],
            "supporting_points": support,
            "contradicting_points": contradict,
            "uncertain_points": [] if len(passage_ids) >= 2 else ["独立来源数量不足"],
            "numeric_check": _empty_numeric_check(),
            "recommended_user_action": "查看证据来源和发布时间后再传播。",
        }


def _extract_json_object(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped, flags=re.IGNORECASE).strip()
        stripped = re.sub(r"```$", "", stripped).strip()

    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        return stripped[start : end + 1]
    return stripped


def _extract_block(text: str, label: str) -> str:
    marker = f"{label}:"
    if marker not in text:
        return text
    after = text.split(marker, 1)[1]
    next_marker = re.search(r"\n[A-Z_]+:", after)
    return after[: next_marker.start()].strip() if next_marker else after.strip()


def _extract_json_payload(text: str, label: str) -> str:
    block = _extract_block(text, label)
    return block.split("\n\nReturn JSON", 1)[0].strip()


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。！？!?；;])\s*|\n+", text) if part.strip()]


def _looks_checkable(sentence: str) -> bool:
    if _contains_number_or_date(sentence):
        return True
    factual_markers = [
        "发生",
        "发布",
        "研究",
        "显示",
        "证明",
        "导致",
        "增加",
        "下降",
        "超过",
        "获得",
        "宣布",
        "according",
        "study",
        "caused",
        "increased",
        "decreased",
    ]
    return any(marker.lower() in sentence.lower() for marker in factual_markers)


def _contains_number_or_date(text: str) -> bool:
    return bool(re.search(r"\d|[一二三四五六七八九十百千万亿]+|去年|今年|明年|目前|近日", text))


def _guess_claim_type(text: str) -> str:
    lower = text.lower()
    if any(token in lower for token in ["%", "比例", "增长", "下降", "统计", "数据", "rate"]):
        return "statistic"
    if any(token in lower for token in ["导致", "因为", "造成", "cause", "lead to"]):
        return "causal"
    if any(token in lower for token in ["研究", "论文", "科学", "study", "research"]):
        return "scientific"
    if any(token in lower for token in ["疾病", "治疗", "疫苗", "药", "health", "disease"]):
        return "health"
    if any(token in lower for token in ["股价", "金融", "投资", "finance", "stock"]):
        return "finance"
    if any(token in lower for token in ["法律", "违法", "法院", "law", "court"]):
        return "legal"
    if any(token in lower for token in ["政策", "规定", "政府", "policy"]):
        return "policy"
    return "event"


def _extract_entities(text: str) -> list[str]:
    entities = re.findall(r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9·.\-]{1,20}", text)
    seen: set[str] = set()
    result: list[str] = []
    for entity in entities:
        if entity in seen or re.fullmatch(r"\d+(?:\.\d+)?%?", entity):
            continue
        seen.add(entity)
        result.append(entity)
        if len(result) >= 6:
            break
    return result


def _extract_number_strings(text: str) -> list[str]:
    pattern = r"\d+(?:\.\d+)?\s*(?:%|百分比|万人|亿元|亿美元|年|月|日|倍|例|个)?"
    return [match.strip() for match in re.findall(pattern, text)]


def _extract_time_scope(text: str) -> str | None:
    match = re.search(r"(20\d{2}年?|19\d{2}年?|今年|去年|近日|目前|过去\d+年|近\d+年)", text)
    return match.group(0) if match else None


def _json_field(text: str, field: str) -> str | None:
    match = re.search(rf'"{re.escape(field)}"\s*:\s*"([^"]*)"', text)
    return match.group(1) if match else None


def _keywords(text: str, limit: int = 5) -> list[str]:
    tokens = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z][A-Za-z\-]{2,}|\d+(?:\.\d+)?%?", text)
    result: list[str] = []
    for token in tokens:
        if token not in result:
            result.append(token)
        if len(result) >= limit:
            break
    return result


def _empty_numeric_check() -> dict[str, list[str]]:
    return {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []}

"""Rendering helpers for Streamlit, Markdown and JSON exports."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from factcheck.schemas import EvidenceDocument, EvidencePassage, PipelineResult


def export_json(result: PipelineResult) -> str:
    """Return the complete analysis result as pretty JSON."""

    return json.dumps(result.to_export_dict(), ensure_ascii=False, indent=2)


def render_markdown(result: PipelineResult) -> str:
    """Render a human-readable Chinese Markdown report."""

    report = result.article_report
    if report is None:
        return "# 事实核查报告\n\n任务尚未生成最终报告。"
    claims = {claim.claim_id: claim for claim in result.claims}
    passages = {passage.passage_id: passage for passage in result.evidence_passages}
    docs_by_url = {doc.url: doc for doc in result.evidence_documents}

    lines = [
        f"# {report.title}",
        "",
        "## 整体结论",
        "",
        f"- 风险等级：`{report.risk_level.value}`",
        f"- 风险分数：`{report.risk_score}`",
        f"- 核查声明数：`{report.claim_count}`",
        "",
        report.overall_verdict,
        "",
        "## 声明级核查",
        "",
    ]

    for index, verdict in enumerate(report.claim_reports, 1):
        claim = claims.get(verdict.claim_id)
        lines.extend(
            [
                f"### {index}. {claim.normalized_claim if claim else verdict.claim_id}",
                "",
                f"- 判定：`{verdict.stance_label.value}`",
                f"- 置信度：`{verdict.confidence:.2f}`",
                f"- 原文片段：{claim.original_text if claim else ''}",
                "",
                "**事实情况：**",
                "",
                verdict.fact_explanation,
                "",
                "**判定依据：**",
                "",
                verdict.reasoning_summary,
                "",
            ]
        )
        if verdict.supporting_points:
            lines.extend(["**支持要点：**", ""])
            lines.extend([f"- {point}" for point in verdict.supporting_points])
            lines.append("")
        if verdict.contradicting_points:
            lines.extend(["**冲突点：**", ""])
            lines.extend([f"- {point}" for point in verdict.contradicting_points])
            lines.append("")
        if verdict.uncertain_points:
            lines.extend(["**不确定点：**", ""])
            lines.extend([f"- {point}" for point in verdict.uncertain_points])
            lines.append("")
        lines.extend(["**使用证据：**", ""])
        if verdict.evidence_used:
            for passage_id in verdict.evidence_used:
                passage = passages.get(passage_id)
                if passage:
                    doc = docs_by_url.get(passage.url)
                    published = doc.published_at if doc and doc.published_at else (doc.fetched_at if doc else "未知")
                    lines.extend(
                        [
                            f"- `{passage_id}` [{passage.title}]({passage.url})",
                            f"  - 域名：{_domain_from_url(passage.url)}；时间：{published}",
                            f"  - 片段：{passage.text[:300]}",
                        ]
                    )
        else:
            lines.append("- 本条声明没有足够可用证据。")
        lines.extend(["", f"**建议操作：** {verdict.recommended_user_action}", ""])

    if report.limitations:
        lines.extend(["## 局限性", ""])
        lines.extend([f"- {item}" for item in report.limitations])
        lines.append("")

    lines.extend(["## 来源摘要", "", f"```json\n{json.dumps(report.source_summary, ensure_ascii=False, indent=2)}\n```", ""])
    return "\n".join(lines)


def evidence_lookup(result: PipelineResult) -> dict[str, list[dict[str, Any]]]:
    """Return evidence details grouped by claim_id for UI display."""

    passages_by_id = {p.passage_id: p for p in result.evidence_passages}
    docs_by_url = {doc.url: doc for doc in result.evidence_documents}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for verdict in result.verdicts:
        for passage_id in verdict.evidence_used:
            passage = passages_by_id.get(passage_id)
            if not passage:
                continue
            doc = docs_by_url.get(passage.url)
            grouped[verdict.claim_id].append(
                {
                    "passage_id": passage.passage_id,
                    "title": passage.title,
                    "url": passage.url,
                    "domain": _domain_from_url(passage.url),
                    "published_at": doc.published_at if doc else None,
                    "fetched_at": doc.fetched_at if doc else None,
                    "text": passage.text,
                    "rank": passage.rank,
                    "source_score": passage.source_score,
                    "final_rank_score": passage.final_rank_score,
                }
            )
    return dict(grouped)


def failed_fetch_messages(result: PipelineResult) -> dict[str, list[str]]:
    """Return failed fetch summaries grouped by claim_id."""

    grouped: dict[str, list[str]] = defaultdict(list)
    for doc in result.evidence_documents:
        if doc.error_message:
            grouped[doc.claim_id].append(f"{doc.title} ({doc.domain}): {doc.error_message}")
    return dict(grouped)


def _domain_from_url(url: str) -> str:
    for prefix in ("https://", "http://"):
        if url.startswith(prefix):
            rest = url[len(prefix) :]
            return rest.split("/", 1)[0].removeprefix("www.")
    return url.split("/", 1)[0].removeprefix("www.")

"""Streamlit web app for the fact-checking assistant."""

from __future__ import annotations

from html import escape
from pathlib import Path
import subprocess
import sys

import streamlit as st
import streamlit.components.v1 as components

from factcheck.config import get_settings
from factcheck.database import Repository
from factcheck.pipeline import FactCheckPipeline
from factcheck.report_renderer import evidence_lookup, export_json, failed_fetch_messages, render_markdown
from factcheck.schemas import AnalysisRequest, Language, PipelineResult, SearchDepth


def main() -> None:
    st.set_page_config(page_title="事实核查与谣言检测助手", layout="wide", initial_sidebar_state="expanded")
    _apply_styles()
    _inject_sidebar_drawer_controls()
    settings = get_settings()
    repository = Repository(settings.database_path)
    _init_ui_state()

    with st.sidebar:
        _render_settings_panel(settings)

    _render_workspace(settings, repository)


def _init_ui_state() -> None:
    defaults = {
        "ui_language": Language.AUTO.value,
        "ui_max_claims": 8,
        "ui_search_depth": SearchDepth.STANDARD.value,
        "ui_freshness_enabled": False,
        "ui_freshness_days": 365,
        "ui_excluded_domains": "",
        "ui_use_mock": False,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _render_settings_panel(settings) -> None:
    st.markdown('<div class="vl-settings-title">核查设置</div>', unsafe_allow_html=True)
    st.selectbox("输入语言", [Language.AUTO.value, Language.ZH.value, Language.EN.value], key="ui_language")
    st.slider("最多抽取声明数", min_value=1, max_value=15, key="ui_max_claims")
    st.selectbox("检索深度", [d.value for d in SearchDepth], key="ui_search_depth")
    st.checkbox("限制证据时效", key="ui_freshness_enabled")
    st.number_input(
        "时效天数",
        min_value=1,
        max_value=3650,
        key="ui_freshness_days",
        disabled=not st.session_state["ui_freshness_enabled"],
    )
    st.text_input("排除域名", placeholder="example.com, badsite.com", key="ui_excluded_domains")
    st.checkbox("离线 Mock 模式", help="用于无网络或无 API Key 的演示/测试。", key="ui_use_mock")
    if not settings.openai_api_key and not st.session_state["ui_use_mock"]:
        st.warning("未检测到 OPENAI_API_KEY 或 DEEPSEEK-V4-API。真实 LLM 调用需要配置密钥。")
    if not settings.openai_model and not st.session_state["ui_use_mock"]:
        st.warning("未检测到 OPENAI_MODEL。请设置为你要使用的模型名。")


def _render_workspace(settings, repository: Repository) -> None:
    st.markdown(
        """
        <div class="vl-hero">
          <div>
            <div class="vl-kicker">NLP VeriLens</div>
            <h1>事实核查与谣言检测助手</h1>
            <p>从声明抽取、公开证据检索到可解释报告，形成完整可追溯的核查流程。</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### 输入文本")
    article_text = st.text_area("正文", height=260, placeholder="粘贴需要核查的中文或英文文本，非空且少于 12000 个字符。", label_visibility="collapsed")
    col_title, col_url = st.columns(2)
    with col_title:
        title = st.text_input("报告标题", placeholder="可选")
    with col_url:
        source_url = st.text_input("原文 URL", placeholder="可选")

    if st.button("开始核查", type="primary", width="stretch"):
        if not article_text.strip() or len(article_text.strip()) >= 12000:
            st.error("请输入非空且少于 12000 字符的文本。")
        else:
            excluded = [part.strip() for part in st.session_state["ui_excluded_domains"].split(",") if part.strip()]
            try:
                request = AnalysisRequest(
                    article_text=article_text,
                    title=title or None,
                    source_url=source_url or None,
                    language=Language(st.session_state["ui_language"]),
                    max_claims=int(st.session_state["ui_max_claims"]),
                    search_depth=SearchDepth(st.session_state["ui_search_depth"]),
                    freshness_days=int(st.session_state["ui_freshness_days"]) if st.session_state["ui_freshness_enabled"] else None,
                    excluded_domains=excluded,
                )
                progress_bar = st.progress(0)
                status_box = st.empty()

                def on_progress(message: str, ratio: float) -> None:
                    progress_bar.progress(min(1.0, max(0.0, ratio)))
                    status_box.info(message)

                pipeline = FactCheckPipeline(settings=settings, repository=repository, use_mock=st.session_state["ui_use_mock"])
                result = pipeline.run(request, progress_callback=on_progress)
                st.session_state["last_result"] = result
                status_box.success("核查完成")
            except Exception as exc:
                st.error(f"任务失败：{_safe_error(str(exc))}")

    result = st.session_state.get("last_result")
    if isinstance(result, PipelineResult) and result.article_report:
        _render_result(result)

    with st.expander("最近 20 个历史任务", expanded=False):
        history = repository.list_recent_analyses()
        if history:
            st.dataframe(history, width="stretch", hide_index=True)
        else:
            st.caption("暂无历史任务。")


def _apply_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            --vl-ink: #17202a;
            --vl-muted: #5f6b7a;
            --vl-line: #d9e0e7;
            --vl-panel: #f7f9fb;
            --vl-accent: #0f766e;
            --vl-accent-2: #2563eb;
        }
        .block-container {
            max-width: 1180px;
            padding-top: 3.35rem;
            padding-bottom: 3rem;
        }
        .vl-hero {
            border: 1px solid var(--vl-line);
            background: linear-gradient(135deg, #f8fbfb 0%, #f6f8fc 62%, #eef7f5 100%);
            border-radius: 8px;
            padding: 26px 30px;
            margin-bottom: 24px;
        }
        .vl-kicker {
            color: var(--vl-accent);
            font-size: 0.82rem;
            font-weight: 700;
            letter-spacing: 0;
            margin-bottom: 8px;
        }
        .vl-hero h1 {
            color: var(--vl-ink);
            font-size: 2.05rem;
            line-height: 1.2;
            margin: 0 0 8px 0;
            letter-spacing: 0;
        }
        .vl-hero p {
            color: var(--vl-muted);
            font-size: 1rem;
            margin: 0;
        }
        div[data-testid="stMetric"] {
            border: 1px solid var(--vl-line);
            background: #ffffff;
            border-radius: 8px;
            padding: 12px 14px;
        }
        .vl-metrics {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 14px;
            margin: 8px 0 14px 0;
        }
        .vl-metric {
            border: 1px solid var(--vl-line);
            background: #ffffff;
            border-radius: 8px;
            padding: 14px 16px;
            min-height: 84px;
        }
        .vl-metric-label {
            color: var(--vl-muted);
            font-size: 0.86rem;
            margin-bottom: 8px;
        }
        .vl-metric-value {
            color: var(--vl-ink);
            font-size: 1.65rem;
            font-weight: 720;
            line-height: 1.15;
        }
        @media (max-width: 900px) {
            .vl-metrics {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }
        @media (max-width: 520px) {
            .vl-metrics {
                grid-template-columns: 1fr;
            }
        }
        div[data-testid="stDataFrame"] {
            border: 1px solid var(--vl-line);
            border-radius: 8px;
            overflow: hidden;
        }
        section[data-testid="stSidebar"] {
            background: #f7f9fb;
            border-right: 1px solid var(--vl-line);
            transition: transform 260ms ease, width 260ms ease, min-width 260ms ease, flex-basis 260ms ease;
            will-change: transform, width, min-width, flex-basis;
        }
        section[data-testid="stSidebar"] > div:first-child {
            padding-top: 2.35rem;
        }
        section[data-testid="stSidebar"] div[data-testid="stSidebarHeader"] {
            display: none !important;
            height: 0 !important;
            min-height: 0 !important;
            overflow: hidden !important;
            padding: 0 !important;
        }
        html.vl-sidebar-collapsed section[data-testid="stSidebar"] {
            flex: 0 0 0 !important;
            min-width: 0 !important;
            width: 0 !important;
            transform: translateX(-320px);
            overflow: hidden !important;
            border-right-color: transparent;
        }
        html.vl-sidebar-collapsed section[data-testid="stSidebar"] * {
            pointer-events: none;
        }
        #vl-close-sidebar,
        #vl-open-sidebar {
            align-items: center;
            background: #ffffff;
            border: 1px solid var(--vl-line);
            border-radius: 999px;
            box-shadow: 0 5px 18px rgba(15, 23, 42, 0.10);
            color: var(--vl-accent);
            cursor: pointer;
            display: flex;
            font-size: 1.25rem;
            font-weight: 800;
            height: 34px;
            justify-content: center;
            line-height: 1;
            position: fixed;
            transition: background 160ms ease, border-color 160ms ease, opacity 180ms ease, transform 180ms ease;
            width: 34px;
            z-index: 2147483647;
        }
        #vl-close-sidebar:hover,
        #vl-open-sidebar:hover {
            background: #ecfdf5;
            border-color: var(--vl-accent);
        }
        #vl-close-sidebar {
            left: 252px;
            top: 18px;
        }
        #vl-open-sidebar {
            display: none;
            left: 14px;
            top: 18px;
        }
        html.vl-sidebar-collapsed #vl-close-sidebar {
            opacity: 0;
            pointer-events: none;
            transform: translateX(-16px);
        }
        html.vl-sidebar-collapsed #vl-open-sidebar {
            display: flex;
        }
        @media (max-width: 900px) {
            #vl-close-sidebar {
                left: 238px;
            }
        }
        header[data-testid="stHeader"] {
            background: rgba(255, 255, 255, 0.86);
            backdrop-filter: blur(8px);
        }
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        #MainMenu,
        footer {
            visibility: hidden;
            height: 0;
        }
        .vl-settings-title {
            color: var(--vl-ink);
            font-size: 1.2rem;
            font-weight: 750;
            margin: 12px 0 14px 0;
        }
        .stButton > button {
            border-radius: 8px;
            min-height: 44px;
            font-weight: 650;
        }
        .stButton > button[kind="primary"] {
            background: var(--vl-accent) !important;
            border-color: var(--vl-accent) !important;
            color: #ffffff !important;
        }
        .stButton > button[kind="primary"]:hover {
            background: #115e59 !important;
            border-color: #115e59 !important;
        }
        .stDownloadButton > button {
            border-radius: 8px;
            min-height: 42px;
        }
        textarea, input {
            border-radius: 8px !important;
        }
        button[kind="header"],
        button[data-testid="stBaseButton-header"],
        button[data-testid="stBaseButton-headerNoPadding"] {
            display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _inject_sidebar_drawer_controls() -> None:
    components.html(
        """
        <script>
        (() => {
          const doc = window.parent.document;
          const root = doc.documentElement;
          const legacyKey = "vl-sidebar-collapsed";
          const key = "vl-sidebar-collapsed-session";

          const ensureButton = (id, text, label) => {
            let button = doc.getElementById(id);
            if (!button) {
              button = doc.createElement("button");
              button.id = id;
              button.type = "button";
              button.setAttribute("aria-label", label);
              button.title = label;
              doc.body.appendChild(button);
            }
            button.textContent = text;
            return button;
          };

          const closeButton = ensureButton("vl-close-sidebar", "‹", "收起左侧设置栏");
          const openButton = ensureButton("vl-open-sidebar", "›", "打开左侧设置栏");

          const sidebar = () => doc.querySelector('section[data-testid="stSidebar"]');
          const sidebarLooksOpen = () => {
            const item = sidebar();
            if (!item) return false;
            const rect = item.getBoundingClientRect();
            const style = window.parent.getComputedStyle(item);
            return rect.width > 40 && style.display !== "none" && style.visibility !== "hidden";
          };
          const nativeSidebarControls = () => {
            return Array.from(doc.querySelectorAll([
              'button[kind="header"]',
              'button[data-testid="stBaseButton-header"]',
              'button[data-testid="stBaseButton-headerNoPadding"]',
              '[data-testid="stSidebarCollapsedControl"] button',
              'button[aria-label*="sidebar" i]',
              'button[title*="sidebar" i]'
            ].join(","))).filter((button) => button.id !== "vl-close-sidebar" && button.id !== "vl-open-sidebar");
          };
          const ensureNativeSidebarExpanded = () => {
            if (sidebarLooksOpen()) return;
            const controls = nativeSidebarControls();
            const expandControl = controls.find((button) => {
              const text = (button.textContent || "").toLowerCase();
              const label = ((button.getAttribute("aria-label") || "") + " " + (button.title || "")).toLowerCase();
              return text.includes("right") || text.includes("open") || label.includes("open") || label.includes("show");
            }) || controls[0];
            if (expandControl) {
              expandControl.click();
            }
          };

          const setCollapsed = (collapsed) => {
            root.classList.toggle("vl-sidebar-collapsed", collapsed);
            try {
              window.parent.sessionStorage.setItem(key, collapsed ? "1" : "0");
            } catch (_) {}
            if (!collapsed) {
              ensureNativeSidebarExpanded();
              window.parent.setTimeout(ensureNativeSidebarExpanded, 80);
              window.parent.setTimeout(ensureNativeSidebarExpanded, 280);
            }
          };

          try {
            window.parent.localStorage.removeItem(legacyKey);
          } catch (_) {}

          try {
            setCollapsed(window.parent.sessionStorage.getItem(key) === "1");
          } catch (_) {
            setCollapsed(false);
          }

          closeButton.onclick = () => setCollapsed(true);
          openButton.onclick = () => setCollapsed(false);

          window.parent.setTimeout(() => {
            if (!root.classList.contains("vl-sidebar-collapsed")) {
              ensureNativeSidebarExpanded();
            }
          }, 120);
        })();
        </script>
        """,
        height=0,
        width=0,
    )


def _render_result(result: PipelineResult) -> None:
    report = result.article_report
    assert report is not None
    risk_label = _risk_label(report.risk_level.value)
    st.divider()
    st.subheader("整体结论")
    st.markdown(
        f"""
        <div class="vl-metrics">
          {_metric_card("风险等级", risk_label)}
          {_metric_card("风险分数", str(report.risk_score))}
          {_metric_card("声明数量", str(report.claim_count))}
          {_metric_card("耗时（秒）", str(report.runtime_seconds))}
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write(report.overall_verdict)
    st.caption(report.summary)
    if result.errors:
        with st.expander("检索与外部服务提示", expanded=False):
            for message in result.errors[:10]:
                st.warning(_safe_error(message))

    st.subheader("声明核查表")
    claims = {claim.claim_id: claim for claim in result.claims}
    table_rows = []
    for verdict in report.claim_reports:
        claim = claims.get(verdict.claim_id)
        table_rows.append(
            {
                "声明ID": verdict.claim_id,
                "声明": claim.normalized_claim if claim else verdict.claim_id,
                "类型": _claim_type_label(claim.claim_type.value) if claim else "",
                "判定": _stance_label(verdict.stance_label.value),
                "置信度": verdict.confidence,
                "证据数": len(verdict.evidence_used),
                "主要事实": verdict.fact_explanation[:80],
            }
        )
    st.dataframe(table_rows, width="stretch", hide_index=True)

    evidence_by_claim = evidence_lookup(result)
    failed_by_claim = failed_fetch_messages(result)
    st.subheader("声明详情")
    for index, verdict in enumerate(report.claim_reports, 1):
        claim = claims.get(verdict.claim_id)
        label = f"{index}. {claim.normalized_claim if claim else verdict.claim_id} [{_stance_label(verdict.stance_label.value)}]"
        with st.expander(label, expanded=index == 1):
            if claim:
                st.markdown(f"**原文片段：** {claim.original_text}")
                st.markdown(f"**声明类型：** {_claim_type_label(claim.claim_type.value)}")
                if claim.entities:
                    st.markdown(f"**实体：** {', '.join(claim.entities)}")
            st.markdown("**事实情况：**")
            st.write(verdict.fact_explanation)
            st.markdown("**判定依据：**")
            st.write(verdict.reasoning_summary)
            if verdict.supporting_points:
                st.markdown("**支持要点：**")
                for point in verdict.supporting_points:
                    st.markdown(f"- {point}")
            if verdict.contradicting_points:
                st.markdown("**冲突点：**")
                for point in verdict.contradicting_points:
                    st.markdown(f"- {point}")
            if verdict.uncertain_points:
                st.markdown("**不确定点：**")
                for point in verdict.uncertain_points:
                    st.markdown(f"- {point}")
            st.markdown("**证据来源：**")
            for evidence_index, evidence in enumerate(evidence_by_claim.get(verdict.claim_id, []), 1):
                with st.container(border=True):
                    st.markdown(f"**证据 {evidence_index}. [{evidence['title']}]({evidence['url']})**")
                    st.caption(
                        f"域名：{evidence['domain']} | 发布：{evidence.get('published_at') or '未知'} | "
                        f"抓取：{evidence.get('fetched_at') or '未知'} | 片段：{evidence['passage_id']}"
                    )
                    st.write(_clip_text(evidence["text"], 520))
            for message in failed_by_claim.get(verdict.claim_id, []):
                st.warning(message)
            st.markdown(f"**建议操作：** {verdict.recommended_user_action}")

    json_text = export_json(result)
    md_text = render_markdown(result)
    download_cols = st.columns(2)
    download_cols[0].download_button(
        "下载 JSON",
        data=json_text.encode("utf-8"),
        file_name=f"{result.analysis_id}.json",
        mime="application/json",
        width="stretch",
    )
    download_cols[1].download_button(
        "下载 Markdown",
        data=md_text.encode("utf-8"),
        file_name=f"{result.analysis_id}.md",
        mime="text/markdown",
        width="stretch",
    )


def _safe_error(message: str) -> str:
    for token in ("OPENAI_API_KEY", "TAVILY_API_KEY", "DEEPSEEK-V4-API"):
        message = message.replace(token, f"{token[:3]}***")
    return message[:500]


def _metric_card(label: str, value: str) -> str:
    return (
        '<div class="vl-metric">'
        f'<div class="vl-metric-label">{escape(label)}</div>'
        f'<div class="vl-metric-value">{escape(value)}</div>'
        "</div>"
    )


def _risk_label(value: str) -> str:
    labels = {
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
        "critical": "严重风险",
        "unknown": "未知",
    }
    return labels.get(value, value)


def _stance_label(value: str) -> str:
    labels = {
        "supported": "证据支持",
        "partially_supported": "部分支持",
        "contradicted": "证据反驳",
        "misleading": "误导/夸大",
        "outdated": "信息过期",
        "insufficient_evidence": "证据不足",
        "unverifiable": "暂不可核查",
    }
    return labels.get(value, value)


def _claim_type_label(value: str) -> str:
    labels = {
        "factual": "事实陈述",
        "statistic": "数字/统计",
        "causal": "因果关系",
        "quote": "引述",
        "prediction": "预测",
        "policy": "政策",
        "medical": "医疗健康",
        "financial": "财经",
        "other": "其他",
    }
    return labels.get(value, value)


def _clip_text(text: str, max_chars: int) -> str:
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars].rstrip()}..."


def _is_streamlit_runtime() -> bool:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        return get_script_run_ctx(suppress_warning=True) is not None
    except Exception:
        return False


def _streamlit_run_command(args: list[str] | None = None) -> list[str]:
    cli_args = list(sys.argv[1:] if args is None else args)
    return [sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve()), *cli_args]


def _run_via_streamlit(args: list[str] | None = None) -> int:
    command = _streamlit_run_command(args)
    print("Starting Streamlit app:")
    print(" ".join(command))
    return subprocess.call(command)


if __name__ == "__main__":
    if _is_streamlit_runtime():
        main()
    else:
        raise SystemExit(_run_via_streamlit())

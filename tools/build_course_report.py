from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


REPORT_DIR = Path(r"F:\课程学习\大三下\NLP\课程设计")
ASSET_DIR = REPORT_DIR / "report_assets"
DIAGRAM_DIR = ASSET_DIR / "diagrams"
SHOT_DIR = ASSET_DIR / "screenshots"
DOCX_PATH = REPORT_DIR / "事实核查与谣言检测助手_课程报告.docx"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(text)
    run.bold = bold
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(9.5)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_table(doc: Document, rows: list[list[str]], widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=1, cols=len(rows[0]))
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, text in enumerate(rows[0]):
        set_cell_text(hdr[i], text, bold=True)
        set_cell_shading(hdr[i], "E8EEF5")
    for row in rows[1:]:
        cells = table.add_row().cells
        for i, text in enumerate(row):
            set_cell_text(cells[i], text)
    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Cm(width)
    doc.add_paragraph()


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(95, 107, 122)


def add_image(doc: Document, filename: str, caption: str, width: float = 6.25) -> None:
    path = DIAGRAM_DIR / filename
    if not path.exists():
        path = SHOT_DIR / filename
    if path.exists():
        doc.add_picture(str(path), width=Inches(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_caption(doc, caption)


def paragraph(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(22)
    p.paragraph_format.line_spacing = 1.18
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(10.5)


def bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(10.5)


def heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Microsoft YaHei"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.font.color.rgb = RGBColor(46, 116, 181 if level <= 2 else 120)


def configure(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.54)
    section.right_margin = Cm(2.54)
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    for name, size, color in [
        ("Heading 1", 16, RGBColor(46, 116, 181)),
        ("Heading 2", 13, RGBColor(46, 116, 181)),
        ("Heading 3", 12, RGBColor(31, 77, 120)),
    ]:
        style = styles[name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = color


def add_cover(doc: Document) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(60)
    run = p.add_run("NLP 课程设计报告")
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.color.rgb = RGBColor(23, 32, 42)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("事实核查与谣言检测助手")
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(22)
    run.font.bold = True
    run.font.color.rgb = RGBColor(15, 118, 110)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("选题 2：系统名称")
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(14)

    doc.add_paragraph()
    add_table(
        doc,
        [
            ["项目", "内容"],
            ["系统名称", "NLP VeriLens：事实核查与谣言检测助手"],
            ["技术路线", "Streamlit Web + Pydantic 数据契约 + LLM JSON 调用 + 搜索抓取 + BM25 证据排序 + SQLite 持久化"],
            ["运行方式", "D:\\anaconda3\\python.exe -m streamlit run app.py"],
            ["验证结果", "123 个 pytest 用例通过，compileall 通过，Chrome 浏览器完成 UI 交互验证"],
        ],
        widths=[3.2, 12.5],
    )
    doc.add_page_break()


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()
    configure(doc)
    add_cover(doc)

    heading(doc, "摘要", 1)
    paragraph(doc, "本课程设计完成了一个面向中文与英文混合文本的事实核查与谣言检测助手，系统名称为 NLP VeriLens。系统的核心目标不是简单输出“真”或“假”，而是把一段文章拆解为可核查声明，围绕每条声明生成公开检索查询，抓取或提取公开网页正文与搜索摘要，排序出可追溯证据片段，并在声明级别给出支持、反驳、部分支持、误导、过时、证据不足等判定。最后系统会综合所有声明的判定生成文章级风险分数、风险等级、整体解释、证据列表和可下载报告。该设计符合事实核查任务的基本原则：结论必须依赖证据，证据不足时不能强行判定，外部服务失败时要可降级、可记录、可继续。")
    paragraph(doc, "系统采用 Streamlit 构建可在浏览器访问的 Web 界面，采用 Pydantic v2 定义统一数据模型，采用 SQLite 保存完整分析历史，采用 OpenAI-compatible LLM 客户端对接 SiliconFlow 上的 DeepSeek 模型，同时保留 MockLLMClient 与 MockSearchProvider，保证测试在无 API Key、无真实互联网的环境下也能稳定通过。开发过程中重点解决了 LLM JSON 不稳定、搜索服务不可用、网页抓取失败、短中文摘要被误丢弃、证据排序偏离关键事实、侧边栏交互状态丢失等问题。最终项目不是静态界面壳，而是包含预处理、声明抽取、查询生成、搜索、抓取、证据排序、数字检查、立场判定、风险评分、报告展示、历史保存和导出功能的完整 NLP 系统。")

    heading(doc, "目录", 1)
    for item in [
        "1 背景与意义", "2 需求分析", "3 可行性分析", "4 概要设计与总体架构", "5 详细设计",
        "6 数据库设计", "7 系统实现", "8 测试设计与结果", "9 系统演示", "10 部署与上线",
        "11 运行维护", "12 不足与展望", "13 总结",
    ]:
        bullet(doc, item)
    doc.add_page_break()

    heading(doc, "1 背景与意义", 1)
    paragraph(doc, "在社交媒体、短视频平台和新闻聚合平台中，信息传播速度远快于人工核查速度。用户经常面对带有数字、时间、地点、机构名称或专业术语的文章，这些文章可能并非完全虚假，而是存在断章取义、数字过期、因果夸大、来源缺失或只引用单一来源等问题。传统的关键词搜索能够帮助用户寻找资料，但不能自动把文章中的主张拆解出来，也不能把多个证据片段与具体声明对应起来。因此，一个面向课程展示的事实核查助手，应当强调“声明-证据-判定”的可追溯链路，而不是只给一个最终标签。")
    paragraph(doc, "NLP VeriLens 的意义在于把自然语言处理技术与软件工程流程结合起来：首先通过文本预处理和声明抽取降低长文本复杂度，然后通过查询生成与搜索抓取扩大公开证据来源，再通过证据排序和立场分类把证据与声明建立关联，最后通过风险评分和报告展示把机器处理结果转换为用户能理解的核查结论。该系统既能展示 NLP 中的信息抽取、文本匹配、数值一致性检查和证据推理，也能展示工程中的配置管理、依赖注入、模块化、数据持久化、离线测试和 Web 交互。")
    add_image(doc, "01_system_context.png", "图 1 系统上下文图：系统边界与外部依赖")

    heading(doc, "2 需求分析", 1)
    heading(doc, "2.1 用户需求", 2)
    paragraph(doc, "系统面向需要快速判断文章可信度的普通用户和课程展示场景。用户希望在浏览器中输入待核查文章，可选填写报告标题和原文 URL，设置语言、最多抽取声明数、检索深度、证据时效和排除域名，然后点击按钮获得完整核查结果。输出不能只有一句真假判断，而应包含整体风险等级、风险分数、声明数量、耗时、每条声明的事实解释、判定依据、支持点、冲突点、不确定点、证据来源、证据标题、URL、域名、抓取时间和可下载 JSON/Markdown 报告。用户还需要最近任务历史，便于课程演示时展示多次分析结果。")
    paragraph(doc, "在交互体验上，系统必须是可以用浏览器访问的 Web，而不是命令行脚本。左侧设置栏需要具备抽屉式收起与展开效果：展开时右上角显示向左箭头，点击后侧边栏向左滑动隐藏；隐藏后页面左上角显示向右箭头，点击后侧边栏从左侧滑动打开，并且打开后按钮隐藏。顶部标题卡片不能被 Streamlit 默认头部遮挡，输入区、按钮和结果区要保持清晰的视觉层级。")
    heading(doc, "2.2 功能性需求", 2)
    for item in [
        "文本预处理：清洗空白字符，识别中文、英文或混合语言，切分句子并限制最大输入长度。",
        "声明抽取：从文章中抽取原子化、可公开核查的事实声明，过滤主观评价、广告语和无法核查的句子。",
        "查询生成：针对每条声明生成 precise、neutral、counter 等类型的检索查询，支持标题、原文 URL、时效和排除域名。",
        "搜索与抓取：支持 Tavily、DuckDuckGo、HTML/Bing、Wikipedia API 与 Mock provider，搜索失败不能终止整个任务。",
        "证据排序：对抓取正文和搜索摘要切分 passage，结合 BM25、来源分、时效分、查询匹配分和多样性进行排序。",
        "事实判定：立场分类只能基于 evidence passages，不能使用 LLM 自身知识；证据不足时置信度不得超过 0.55。",
        "风险评分：综合声明判定生成文章级 risk_score、risk_level、overall_verdict、stance_counts 和限制说明。",
        "展示与导出：在 Streamlit 中展示整体结论、声明表、详情、证据、历史记录，并支持 JSON 与 Markdown 下载。",
    ]:
        bullet(doc, item)
    heading(doc, "2.3 非功能性需求", 2)
    paragraph(doc, "系统必须避免硬编码密钥，所有 API Key、模型名、数据库路径和搜索服务配置都从 config.py 管理并读取环境变量。测试必须默认使用 Mock，不依赖真实 LLM 和真实互联网。网页抓取必须做 SSRF 防护，禁止 localhost、私有 IP、file://、ftp:// 等危险地址。LLM 输出必须采用 JSON 解析与重试机制，解析失败时走规则兜底。数据库错误、搜索错误和抓取错误需要转化为可理解的状态或提示，不能把 API Key、完整堆栈或敏感环境变量暴露给用户。")

    heading(doc, "3 可行性分析", 1)
    paragraph(doc, "技术可行性方面，Python 生态已经具备实现该系统的主要组件。Streamlit 可以快速构建 Web UI，Pydantic v2 可以为数据模型提供严格校验和 JSON 序列化，httpx、trafilatura、BeautifulSoup 可以完成网页下载与正文抽取，rank_bm25 或本地简化算法可以实现证据排序，SQLite 可以保存中间产物和最终报告，OpenAI-compatible SDK 可以对接 SiliconFlow 的 DeepSeek 模型。即使真实搜索或 LLM 暂时不可用，MockLLMClient 和 MockSearchProvider 仍能覆盖完整 pipeline，保证课程演示与自动化测试可复现。")
    paragraph(doc, "工程可行性方面，项目被拆分为清晰模块，每个模块只承担一个主要职责，并通过 schemas.py 中的 Pydantic 模型进行通信。主控入口 FactCheckPipeline 负责组合依赖，UI 不直接绕过 pipeline 调用搜索或 LLM，测试可以注入 Mock 依赖，数据库只持久化模型字段和 JSON 结构。这样的设计能降低循环导入、字段冲突和局部实现破坏整体契约的风险。")
    paragraph(doc, "运行可行性方面，本项目在 Windows 本地环境中运行，主命令为 D:\\anaconda3\\python.exe -m streamlit run app.py。为了改善用户双击或 IDE 直接运行 app.py 时出现 Streamlit bare mode 警告的问题，app.py 中保留了直接运行重写到 streamlit run 的启动逻辑，使用户点击运行按钮也能进入浏览器页面，而不需要每次手动输入完整命令。")

    heading(doc, "4 概要设计与总体架构", 1)
    paragraph(doc, "总体架构采用“单一主控 pipeline + 多个功能模块”的方式。app.py 只负责页面展示、参数收集、进度反馈和结果渲染；FactCheckPipeline 是唯一全流程编排入口；schemas.py 是所有模块的公共语言；config.py 是统一配置入口；database.py 负责 SQLite 持久化。NLP 与 LLM 模块包括 preprocessor、llm_client、claim_extractor、query_generator、numeric_checker、stance_classifier 和 risk_scorer；搜索证据模块包括 search_providers、search_manager、page_fetcher 和 passage_ranker；report_renderer 负责 JSON 与 Markdown 报告生成。")
    add_image(doc, "02_architecture_components.png", "图 2 总体架构图：模块职责与统一编排")
    paragraph(doc, "数据流从 AnalysisRequest 开始，经过 CleanedInput、Claim、SearchQuery、SearchResult、EvidenceDocument、EvidencePassage、ClaimVerdict，最终形成 ArticleReport 和 PipelineResult。PipelineResult 中保留所有中间结果，因此用户导出的 JSON 不仅包含最终结论，也包含声明、查询、搜索结果、证据文档、证据片段和判定链路。该设计保证了课程报告中可以追溯每个结论的来源，也方便后续调试和扩展。")
    add_image(doc, "03_data_flow.png", "图 3 事实核查数据流图：从请求到报告的对象转换")
    add_image(doc, "04_pipeline_sequence.png", "图 4 Pipeline 调用时序图：一次 run 调用的模块协作")

    heading(doc, "5 详细设计", 1)
    heading(doc, "5.1 公共数据模型", 2)
    paragraph(doc, "schemas.py 定义了系统的核心枚举和 Pydantic 模型。枚举包括 Language、ClaimType、SearchDepth、SearchProviderName、SearchQueryType、FetchStatus、SourceType、StanceLabel、RiskLevel 和 JobStatus。核心模型包括 AnalysisRequest、Claim、SearchQuery、SearchResult、EvidenceDocument、EvidencePassage、ClaimVerdict、ArticleReport 和 PipelineResult。模型使用 extra='forbid' 防止模块之间悄悄传递未定义字段，使用校验器修正空字符串、优先级分数、证据置信度上限和证据引用关系。")
    add_image(doc, "07_model_relationship.png", "图 5 Pydantic 数据模型关系图")
    add_table(doc, [
        ["模型", "关键字段", "作用"],
        ["AnalysisRequest", "article_text、title、source_url、language、max_claims、search_depth、freshness_days、excluded_domains", "承载用户输入和核查参数"],
        ["Claim", "claim_id、original_text、normalized_claim、claim_type、entities、numbers、scores", "保存可核查声明"],
        ["SearchQuery", "query_id、claim_id、query、query_type、language、must_include_terms", "保存结构化检索查询"],
        ["EvidencePassage", "passage_id、doc_id、claim_id、text、bm25_score、final_rank_score、url", "保存可引用证据片段"],
        ["ClaimVerdict", "stance_label、confidence、fact_explanation、reasoning_summary、evidence_used", "保存声明级判定和解释"],
        ["ArticleReport", "risk_level、risk_score、overall_verdict、stance_counts、claim_reports", "保存文章级总体结论"],
    ], widths=[3.0, 7.0, 5.5])

    heading(doc, "5.2 预处理与声明抽取", 2)
    paragraph(doc, "preprocessor.py 负责清理不可见字符、多余空白和异常换行，并根据中文字符与英文字母比例判断语言。句子切分同时兼容中文句号、问号、叹号和英文标点，避免把整篇文章直接送入后续检索。claim_extractor.py 优先调用 LLM 生成 JSON 声明列表，如果 LLM 返回空、格式不稳定或字段不合法，则启用启发式抽取。启发式规则会根据数字、年份、实体和事实谓词评估 checkability_score，过滤缺少可核查实体或事实谓词的句子。")
    paragraph(doc, "声明抽取的目标是原子化。比如一段文章同时声称“某模型是最新模型”和“所有产品只能处理文本”，系统会尽量拆成可以分别检索的声明。每条声明记录原文片段、规范化文本、实体、数字、时间范围、可核查性分数、重要性分数和优先级分数。健康、金融、法律等敏感领域会被自动标记为敏感，以便风险评分时提高权重。")

    heading(doc, "5.3 查询生成与搜索兜底", 2)
    paragraph(doc, "query_generator.py 为每条声明生成三类核心查询：precise 查询保留关键实体、数字和结论；neutral 查询倾向寻找官方数据和背景信息；counter 查询倾向寻找反证、辟谣或纠错信息。开发后期发现英文输入在 language=auto 时被默认成中文，导致 Wikipedia fallback 优先查询中文维基并返回偏离主题的页面。修复后，系统会根据声明文本自动推断查询语言，英文声明走英文检索，中文声明走中文检索，混合声明标记为 mixed。")
    paragraph(doc, "search_providers.py 支持 Tavily、DuckDuckGo、DuckDuckGo HTML、Bing HTML、Wikipedia API 与 MockSearchProvider。真实运行时，如果配置了 Tavily key 则优先 Tavily；如果 DuckDuckGo 包不可用、返回空列表或被挑战，则继续 HTML/Bing/Wikipedia 兜底。搜索错误会记录到 SearchManager.errors，不会让整个任务崩溃。用户提供的原文 URL 会作为低权重 source_context 进入搜索结果，以便系统保留上下文，但它不会被当成独立证据直接证明原文正确。")
    add_image(doc, "05_search_fetch_fallback.png", "图 6 搜索与抓取兜底流程")

    heading(doc, "5.4 网页抓取与证据排序", 2)
    paragraph(doc, "page_fetcher.py 首先执行 URL 安全检查，禁止非 http/https、localhost、私有 IP、内网地址和危险协议。抓取成功后使用 trafilatura 提取正文，如果失败则用 BeautifulSoup 兜底；如果正文仍为空或下载失败，则在搜索摘要有证据价值时生成低权重摘要证据文档。修复过程中发现长度阈值会误丢弃短中文事实句，例如“东京是日本首都。”，因此改为按事实模式、实体和数字判断摘要价值。对于抓取成功的页面，系统也会把搜索摘要作为“搜索结果摘要”附在正文前部，避免正文抽取漏掉搜索结果中的关键事实。")
    paragraph(doc, "passage_ranker.py 将证据文档切分为候选片段，并计算 BM25 分、来源分、时效分、查询匹配分和最终排序分。开发后期发现 BM25 容易被高频词带偏，例如“capital punishment in Japan”中频繁出现 capital 和 Japan，可能压过真正包含“capital of Japan is Tokyo”的短摘要。因此排序器加入了关系型事实加权：当声明和证据都包含同一主体的 capital/首都关系时，提高该片段的 bm25_score 和 query_match_score。该策略只比较文本中的关系结构，不写死任何具体事实。")

    heading(doc, "5.5 数字检查、立场判定与风险评分", 2)
    paragraph(doc, "numeric_checker.py 抽取数字、百分比、年份、金额、单位和上下文窗口，比较声明与证据中的数值是否匹配。如果声明包含数字但证据片段缺少可比较数字，系统会记录 unit_issues 或 mismatched_numbers，而不是直接忽略。stance_classifier.py 优先调用 LLM 严格基于 evidence passages 输出 JSON 判定，随后进行结构化校验：证据 ID 必须来自输入片段，证据不足或无法核查时置信度不得超过 0.55，supported 等证据型标签必须包含 evidence_used。")
    paragraph(doc, "为防止 LLM 因格式或语义错误造成错误结论，系统实现了规则复核。若 LLM 返回 insufficient_evidence，但证据片段存在数字冲突、显式反证或高匹配关系，系统会进入规则判定；若 LLM 返回 supported 或 partially_supported，但证据中存在显式事实冲突或数字不一致，也会强制复核。这一设计修复了“有证据但仍全部证据不足”和“明显反例却被支持”的问题。risk_scorer.py 根据声明级标签、敏感领域、置信度和证据情况计算文章级风险，高风险、误导或反驳声明会提高风险分，证据不足比例较高时会给出 unknown 或谨慎提示。")
    add_image(doc, "08_decision_risk_flow.png", "图 7 立场判定与风险评分流程")

    heading(doc, "6 数据库设计", 1)
    paragraph(doc, "database.py 使用 SQLite 保存完整分析生命周期。analyses 表保存任务主记录、标题、原文、状态、风险等级、风险分、整体结论和 report_json；claims 表保存每条声明；search_queries 表保存查询；search_results 表保存搜索结果；evidence_documents 表保存抓取文档和摘要兜底状态；evidence_passages 表保存排序后的证据片段；verdicts 表保存声明级判定；logs 表保存状态与错误信息。Repository 提供 create_analysis、update_status、save_claims、save_queries、save_search_results、save_documents、save_passages、save_verdicts、finalize_analysis、fail_analysis、list_recent 和 load_result 等方法。")
    paragraph(doc, "数据库设计的重点不是只保存最终报告，而是保存中间过程。这样用户在查看历史任务时可以恢复完整 PipelineResult，报告导出的 JSON 也能包含 claims、queries、search_results、evidence_documents、evidence_passages、verdicts 和 article_report。若某个网页抓取失败，evidence_documents 中会记录 fetch_status 和 error_message；若搜索 provider 部分失败，PipelineResult.errors 会保存提示；若最终失败，analyses 表会标记 failed 并写入日志。")
    add_image(doc, "06_er_diagram.png", "图 8 SQLite 数据库 ER 图")

    heading(doc, "7 系统实现", 1)
    heading(doc, "7.1 Web 界面实现", 2)
    paragraph(doc, "app.py 使用 Streamlit 构建页面，第一屏直接呈现事实核查工具，而不是营销式首页。页面分为左侧设置栏和右侧主工作区，设置栏包含语言、最大声明数、检索深度、时效限制、排除域名和离线 Mock 模式。右侧包含标题卡片、输入文本、报告标题、原文 URL、开始按钮、进度条、整体结论、声明表、声明详情、证据列表、历史任务和下载按钮。为了避免 Streamlit 顶部 header 遮挡 hero 卡片，样式中增加了 block-container 顶部间距。")
    paragraph(doc, "左侧抽屉交互是本次 UI 修复的重点。初版侧边栏可以收起，但收起后缺少可点击的向右箭头；后续版本曾加入普通按钮，但缺少滑动动画，不符合预期。最终实现为自定义 JS 与 CSS 控件：展开状态下侧边栏右上角显示“‹”，点击后页面根节点添加 vl-sidebar-collapsed 类，侧边栏 transform 到屏幕左侧；隐藏状态下左上角显示“›”，点击后移除该类并确保原生 Streamlit 侧栏展开。旧版本曾把折叠状态写入 localStorage，导致重新运行后继承隐藏状态，现已清理旧持久状态并改为标签页临时状态，刷新后默认展开。")
    add_image(doc, "01_home_open.png", "图 9 Chrome 验证：主页与展开侧边栏")
    add_image(doc, "02_sidebar_collapsed.png", "图 10 Chrome 验证：侧边栏收起后显示向右箭头")
    add_image(doc, "03_sidebar_reopened.png", "图 11 Chrome 验证：侧边栏重新展开")

    heading(doc, "7.2 配置与真实服务接入", 2)
    paragraph(doc, "config.py 使用 pydantic-settings 读取 .env 和系统环境变量。LLM base_url 默认为 https://api.siliconflow.cn/v1，模型名可通过 OPENAI_MODEL 配置，真实 API Key 支持 OPENAI_API_KEY，同时兼容用户提供的 DEEPSEEK-V4-API 环境变量。代码中没有硬编码密钥，README 和 UI 也不会输出密钥值。真实运行时如果缺少 LLM key 或模型名，UI 会给出友好提示；测试和演示可勾选离线 Mock 模式。")
    paragraph(doc, "llm_client.py 封装 OpenAICompatibleLLMClient 和 MockLLMClient。真实客户端要求返回 JSON object，并在 JSON 解析失败时追加修复提示最多重试三次；Mock 客户端返回确定性声明、查询、立场和文章报告，用于离线测试。依赖注入由 pipeline.py 统一完成，业务模块不会各自读取密钥或私自初始化外部服务，这保证了测试可控性和运行配置一致性。")

    heading(doc, "8 测试设计与结果", 1)
    paragraph(doc, "测试策略遵循“每个阶段都可验证”的原则。数据模型测试检查枚举值、字段校验、JSON 序列化和证据置信度约束；预处理测试检查中文、英文、混合文本和显式语言设置；数字检查测试覆盖年份、百分比、单位和数值差异；风险评分测试覆盖 supported、misleading、insufficient 等组合；搜索鲁棒测试覆盖 DuckDuckGo HTML 解析、DDG 空结果继续兜底、短中文摘要兜底、抓取成功时保留搜索摘要、用户原文 URL 低权重上下文；立场判定测试覆盖 LLM 返回证据不足或错误支持时的规则复核；pipeline 集成测试使用 MockLLMClient 和 MockSearchProvider 跑完整流程。")
    paragraph(doc, "本项目新增 80 个以上测试用例库，实际为 84 个 case，覆盖 supported、refuted、misleading、outdated、numeric、insufficient、mixed 七大类型，每类 12 个。用例组合中既有只有文本的样例，也有带报告标题、带原文 URL、标题和 URL 都存在的样例。测试不依赖真实 LLM 和真实互联网，因此可以在无密钥、无网络环境中稳定通过。最终执行 D:\\anaconda3\\python.exe -m pytest -q，结果为 123 passed, 1 warning；执行 D:\\anaconda3\\python.exe -m compileall factcheck app.py tests，结果通过。")
    add_image(doc, "09_test_strategy.png", "图 12 测试策略图")
    add_table(doc, [
        ["测试类别", "覆盖内容", "通过标准"],
        ["单元测试", "schemas、preprocessor、numeric_checker、risk_scorer、query_generator、stance_classifier、passage_ranker", "字段校验正确，边界条件不崩溃"],
        ["搜索鲁棒测试", "DDG HTML、空结果继续 fallback、短中文 snippet、原文 URL 上下文", "外部失败不终止 pipeline"],
        ["Mock 集成测试", "完整 pipeline、数据库保存、导出字段", "claims/queries/evidence/verdict/report 均存在"],
        ["UI 入口测试", "直接 python app.py 自动重写为 streamlit run，侧边栏箭头控件存在", "import 与静态检查通过"],
        ["Chrome 验证", "展开/收起/再展开、输入、Mock 分析、结果展示", "无顶部遮挡，侧栏可恢复，结果页出现整体结论"],
    ], widths=[3.0, 7.0, 5.5])

    heading(doc, "9 系统演示", 1)
    paragraph(doc, "系统演示在 Chrome 浏览器中完成。首先运行 D:\\anaconda3\\python.exe -m streamlit run app.py，页面自动打开 http://localhost:8502/。初始状态左侧设置栏展开，hero 卡片完整显示，没有被顶部模糊栏遮挡。点击左侧栏右上角“‹”后，侧栏向左滑动隐藏，页面左上角出现“›”；点击“›”后侧栏向右滑动恢复，且打开按钮隐藏，满足抽屉式交互要求。")
    paragraph(doc, "随后勾选离线 Mock 模式，输入测试文本“某科技文章称，2026年 GPT-4 仍然是 OpenAI 发布的最新模型，并且目前所有主流 AI 产品都只能处理文本，不能处理图片、音频或视频”，填写标题和 URL 后点击开始核查。系统完成声明抽取、搜索查询生成、Mock 证据检索、证据排序、数字检查、立场判定、风险评分和报告展示。结果显示风险等级为高风险、风险分为 65.0、声明数量为 1，并将该声明判定为误导/夸大，展示事实情况、判定依据、冲突点和证据来源。")
    add_image(doc, "04_input_filled.png", "图 13 Chrome 验证：输入测试文本和参数")
    add_image(doc, "05_result_summary.png", "图 14 Chrome 验证：整体结论与声明核查表")
    add_image(doc, "06_result_details.png", "图 15 Chrome 验证：声明详情与证据解释")

    heading(doc, "10 部署与上线", 1)
    paragraph(doc, "本项目采用本地部署方式，适合课程设计展示。安装依赖后，在项目目录 F:\\Programming\\python\\NLP_VeriLens 执行 D:\\anaconda3\\python.exe -m streamlit run app.py 即可启动 Web 服务。默认端口为 8501；如果端口被占用，可使用 --server.port 8502 指定端口。真实 LLM 调用需要设置 OPENAI_BASE_URL、OPENAI_MODEL 和 DEEPSEEK-V4-API 或 OPENAI_API_KEY；搜索服务可配置 Tavily API Key，也可使用 DuckDuckGo 与 Wikipedia fallback。SQLite 数据库默认位于 data/factcheck.sqlite3，测试数据库位于 data/test_runs。")
    paragraph(doc, "部署时应把 .env.example 作为配置模板，而不是提交真实 .env。生产或展示环境中应确认网络访问策略、API 调用额度、搜索 provider 可用性和数据库写入权限。若需要在校园内网或无外网环境展示，可以勾选离线 Mock 模式，系统仍会跑完整 pipeline，只是 LLM 与搜索结果来自确定性 Mock。README 中应明确真实运行和 Mock 测试的区别，避免把 Mock 结果误当成真实事实核查结论。")
    add_image(doc, "10_deployment.png", "图 16 部署与运行拓扑图")

    heading(doc, "11 运行维护", 1)
    paragraph(doc, "运行维护主要包括配置维护、依赖维护、数据维护和质量维护。配置维护要求定期检查 base_url、模型名、API Key 环境变量和搜索服务 key 是否有效，任何密钥都不能写进代码或报告截图。依赖维护要求关注 Streamlit、Pydantic、OpenAI SDK、trafilatura、httpx 等库的兼容性，尤其是 Streamlit 已提示 use_container_width 将被 width 参数替代，项目已避免继续使用旧参数。数据维护要求定期清理 data/test_runs 中的临时测试库，正式历史库可根据课程展示需要保留或备份。")
    paragraph(doc, "质量维护要求每次修改后运行 pytest 和 compileall，涉及 UI 的修改必须打开浏览器验证。事实核查系统的维护重点不是让所有声明都有高置信结论，而是保持“有证据才判定、证据不足就说明不足、外部失败可记录”的原则。对于新出现的搜索服务限制、网页结构变化或 LLM 输出漂移，应优先通过 provider fallback、摘要兜底、JSON 修复和规则复核增强鲁棒性，而不是降低数据模型约束或跳过测试。")

    heading(doc, "12 不足与展望", 1)
    paragraph(doc, "当前系统已经具备完整可运行链路，但仍存在改进空间。第一，真实事实核查质量受搜索结果影响较大，如果搜索 provider 返回偏题页面，后续排序和立场判定会受到影响。项目已通过查询语言推断、关系型事实加权和搜索摘要保留缓解该问题，但未来可以接入更多权威数据源、新闻 API 或领域数据库。第二，中文同义词、简称、机构别名和跨语言实体对齐仍较弱，例如“高铁”和“高速铁路”、“世卫组织”和“WHO”需要更好的同义归一化。第三，当前风险评分是可解释规则，适合课程展示，但未来可以基于更多标注样本学习权重。")
    paragraph(doc, "第四，LLM JSON 输出虽然有重试和校验，但复杂声明仍可能出现解释不充分或证据引用不精确的问题。后续可以引入更严格的 JSON schema 校验、函数调用接口、证据引用打分和人工复核标记。第五，Streamlit 适合快速构建课程展示 Web，但如果要长期上线，可考虑拆分 FastAPI 后端和 Vue/React 前端，加入用户账号、任务队列、异步抓取、缓存和权限控制。第六，当前报告导出支持 JSON 和 Markdown，未来可以增加自动 DOCX/PDF 报告导出和图表化风险摘要。")

    heading(doc, "13 总结", 1)
    paragraph(doc, "NLP VeriLens 将开发文档中的事实核查需求转化为一个完整系统：它有统一数据模型、统一 pipeline、真实与 Mock 双路径、搜索抓取和证据排序、LLM 与规则结合的立场判定、风险评分、SQLite 历史保存、Streamlit Web 界面和可下载报告。开发过程中没有把系统做成静态界面，也没有为了测试通过而删除核心功能；相反，通过阶段性测试和浏览器验证不断修复了侧边栏交互、顶部遮挡、搜索 fallback、短摘要兜底、查询语言推断、证据排序偏差和 LLM 判定复核等问题。")
    paragraph(doc, "最终系统可以在本地浏览器中运行，可离线测试，可接入真实 DeepSeek/SiliconFlow LLM，可在配置搜索服务后进行真实检索，也能在无网络环境中通过 Mock 流程完成课程展示。对于事实核查任务本身，系统始终保留证据来源和解释链路，避免无证据强行判断真假。对于软件工程实践，系统体现了需求分析、总体设计、详细设计、数据库设计、测试验证、部署运行和维护展望的完整流程，适合作为 NLP 课程设计项目提交。")

    char_count = sum(len(p.text) for p in doc.paragraphs)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(f"正文统计：约 {char_count} 个字符（含标题与说明）。")
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(95, 107, 122)

    doc.save(DOCX_PATH)
    print(f"saved={DOCX_PATH}")
    print(f"char_count={char_count}")


if __name__ == "__main__":
    main()

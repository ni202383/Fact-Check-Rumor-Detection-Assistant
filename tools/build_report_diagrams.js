const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const OUT_DIR = "F:/课程学习/大三下/NLP/课程设计/report_assets/diagrams";
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";

fs.mkdirSync(OUT_DIR, { recursive: true });

const palette = {
  ink: "#17202a",
  muted: "#5f6b7a",
  line: "#cbd5e1",
  bg: "#f8fafc",
  blue: "#2563eb",
  teal: "#0f766e",
  amber: "#b45309",
  red: "#b91c1c",
  violet: "#6d28d9",
  green: "#15803d",
  slate: "#334155",
};

function esc(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function wrapText(text, maxChars = 14) {
  const raw = String(text).split("\n");
  const lines = [];
  for (const part of raw) {
    if (/^[\x00-\x7F]+$/.test(part)) {
      const words = part.split(/\s+/);
      let line = "";
      for (const word of words) {
        if ((line + " " + word).trim().length > maxChars && line) {
          lines.push(line);
          line = word;
        } else {
          line = (line + " " + word).trim();
        }
      }
      if (line) lines.push(line);
    } else {
      for (let i = 0; i < part.length; i += maxChars) lines.push(part.slice(i, i + maxChars));
    }
  }
  return lines.slice(0, 5);
}

function svgDoc(width, height, body) {
  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
<defs>
  <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
    <path d="M 0 0 L 10 5 L 0 10 z" fill="${palette.slate}"/>
  </marker>
  <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="#0f172a" flood-opacity="0.12"/>
  </filter>
</defs>
<rect x="0" y="0" width="${width}" height="${height}" fill="${palette.bg}"/>
${body}
</svg>`;
}

function title(text, subtitle = "") {
  return `<text x="36" y="42" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="24" font-weight="700" fill="${palette.ink}">${esc(text)}</text>
${subtitle ? `<text x="36" y="70" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="13" fill="${palette.muted}">${esc(subtitle)}</text>` : ""}`;
}

function box(x, y, w, h, label, opts = {}) {
  const fill = opts.fill || "#ffffff";
  const stroke = opts.stroke || palette.line;
  const accent = opts.accent || palette.teal;
  const lines = wrapText(label, opts.maxChars || Math.max(7, Math.floor(w / 17)));
  const lineHeight = opts.small ? 17 : 20;
  const total = (lines.length - 1) * lineHeight;
  const startY = y + h / 2 - total / 2 + 5;
  const text = lines
    .map((line, i) => `<text x="${x + w / 2}" y="${startY + i * lineHeight}" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="${opts.small ? 13 : 15}" font-weight="${opts.bold ? 700 : 600}" fill="${opts.text || palette.ink}">${esc(line)}</text>`)
    .join("");
  return `<g filter="${opts.shadow === false ? "" : "url(#shadow)"}">
    <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${opts.rx ?? 12}" fill="${fill}" stroke="${stroke}" stroke-width="1.4"/>
    <rect x="${x}" y="${y}" width="5" height="${h}" rx="2.5" fill="${accent}"/>
    ${text}
  </g>`;
}

function cylinder(x, y, w, h, label, opts = {}) {
  const fill = opts.fill || "#ffffff";
  const accent = opts.accent || palette.violet;
  return `<g filter="url(#shadow)">
    <path d="M${x} ${y + 12} C${x} ${y - 4}, ${x + w} ${y - 4}, ${x + w} ${y + 12} L${x + w} ${y + h - 12} C${x + w} ${y + h + 4}, ${x} ${y + h + 4}, ${x} ${y + h - 12} Z" fill="${fill}" stroke="${palette.line}" stroke-width="1.4"/>
    <ellipse cx="${x + w / 2}" cy="${y + 12}" rx="${w / 2}" ry="14" fill="#f5f3ff" stroke="${palette.line}" stroke-width="1.2"/>
    <rect x="${x}" y="${y + 11}" width="5" height="${h - 23}" fill="${accent}"/>
    <text x="${x + w / 2}" y="${y + h / 2 + 5}" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="15" font-weight="700" fill="${palette.ink}">${esc(label)}</text>
  </g>`;
}

function arrow(x1, y1, x2, y2, label = "", opts = {}) {
  const midX = (x1 + x2) / 2;
  const midY = (y1 + y2) / 2;
  const stroke = opts.color || palette.slate;
  return `<g>
    <path d="M ${x1} ${y1} L ${x2} ${y2}" fill="none" stroke="${stroke}" stroke-width="${opts.width || 2}" marker-end="url(#arrow)"/>
    ${label ? `<rect x="${midX - label.length * 6 - 8}" y="${midY - 18}" width="${label.length * 12 + 16}" height="24" rx="8" fill="${palette.bg}" stroke="${palette.line}"/>
    <text x="${midX}" y="${midY - 2}" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="12" fill="${palette.muted}">${esc(label)}</text>` : ""}
  </g>`;
}

function polyArrow(points, label = "", opts = {}) {
  const d = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0]} ${p[1]}`).join(" ");
  const p = points[Math.floor(points.length / 2)];
  return `<g>
    <path d="${d}" fill="none" stroke="${opts.color || palette.slate}" stroke-width="${opts.width || 2}" marker-end="url(#arrow)"/>
    ${label ? `<text x="${p[0]}" y="${p[1] - 8}" text-anchor="middle" font-family="Microsoft YaHei, Segoe UI, Arial" font-size="12" fill="${palette.muted}">${esc(label)}</text>` : ""}
  </g>`;
}

const diagrams = [];

diagrams.push({
  name: "01_system_context",
  width: 1180,
  height: 720,
  body: [
    title("系统上下文图", "展示 NLP VeriLens 与用户、外部服务和本地存储的边界"),
    box(70, 275, 170, 90, "课程展示用户\n输入文章与参数", { accent: palette.blue }),
    box(365, 230, 260, 180, "NLP VeriLens\nStreamlit Web 应用\nFactCheckPipeline", { accent: palette.teal, bold: true, maxChars: 16 }),
    box(790, 105, 220, 80, "DeepSeek / SiliconFlow\nOpenAI-compatible LLM", { accent: palette.violet }),
    box(790, 245, 220, 80, "Tavily / DuckDuckGo\n搜索服务", { accent: palette.blue }),
    box(790, 385, 220, 80, "公开网页来源\n证据正文与摘要", { accent: palette.green }),
    cylinder(790, 535, 220, 95, "SQLite 历史库", { accent: palette.amber }),
    arrow(240, 320, 365, 320, "请求/查看"),
    arrow(625, 260, 790, 145, "JSON 调用"),
    arrow(625, 300, 790, 285, "查询"),
    arrow(625, 340, 790, 425, "抓取"),
    arrow(625, 380, 790, 580, "保存"),
    arrow(365, 365, 240, 365, "报告/下载"),
  ].join("\n"),
});

diagrams.push({
  name: "02_architecture_components",
  width: 1280,
  height: 820,
  body: [
    title("总体架构图", "主控 pipeline 统一编排，模块通过 schemas.py 的 Pydantic 模型传递数据"),
    box(60, 120, 180, 80, "app.py\nStreamlit UI", { accent: palette.blue }),
    box(300, 120, 220, 80, "FactCheckPipeline\n统一流程入口", { accent: palette.teal, bold: true }),
    box(585, 120, 170, 80, "config.py\n集中配置", { accent: palette.amber }),
    box(810, 120, 190, 80, "schemas.py\n公共数据契约", { accent: palette.violet, bold: true }),
    cylinder(1060, 120, 160, 80, "database.py", { accent: palette.amber }),
    ...[
      ["preprocessor", 95, 295, palette.slate],
      ["claim_extractor", 285, 295, palette.green],
      ["query_generator", 475, 295, palette.green],
      ["search_manager\nsearch_providers", 665, 295, palette.blue],
      ["page_fetcher", 875, 295, palette.blue],
      ["passage_ranker", 1065, 295, palette.blue],
      ["numeric_checker", 185, 515, palette.amber],
      ["stance_classifier", 405, 515, palette.red],
      ["risk_scorer", 635, 515, palette.red],
      ["report_renderer", 865, 515, palette.teal],
    ].map(([label, x, y, color]) => box(x, y, 165, 86, label, { accent: color, small: true })),
    arrow(240, 160, 300, 160),
    arrow(520, 160, 585, 160),
    arrow(755, 160, 810, 160),
    arrow(1000, 160, 1060, 160),
    polyArrow([[410, 200], [410, 245], [177, 295]]),
    arrow(260, 338, 285, 338),
    arrow(450, 338, 475, 338),
    arrow(640, 338, 665, 338),
    arrow(830, 338, 875, 338),
    arrow(1040, 338, 1065, 338),
    polyArrow([[1148, 381], [1148, 455], [268, 455], [268, 515]]),
    arrow(350, 558, 405, 558),
    arrow(570, 558, 635, 558),
    arrow(800, 558, 865, 558),
    polyArrow([[410, 200], [410, 245], [1090, 245], [1090, 295]], "统一编排", { color: "#64748b" }),
  ].join("\n"),
});

diagrams.push({
  name: "03_data_flow",
  width: 1280,
  height: 560,
  body: [
    title("事实核查数据流图", "核心对象从请求一路转化为可解释报告，全部可导出 JSON"),
    ...[
      ["AnalysisRequest", 50, 230, palette.blue],
      ["CleanedInput", 210, 230, palette.slate],
      ["Claim[]", 370, 230, palette.green],
      ["SearchQuery[]", 530, 230, palette.green],
      ["SearchResult[]", 700, 230, palette.blue],
      ["EvidenceDocument[]", 875, 230, palette.blue],
      ["EvidencePassage[]", 1065, 230, palette.blue],
    ].map(([label, x, y, color]) => box(x, y, 140, 76, label, { accent: color, small: true, shadow: false })),
    box(370, 395, 180, 76, "ClaimVerdict[]\n证据立场判定", { accent: palette.red, shadow: false }),
    box(620, 395, 180, 76, "ArticleReport\n整体风险报告", { accent: palette.red, shadow: false }),
    box(870, 395, 180, 76, "Markdown / JSON\n下载与历史查看", { accent: palette.teal, shadow: false }),
    arrow(190, 268, 210, 268), arrow(350, 268, 370, 268), arrow(510, 268, 530, 268),
    arrow(670, 268, 700, 268), arrow(840, 268, 875, 268), arrow(1015, 268, 1065, 268),
    polyArrow([[1135, 306], [1135, 356], [460, 395]], "证据"),
    arrow(550, 433, 620, 433), arrow(800, 433, 870, 433),
  ].join("\n"),
});

diagrams.push({
  name: "04_pipeline_sequence",
  width: 1280,
  height: 760,
  body: [
    title("Pipeline 调用时序图", "一次 run() 调用中的主要协作顺序"),
    ...["UI", "Pipeline", "LLM", "Search", "Fetcher", "Ranker", "DB"].map((name, i) => {
      const x = 90 + i * 175;
      return `${box(x, 115, 120, 56, name, { accent: [palette.blue, palette.teal, palette.violet, palette.blue, palette.green, palette.amber, palette.slate][i], shadow: false })}
      <line x1="${x + 60}" y1="178" x2="${x + 60}" y2="690" stroke="${palette.line}" stroke-dasharray="5 6"/>`;
    }).join("\n"),
    ...[
      [150, 220, 325, 220, "提交 AnalysisRequest"],
      [325, 260, 500, 260, "抽取声明"],
      [325, 310, 500, 310, "生成查询"],
      [325, 360, 675, 360, "执行搜索"],
      [325, 410, 850, 410, "抓取网页"],
      [325, 460, 1025, 460, "证据排序"],
      [325, 510, 500, 510, "立场判定"],
      [325, 560, 1200, 560, "保存中间结果"],
      [325, 610, 150, 610, "返回 PipelineResult"],
    ].map(([x1, y1, x2, y2, label]) => arrow(x1, y1, x2, y2, label, { width: 1.8 })).join("\n"),
  ].join("\n"),
});

diagrams.push({
  name: "05_search_fetch_fallback",
  width: 1280,
  height: 760,
  body: [
    title("搜索与抓取兜底流程", "外部服务失败时记录错误并继续寻找可追溯证据"),
    box(70, 120, 185, 70, "SearchQuery", { accent: palette.green }),
    box(340, 105, 205, 70, "Tavily\n有 key 时优先", { accent: palette.blue }),
    box(340, 215, 205, 70, "DuckDuckGo 包", { accent: palette.blue }),
    box(340, 325, 205, 70, "DDG HTML / Bing", { accent: palette.blue }),
    box(340, 435, 205, 70, "Wikipedia API\n无 key 兜底", { accent: palette.violet }),
    box(660, 260, 205, 80, "SearchResult[]\n去重/排除域名", { accent: palette.teal }),
    box(970, 180, 210, 70, "安全 URL 检查\n阻止本地/私网", { accent: palette.red }),
    box(970, 310, 210, 70, "trafilatura\n正文抽取", { accent: palette.green }),
    box(970, 440, 210, 70, "摘要低权重兜底\n不中断任务", { accent: palette.amber }),
    arrow(255, 155, 340, 140),
    polyArrow([[442, 175], [442, 215]], "空/失败"),
    polyArrow([[442, 285], [442, 325]], "空/失败"),
    polyArrow([[442, 395], [442, 435]], "空/失败"),
    arrow(545, 140, 660, 280), arrow(545, 250, 660, 290), arrow(545, 360, 660, 300), arrow(545, 470, 660, 310),
    arrow(865, 300, 970, 215), arrow(1075, 250, 1075, 310), arrow(1075, 380, 1075, 440),
  ].join("\n"),
});

diagrams.push({
  name: "06_er_diagram",
  width: 1280,
  height: 920,
  body: [
    title("SQLite 数据库 ER 图", "保留最终报告，也保留声明、查询、证据和判定等中间过程"),
    box(520, 110, 220, 95, "analyses\nPK analysis_id\nstatus/risk/report_json", { accent: palette.teal, maxChars: 18 }),
    box(75, 285, 205, 105, "claims\nPK analysis_id+claim_id\nclaim_type/scores", { accent: palette.green }),
    box(355, 285, 205, 105, "search_queries\nPK analysis_id+query_id\nclaim_id/query_type", { accent: palette.green }),
    box(635, 285, 205, 105, "search_results\nPK analysis_id+result_id\nurl/domain/provider", { accent: palette.blue }),
    box(915, 285, 230, 105, "evidence_documents\nPK analysis_id+doc_id\nfetch_status/text/hash", { accent: palette.blue }),
    box(180, 535, 240, 105, "evidence_passages\nPK analysis_id+passage_id\ndoc_id/rank/scores", { accent: palette.amber }),
    box(520, 535, 230, 105, "verdicts\nPK analysis_id+claim_id\nstance/confidence", { accent: palette.red }),
    box(880, 535, 210, 105, "logs\nPK log_id\nmodule/message", { accent: palette.slate }),
    cylinder(525, 735, 230, 86, "完整 JSON 导出", { accent: palette.violet }),
    arrow(585, 205, 177, 285, "1:N"), arrow(615, 205, 457, 285, "1:N"), arrow(645, 205, 737, 285, "1:N"), arrow(675, 205, 1030, 285, "1:N"),
    arrow(560, 338, 635, 338, "query_id"), arrow(840, 338, 915, 338, "result_id"),
    polyArrow([[1030, 390], [1030, 470], [300, 470], [300, 535]], "doc_id"),
    polyArrow([[177, 390], [177, 475], [635, 475], [635, 535]], "claim_id"),
    polyArrow([[630, 205], [630, 250], [985, 250], [985, 535]], "1:N"),
    arrow(300, 640, 600, 735), arrow(635, 640, 640, 735), arrow(1030, 640, 690, 735),
  ].join("\n"),
});

diagrams.push({
  name: "07_model_relationship",
  width: 1280,
  height: 760,
  body: [
    title("Pydantic 数据模型关系图", "schemas.py 是模块之间的统一公共语言"),
    box(70, 115, 200, 78, "AnalysisRequest", { accent: palette.blue, bold: true }),
    box(360, 115, 200, 78, "CleanedInput", { accent: palette.slate }),
    box(650, 115, 200, 78, "PipelineResult", { accent: palette.teal, bold: true }),
    box(940, 115, 200, 78, "ArticleReport", { accent: palette.red, bold: true }),
    box(90, 330, 170, 78, "Claim", { accent: palette.green }),
    box(310, 330, 170, 78, "SearchQuery", { accent: palette.green }),
    box(530, 330, 170, 78, "SearchResult", { accent: palette.blue }),
    box(750, 330, 180, 78, "EvidenceDocument", { accent: palette.blue }),
    box(980, 330, 180, 78, "EvidencePassage", { accent: palette.amber }),
    box(525, 555, 200, 78, "ClaimVerdict", { accent: palette.red }),
    arrow(270, 154, 360, 154), arrow(560, 154, 650, 154), arrow(850, 154, 940, 154),
    polyArrow([[750, 193], [750, 260], [175, 330]], "contains"),
    arrow(260, 369, 310, 369), arrow(480, 369, 530, 369), arrow(700, 369, 750, 369), arrow(930, 369, 980, 369),
    polyArrow([[1070, 408], [1070, 500], [625, 555]], "evidence_used"),
    polyArrow([[175, 408], [175, 595], [525, 595]], "claim_id"),
    polyArrow([[625, 555], [870, 555], [940, 193]], "claim_reports"),
  ].join("\n"),
});

diagrams.push({
  name: "08_decision_risk_flow",
  width: 1280,
  height: 760,
  body: [
    title("立场判定与风险评分流程", "避免无证据强判，证据不足时自动限制置信度"),
    box(80, 125, 210, 70, "Claim + EvidencePassage[]", { accent: palette.blue }),
    box(390, 125, 210, 70, "NumericChecker\n数字/日期/单位", { accent: palette.amber }),
    box(700, 125, 230, 70, "LLM JSON 判定\n严格证据约束", { accent: palette.violet }),
    box(700, 265, 230, 86, "规则复核\n无证据/反证/数字冲突", { accent: palette.red }),
    box(1010, 215, 190, 86, "ClaimVerdict\n解释+证据来源", { accent: palette.teal }),
    box(270, 520, 210, 78, "stance_counts\n各类立场统计", { accent: palette.slate }),
    box(565, 520, 210, 78, "RiskScorer\n风险权重汇总", { accent: palette.red }),
    box(860, 520, 210, 78, "ArticleReport\nlow/medium/high", { accent: palette.red }),
    arrow(290, 160, 390, 160), arrow(600, 160, 700, 160), arrow(815, 195, 815, 265, "异常/冲突"),
    arrow(930, 310, 1010, 258), arrow(930, 160, 1010, 245),
    polyArrow([[1105, 301], [1105, 455], [375, 520]], "多声明汇总"),
    arrow(480, 559, 565, 559), arrow(775, 559, 860, 559),
    box(80, 315, 230, 70, "证据不足\nconfidence <= 0.55", { accent: palette.amber, shadow: false }),
    arrow(700, 308, 310, 350, "不足"),
  ].join("\n"),
});

diagrams.push({
  name: "09_test_strategy",
  width: 1180,
  height: 760,
  body: [
    title("测试策略图", "离线 mock 测试覆盖核心契约，真实外部服务只做烟测"),
    box(465, 100, 250, 70, "最终自检\npytest + compileall + 浏览器", { accent: palette.teal, bold: true }),
    box(390, 240, 400, 78, "Mock Pipeline 集成测试\n不依赖真实 LLM / 互联网", { accent: palette.blue }),
    box(115, 390, 220, 78, "数据模型测试\n枚举/序列化/校验", { accent: palette.violet }),
    box(365, 390, 220, 78, "NLP 单元测试\n预处理/数字/风险", { accent: palette.green }),
    box(615, 390, 220, 78, "搜索鲁棒测试\nfallback/snippet/URL", { accent: palette.amber }),
    box(865, 390, 220, 78, "UI 入口测试\n直接运行/箭头控件", { accent: palette.blue }),
    box(390, 545, 400, 78, "80+ 用例库\n文本/标题/URL 组合覆盖", { accent: palette.red }),
    arrow(590, 170, 590, 240), arrow(500, 318, 225, 390), arrow(535, 318, 475, 390), arrow(645, 318, 725, 390), arrow(690, 318, 975, 390),
    arrow(225, 468, 500, 545), arrow(475, 468, 550, 545), arrow(725, 468, 640, 545), arrow(975, 468, 680, 545),
  ].join("\n"),
});

diagrams.push({
  name: "10_deployment",
  width: 1180,
  height: 700,
  body: [
    title("部署与运行拓扑图", "本地课程展示部署，密钥从环境变量读取"),
    box(80, 190, 220, 90, "浏览器\nhttp://localhost:8502", { accent: palette.blue }),
    box(410, 165, 270, 140, "Streamlit 进程\nD:\\\\anaconda3\\\\python.exe\n-m streamlit run app.py", { accent: palette.teal, bold: true, maxChars: 18 }),
    cylinder(810, 120, 220, 80, ".env / 环境变量", { accent: palette.amber }),
    cylinder(810, 260, 220, 80, "data/factcheck.sqlite3", { accent: palette.violet }),
    box(810, 410, 220, 90, "外部网络\nLLM / 搜索 / 网页", { accent: palette.green }),
    box(410, 460, 270, 90, "Mock 测试模式\n离线可复现验收", { accent: palette.red }),
    arrow(300, 235, 410, 235, "访问"),
    arrow(680, 210, 810, 160, "读取配置"),
    arrow(680, 255, 810, 300, "保存历史"),
    arrow(680, 285, 810, 455, "可选真实调用"),
    arrow(545, 460, 545, 305, "测试注入"),
  ].join("\n"),
});

for (const diagram of diagrams) {
  const svg = svgDoc(diagram.width, diagram.height, diagram.body);
  const svgPath = path.join(OUT_DIR, `${diagram.name}.svg`);
  const pngPath = path.join(OUT_DIR, `${diagram.name}.png`);
  const htmlPath = path.join(OUT_DIR, `${diagram.name}.html`);
  fs.writeFileSync(svgPath, svg, "utf8");
  fs.writeFileSync(
    htmlPath,
    `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#f8fafc}</style>${svg}`,
    "utf8"
  );
  const result = spawnSync(CHROME, [
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    `--window-size=${diagram.width},${diagram.height}`,
    `--screenshot=${pngPath}`,
    `file:///${htmlPath.replace(/\\/g, "/")}`,
  ], { encoding: "utf8" });
  if (result.status !== 0) {
    console.error(result.stderr || result.stdout);
    process.exit(result.status || 1);
  }
  console.log(`${diagram.name}.png`);
}

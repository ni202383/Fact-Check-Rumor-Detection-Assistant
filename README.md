# 事实核查与谣言检测助手

这是一个基于大语言模型和互联网证据检索的事实核查课程项目。用户输入中文或英文文本后，系统会抽取可核查的原子事实声明，生成检索查询，搜索并抓取公开网页证据，筛选证据片段，判断声明与证据的关系。

所有声明级结论都需要尽量绑定证据片段。证据不足时会输出 `insufficient_evidence` 或 `unverifiable`，不会强行判定为已证实或已证伪。

## 功能

- Streamlit Web 界面，可在浏览器访问。
- Pydantic v2 数据模型：`AnalysisRequest`、`Claim`、`SearchQuery`、`SearchResult`、`EvidenceDocument`、`EvidencePassage`、`ClaimVerdict`、`ArticleReport`。
- OpenAI-compatible LLM 客户端，支持 SiliconFlow。
- Tavily / DuckDuckGo 搜索 provider，缺少依赖或配置时可用 Mock 离线模式。
- 安全网页抓取：阻止 `file://`、`ftp://`、localhost、私有 IP 和内网地址。
- `trafilatura` 正文抽取，BeautifulSoup 兜底。
- Passage 排序：BM25/规则分数、来源可信度、时效性、关键词命中和来源多样性。
- 数字、百分比、年份、金额、单位一致性检查。
- 文章级风险评分和解释。
- SQLite 保存任务历史和完整中间结果。
- JSON 和 Markdown 导出。
- pytest 离线测试。

## web网页示意图
![网页截图](ui_chrome_evidence_polished.png)

## 安装

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
pip install -r requirements.txt
```

macOS / Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## 环境变量

复制示例配置：

```bash
copy .env.example .env
```

SiliconFlow 推荐配置：

```env
OPENAI_BASE_URL=https://api.siliconflow.cn/v1
OPENAI_MODEL=deepseek-ai/DeepSeek-V4-Flash
```

API Key 不要写入代码。系统会优先读取标准变量 `OPENAI_API_KEY`，如果没有，再读取你电脑环境变量中的 `DEEPSEEK-V4-API`。

搜索配置：

```env
TAVILY_API_KEY=
SEARCH_PROVIDER=auto
```

`SEARCH_PROVIDER=auto` 时，有 Tavily key 优先使用 Tavily；否则尝试 DuckDuckGo；测试和离线演示可在 UI 中勾选 Mock 模式。

## 运行 Web 应用

```bash
streamlit run app.py
```

默认访问地址通常是：

```text
http://localhost:8501
```

## 测试

```bash
pytest -q
```

测试使用 `MockLLMClient` 和 `MockSearchProvider`，不会调用真实 LLM，也不会访问真实互联网。

## 演示样例

健康夸张型：

```text
某网文称某种食品三天内可以完全预防某疾病，并且已经被多国专家证实，建议所有人每天大量食用。
```

数字统计型：

```text
某文章称，2024年示例地区新能源发电量占全部发电量的50%，相关公共服务覆盖率达到99%。
```

过时信息型：

```text
一篇旧帖称某项政策目前仍按2020年的标准执行，并表示这是最新规定。
```

## 导出内容

JSON 导出包含完整中间结果：

- request
- claims
- queries
- search_results
- evidence_documents
- evidence_passages
- verdicts
- article_report

Markdown 导出包含整体结论、声明级判定、事实解释、判定依据、建议操作和证据来源。

## 注意事项

- 本系统只做公开资料核查，不替代医疗、法律、金融等专业意见。
- 报告措辞应理解为“根据本次检索到的公开证据”，不代表绝对最终裁决。
- 不会绕过登录、验证码、付费墙或访问规则。
- SQLite 只保存任务结果和短期复现数据，不作为本地证据知识库。

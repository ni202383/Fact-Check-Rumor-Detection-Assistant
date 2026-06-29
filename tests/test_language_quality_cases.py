from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factcheck.config import Settings
from factcheck.language_policy import text_matches_output_language
from factcheck.llm_client import MockLLMClient
from factcheck.pipeline import FactCheckPipeline
from factcheck.risk_scorer import RiskScorer
from factcheck.schemas import (
    AnalysisRequest,
    Claim,
    ClaimType,
    EvidenceDocument,
    EvidencePassage,
    FetchStatus,
    Language,
    SourceType,
    StanceLabel,
    utc_now_iso,
)
from factcheck.stance_classifier import StanceClassifier


@dataclass(frozen=True)
class QualityCase:
    case_id: str
    claim_text: str
    evidence_texts: tuple[str, ...]
    expected_language: Language
    expected_labels: set[StanceLabel]
    title: str = "Evidence"
    numeric_check: dict[str, list[str]] = field(default_factory=dict)


EMPTY_NUMERIC = {"detected_numbers": [], "matched_numbers": [], "mismatched_numbers": [], "unit_issues": []}


TYPICAL_CASES = [
    QualityCase(
        "typical_zh_capital_refuted",
        "日本的首都是大阪。",
        ("日本的首都是东京，也是日本政治和行政中心。", "东京是日本的首都。"),
        Language.ZH,
        {StanceLabel.REFUTED, StanceLabel.MISLEADING},
    ),
    QualityCase(
        "typical_zh_capital_supported",
        "日本的首都是东京。",
        ("日本的首都是东京，也是日本政治和行政中心。", "东京是日本的首都。"),
        Language.ZH,
        {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
    ),
    QualityCase(
        "typical_zh_water_numeric_refuted",
        "水在标准大气压下会在80摄氏度沸腾。",
        ("资料显示，水在标准大气压下通常在100摄氏度沸腾。", "标准大气压下水的沸点约为100摄氏度。"),
        Language.ZH,
        {StanceLabel.MISLEADING},
        numeric_check={
            "detected_numbers": ["80摄氏度", "100摄氏度"],
            "matched_numbers": [],
            "mismatched_numbers": ["80摄氏度 与证据 100摄氏度 差异较大"],
            "unit_issues": [],
        },
    ),
    QualityCase(
        "typical_zh_water_numeric_supported",
        "水在标准大气压下通常在100摄氏度沸腾。",
        ("资料显示，水在标准大气压下通常在100摄氏度沸腾。", "标准大气压下水的沸点约为100摄氏度。"),
        Language.ZH,
        {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
    ),
    QualityCase(
        "typical_zh_great_wall_refuted",
        "长城是唯一可以从月球上用肉眼看到的人造建筑。",
        ("权威科普资料称，从月球上无法用肉眼看到长城，这种说法没有证据。", "相关辟谣资料指出该说法不实。"),
        Language.ZH,
        {StanceLabel.REFUTED, StanceLabel.MISLEADING},
    ),
    QualityCase(
        "typical_zh_olympics_misleading",
        "2020年东京奥运会按原计划在2020年夏天举行。",
        ("东京奥运会因疫情推迟，并于2021年举行。", "奥运会原定2020年，但实际开幕时间为2021年。"),
        Language.ZH,
        {StanceLabel.MISLEADING},
        numeric_check={
            "detected_numbers": ["2020年", "2021年"],
            "matched_numbers": [],
            "mismatched_numbers": ["2020年 与证据 2021年 年份不一致"],
            "unit_issues": [],
        },
    ),
    QualityCase(
        "typical_zh_mixed_claim_refuted_part",
        "富士山是日本最高的人工建筑。",
        ("资料显示，富士山是日本最高峰，为自然形成的火山，并非人工建筑。", "相关资料否认富士山是人工建筑。"),
        Language.ZH,
        {StanceLabel.REFUTED},
    ),
    QualityCase(
        "typical_zh_cancer_insufficient",
        "某实验室昨天发现一种能让所有癌症立即消失的新药。",
        (),
        Language.ZH,
        {StanceLabel.INSUFFICIENT_EVIDENCE},
    ),
    QualityCase(
        "typical_zh_phone_insufficient",
        "某科技公司宣布2026年开始所有手机都不能连接互联网。",
        (),
        Language.ZH,
        {StanceLabel.INSUFFICIENT_EVIDENCE},
    ),
    QualityCase(
        "typical_en_capital_refuted",
        "The capital of Japan is Osaka.",
        ("Tokyo is the capital of Japan and the seat of the national government.", "Japan's capital city is Tokyo."),
        Language.EN,
        {StanceLabel.REFUTED},
    ),
    QualityCase(
        "typical_en_capital_supported_with_url_context",
        "The capital of Japan is Tokyo.",
        ("Tokyo is the capital of Japan and the seat of the national government.", "Japan's capital city is Tokyo."),
        Language.EN,
        {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
    ),
    QualityCase(
        "typical_mixed_ai_misleading",
        "某文章称，2026年 GPT-4 仍然是 OpenAI 发布的最新模型，并且所有主流 AI 产品只能处理文本，不能处理图片、音频或视频。",
        (
            "公开资料显示，当前AI产品已经支持图片、音频和视频等多模态输入。",
            "相关产品文档称新模型支持文本、图片、音频和视频输入。",
        ),
        Language.ZH,
        {StanceLabel.REFUTED},
    ),
]


def _quality_case_bank() -> list[QualityCase]:
    cases: list[QualityCase] = []

    for index in range(1, 11):
        cases.append(
            QualityCase(
                f"zh_supported_{index:02d}",
                f"案例{index:02d}称，广州是广东省省会。",
                ("资料显示，广州是广东省省会。", "公开资料称，广州是广东省省会。"),
                Language.ZH,
                {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
            )
        )
        cases.append(
            QualityCase(
                f"zh_refuted_{index:02d}",
                f"案例{index:02d}称，日本的首都是大阪。",
                ("日本的首都是东京。", "东京是日本的首都。"),
                Language.ZH,
                {StanceLabel.REFUTED},
            )
        )
        cases.append(
            QualityCase(
                f"zh_numeric_{index:02d}",
                f"案例{index:02d}称，该城市2024年常住人口为80万人。",
                ("统计公报显示，该城市2024年常住人口为100万人。", "年度数据表明常住人口为100万人。"),
                Language.ZH,
                {StanceLabel.MISLEADING},
                numeric_check={
                    "detected_numbers": ["80万人", "100万人"],
                    "matched_numbers": [],
                    "mismatched_numbers": ["80万人 与证据 100万人 差异较大"],
                    "unit_issues": [],
                },
            )
        )
        if index <= 5:
            cases.append(
                QualityCase(
                    f"zh_insufficient_{index:02d}",
                    f"案例{index:02d}称，某实验室昨天发现能让所有疾病立即消失的新技术。",
                    (),
                    Language.ZH,
                    {StanceLabel.INSUFFICIENT_EVIDENCE},
                )
            )

    for index in range(1, 11):
        cases.append(
            QualityCase(
                f"en_supported_{index:02d}",
                f"Case {index:02d} says Paris is the capital of France.",
                ("Paris is the capital of France.", "France's capital city is Paris."),
                Language.EN,
                {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
            )
        )
        cases.append(
            QualityCase(
                f"en_refuted_{index:02d}",
                f"Case {index:02d} says the capital of Japan is Osaka.",
                ("Tokyo is the capital of Japan.", "Japan's capital city is Tokyo."),
                Language.EN,
                {StanceLabel.REFUTED},
            )
        )
        cases.append(
            QualityCase(
                f"en_numeric_{index:02d}",
                f"Case {index:02d} says the city population was 80 million in 2024.",
                ("The official 2024 statistics say the city population was 100 million.", "The annual data lists 100 million residents."),
                Language.EN,
                {StanceLabel.MISLEADING},
                numeric_check={
                    "detected_numbers": ["80 million", "100 million"],
                    "matched_numbers": [],
                    "mismatched_numbers": ["80 million differs from evidence value 100 million"],
                    "unit_issues": [],
                },
            )
        )
        if index <= 5:
            cases.append(
                QualityCase(
                    f"en_insufficient_{index:02d}",
                    f"Case {index:02d} says a private lab found a device that cures every disease overnight.",
                    (),
                    Language.EN,
                    {StanceLabel.INSUFFICIENT_EVIDENCE},
                )
            )

    for index in range(1, 11):
        cases.append(
            QualityCase(
                f"mixed_supported_{index:02d}",
                f"案例{index:02d}称 WHO ended the COVID-19 PHEIC in May 2023。",
                ("证据显示 WHO ended the COVID-19 PHEIC in May 2023。", "公开资料称 WHO 在2023年5月结束该PHEIC。"),
                Language.ZH,
                {StanceLabel.SUPPORTED, StanceLabel.PARTIALLY_SUPPORTED},
            )
        )
        cases.append(
            QualityCase(
                f"mixed_refuted_{index:02d}",
                f"案例{index:02d}称 The capital of Japan is Osaka，日本首都是大阪。",
                ("Tokyo is the capital of Japan，证据称日本首都是东京。", "公开资料显示日本首都为东京。"),
                Language.ZH,
                {StanceLabel.REFUTED},
            )
        )
        cases.append(
            QualityCase(
                f"mixed_numeric_{index:02d}",
                f"案例{index:02d} says the 2024 rate was 80%，但证据称为100%。",
                ("公开数据称 the 2024 rate was 100%。", "年度报告显示该比例为100%。"),
                Language.ZH,
                {StanceLabel.MISLEADING},
                numeric_check={
                    "detected_numbers": ["80%", "100%"],
                    "matched_numbers": [],
                    "mismatched_numbers": ["80% 与证据 100% 差异较大"],
                    "unit_issues": [],
                },
            )
        )

    assert len(cases) == 100
    return cases


LANGUAGE_QUALITY_CASES = _quality_case_bank()


def _claim(case: QualityCase) -> Claim:
    return Claim(
        claim_id="C001",
        original_text=case.claim_text,
        normalized_claim=case.claim_text.strip("。.!?！？ "),
        claim_type=ClaimType.STATISTIC if case.numeric_check else ClaimType.EVENT,
        entities=[],
        numbers=case.numeric_check.get("detected_numbers", []),
        checkability_score=0.85,
        importance_score=0.75,
        priority_score=0.79,
        is_sensitive_domain=False,
    )


def _passages(case: QualityCase) -> list[EvidencePassage]:
    passages: list[EvidencePassage] = []
    for index, text in enumerate(case.evidence_texts, start=1):
        passages.append(
            EvidencePassage(
                passage_id=f"P{index:03d}",
                doc_id=f"D{index:03d}",
                claim_id="C001",
                text=text,
                start_char=0,
                end_char=len(text),
                bm25_score=0.85,
                source_score=0.8,
                freshness_score=0.8,
                query_match_score=0.85,
                final_rank_score=0.88,
                rank=index,
                url=f"https://example.org/evidence/{case.case_id}/{index}",
                title=case.title,
            )
        )
    return passages


def _documents(case: QualityCase) -> list[EvidenceDocument]:
    return [
        EvidenceDocument(
            doc_id=f"D{index:03d}",
            result_id=f"R{index:03d}",
            claim_id="C001",
            url=f"https://example.org/evidence/{case.case_id}/{index}",
            domain="example.org",
            title=case.title,
            text=text,
            fetched_at=utc_now_iso(),
            fetch_status=FetchStatus.SUCCESS,
            source_type=SourceType.MAINSTREAM_MEDIA,
            source_score=0.8,
            content_hash=f"{case.case_id}-{index}",
        )
        for index, text in enumerate(case.evidence_texts, start=1)
    ]


def _assert_language(text: str, language: Language, case_id: str) -> None:
    assert text_matches_output_language(text, language), f"{case_id} produced wrong-language text: {text}"


def _check_case(case: QualityCase) -> None:
    claim = _claim(case)
    passages = _passages(case)
    numeric_check = case.numeric_check or EMPTY_NUMERIC

    verdict = StanceClassifier(MockLLMClient()).classify(
        claim,
        passages,
        numeric_check,
        output_language=case.expected_language,
    )
    assert verdict.stance_label in case.expected_labels, case.case_id
    assert verdict.fact_explanation
    assert verdict.reasoning_summary
    assert verdict.recommended_user_action
    _assert_language(verdict.fact_explanation, case.expected_language, case.case_id)
    _assert_language(verdict.reasoning_summary, case.expected_language, case.case_id)
    _assert_language(verdict.recommended_user_action, case.expected_language, case.case_id)
    for point in verdict.supporting_points + verdict.contradicting_points + verdict.uncertain_points:
        _assert_language(point, case.expected_language, case.case_id)

    report = RiskScorer().score(
        AnalysisRequest(article_text=case.claim_text),
        f"A-{case.case_id}",
        [claim],
        [verdict],
        _documents(case),
        runtime_seconds=0.1,
    )
    _assert_language(report.overall_verdict, case.expected_language, case.case_id)
    _assert_language(report.summary, case.expected_language, case.case_id)
    for limitation in report.limitations:
        _assert_language(limitation, case.expected_language, case.case_id)


def test_typical_cases_have_reasonable_labels_and_answer_language() -> None:
    for case in TYPICAL_CASES:
        _check_case(case)


def test_one_hundred_language_quality_cases_have_reasonable_labels_and_answer_language() -> None:
    assert len(LANGUAGE_QUALITY_CASES) == 100
    for case in LANGUAGE_QUALITY_CASES:
        _check_case(case)


def _test_database_path(name: str) -> Path:
    path = Path(__file__).resolve().parents[1] / "data" / "test_runs" / f"{name}_{uuid4().hex}.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_mock_pipeline_preserves_english_answer_language() -> None:
    settings = Settings(DATABASE_PATH=str(_test_database_path("english_language")), SEARCH_PROVIDER="mock")
    pipeline = FactCheckPipeline(settings=settings, use_mock=True)
    result = pipeline.run(
        AnalysisRequest(
            article_text="According to the report, Paris is the capital of France in 2024.",
            title="English language smoke test",
            search_depth="quick",
            max_claims=2,
        )
    )

    assert result.article_report is not None
    for verdict in result.verdicts:
        _assert_language(verdict.fact_explanation, Language.EN, "pipeline_english")
        _assert_language(verdict.reasoning_summary, Language.EN, "pipeline_english")
        _assert_language(verdict.recommended_user_action, Language.EN, "pipeline_english")
    _assert_language(result.article_report.overall_verdict, Language.EN, "pipeline_english")
    _assert_language(result.article_report.summary, Language.EN, "pipeline_english")


def test_mock_pipeline_preserves_mixed_input_chinese_answer_language() -> None:
    settings = Settings(DATABASE_PATH=str(_test_database_path("mixed_language")), SEARCH_PROVIDER="mock")
    pipeline = FactCheckPipeline(settings=settings, use_mock=True)
    result = pipeline.run(
        AnalysisRequest(
            article_text="这篇文章称 WHO ended the COVID-19 PHEIC in May 2023，并且相关信息被多家媒体报道。",
            title="混合语言测试",
            search_depth="quick",
            max_claims=2,
        )
    )

    assert result.cleaned_input is not None
    assert result.cleaned_input.language == Language.MIXED
    assert result.article_report is not None
    for verdict in result.verdicts:
        _assert_language(verdict.fact_explanation, Language.ZH, "pipeline_mixed")
        _assert_language(verdict.reasoning_summary, Language.ZH, "pipeline_mixed")
        _assert_language(verdict.recommended_user_action, Language.ZH, "pipeline_mixed")
    _assert_language(result.article_report.overall_verdict, Language.ZH, "pipeline_mixed")
    _assert_language(result.article_report.summary, Language.ZH, "pipeline_mixed")

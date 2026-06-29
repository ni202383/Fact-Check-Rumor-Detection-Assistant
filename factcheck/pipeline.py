"""Unified orchestration entry point for the fact-checking workflow."""

from __future__ import annotations

import time
from collections.abc import Callable

from factcheck.config import Settings, get_settings
from factcheck.database import Repository
from factcheck.schemas import AnalysisRequest, JobStatus, PipelineResult


ProgressCallback = Callable[[str, float], None]


class FactCheckPipeline:
    """Run the complete evidence-based fact-checking workflow."""

    def __init__(
        self,
        settings: Settings | None = None,
        repository: Repository | None = None,
        llm_client: object | None = None,
        search_provider: object | None = None,
        use_mock: bool = False,
    ) -> None:
        self.settings = settings or get_settings()
        self.repository = repository or Repository(self.settings.database_path)
        self.llm_client = llm_client
        self.search_provider = search_provider
        self.use_mock = use_mock

    def run(self, request: AnalysisRequest, progress_callback: ProgressCallback | None = None) -> PipelineResult:
        """Run the pipeline and return all intermediate and final artifacts."""

        start = time.perf_counter()
        analysis_id = self.repository.create_analysis(request)
        result = PipelineResult(analysis_id=analysis_id, request=request, status=JobStatus.RUNNING)
        self.repository.update_status(analysis_id, JobStatus.RUNNING, "analysis started")

        def progress(message: str, ratio: float) -> None:
            if progress_callback:
                progress_callback(message, ratio)

        try:
            from factcheck.claim_extractor import ClaimExtractor
            from factcheck.llm_client import MockLLMClient, OpenAICompatibleLLMClient
            from factcheck.numeric_checker import NumericChecker
            from factcheck.page_fetcher import PageFetcher
            from factcheck.passage_ranker import PassageRanker
            from factcheck.preprocessor import Preprocessor
            from factcheck.query_generator import QueryGenerator
            from factcheck.risk_scorer import RiskScorer
            from factcheck.search_manager import SearchManager
            from factcheck.search_providers import build_search_provider
            from factcheck.stance_classifier import StanceClassifier

            llm = self.llm_client
            if llm is None:
                llm = MockLLMClient() if self.use_mock else OpenAICompatibleLLMClient(self.settings)
            provider = self.search_provider
            if provider is None:
                provider = build_search_provider(self.settings, force_mock=self.use_mock)

            progress("预处理文本", 0.08)
            cleaned = Preprocessor(max_input_chars=self.settings.max_input_chars).process(request)
            result.cleaned_input = cleaned

            progress("抽取可核查声明", 0.18)
            extractor = ClaimExtractor(llm)
            claims, ignored = extractor.extract(request, cleaned)
            result.claims = claims
            result.ignored_sentences = ignored
            self.repository.save_claims(analysis_id, claims)

            progress("生成搜索查询", 0.30)
            queries = QueryGenerator(llm).generate(request, claims)
            result.queries = queries
            self.repository.save_queries(analysis_id, queries)

            progress("检索公开证据", 0.42)
            search_manager = SearchManager(provider, settings=self.settings)
            search_results = search_manager.search(request, queries)
            result.search_results = search_results
            result.errors.extend(search_manager.errors)
            self.repository.save_search_results(analysis_id, search_results)

            progress("抓取网页正文", 0.55)
            documents = PageFetcher(self.settings).fetch_all(search_results)
            result.evidence_documents = documents
            self.repository.save_documents(analysis_id, documents)

            progress("筛选证据片段", 0.68)
            passages = PassageRanker().rank(claims, queries, documents, request.search_depth)
            result.evidence_passages = passages
            self.repository.save_passages(analysis_id, passages)

            progress("判断声明与证据关系", 0.80)
            checker = NumericChecker()
            classifier = StanceClassifier(llm)
            verdicts = []
            for claim in claims:
                claim_passages = [p for p in passages if p.claim_id == claim.claim_id]
                numeric_check = checker.check(claim, claim_passages)
                verdicts.append(classifier.classify(claim, claim_passages, numeric_check, output_language=cleaned.language))
            result.verdicts = verdicts
            self.repository.save_verdicts(analysis_id, verdicts)

            progress("汇总整体风险", 0.92)
            report = RiskScorer().score(
                request=request,
                analysis_id=analysis_id,
                claims=claims,
                verdicts=verdicts,
                documents=documents,
                runtime_seconds=time.perf_counter() - start,
            )
            result.article_report = report
            result.status = JobStatus.SUCCEEDED
            self.repository.finalize_analysis(analysis_id, report)

            progress("完成", 1.0)
            return result
        except Exception as exc:
            result.status = JobStatus.FAILED
            result.errors.append(str(exc))
            self.repository.fail_analysis(analysis_id, "pipeline", str(exc))
            raise

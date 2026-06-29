"""Shared Pydantic models and enums for the fact-checking pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class StrEnum(str, Enum):
    """String enum that serializes to its raw value."""

    def __str__(self) -> str:
        return self.value


class Language(StrEnum):
    AUTO = "auto"
    ZH = "zh"
    EN = "en"
    MIXED = "mixed"


class ClaimType(StrEnum):
    STATISTIC = "statistic"
    EVENT = "event"
    CAUSAL = "causal"
    SCIENTIFIC = "scientific"
    POLICY = "policy"
    IDENTITY = "identity"
    QUOTE = "quote"
    COMPARISON = "comparison"
    HEALTH = "health"
    FINANCE = "finance"
    LEGAL = "legal"
    OTHER = "other"


class SearchDepth(StrEnum):
    QUICK = "quick"
    STANDARD = "standard"
    DEEP = "deep"


class SearchProviderName(StrEnum):
    AUTO = "auto"
    TAVILY = "tavily"
    DUCKDUCKGO = "duckduckgo"
    MOCK = "mock"


class SearchQueryType(StrEnum):
    PRECISE = "precise"
    NEUTRAL = "neutral"
    COUNTER = "counter"
    SOURCE_CONTEXT = "source_context"


class FetchStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"
    TIMEOUT = "timeout"


class SourceType(StrEnum):
    OFFICIAL = "official"
    ACADEMIC = "academic"
    DATA_PORTAL = "data_portal"
    MAINSTREAM_MEDIA = "mainstream_media"
    PROFESSIONAL_ORG = "professional_org"
    ENCYCLOPEDIA = "encyclopedia"
    COMPANY = "company"
    BLOG_FORUM = "blog_forum"
    SOCIAL_MEDIA = "social_media"
    UNKNOWN = "unknown"


class StanceLabel(StrEnum):
    SUPPORTED = "supported"
    REFUTED = "refuted"
    PARTIALLY_SUPPORTED = "partially_supported"
    MISLEADING = "misleading"
    OUTDATED = "outdated"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    UNVERIFIABLE = "unverifiable"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


def utc_now_iso() -> str:
    """Return a timezone-aware ISO 8601 timestamp."""

    return datetime.now(timezone.utc).isoformat()


class FactCheckBaseModel(BaseModel):
    """Base model with JSON-friendly enum behavior."""

    model_config = ConfigDict(use_enum_values=False, extra="forbid")


class AnalysisRequest(FactCheckBaseModel):
    article_text: str = Field(..., min_length=1)
    title: str | None = None
    source_url: str | None = None
    language: Language = Language.AUTO
    max_claims: int = Field(default=8, ge=1, le=15)
    search_depth: SearchDepth = SearchDepth.STANDARD
    freshness_days: int | None = Field(default=None, ge=1, le=3650)
    excluded_domains: list[str] = Field(default_factory=list)
    created_by: str = "local_user"

    @field_validator("article_text")
    @classmethod
    def validate_article_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped or len(stripped) >= 12000:
            raise ValueError("article_text must be non-empty and fewer than 12000 characters")
        return stripped

    @field_validator("title", "source_url", mode="before")
    @classmethod
    def blank_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("excluded_domains", mode="before")
    @classmethod
    def normalize_excluded_domains(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [part.strip() for part in value.split(",")]
        return [str(domain).lower().strip() for domain in value if str(domain).strip()]


class CleanedInput(FactCheckBaseModel):
    original_text: str
    normalized_text: str
    sentences: list[str]
    language: Language


class IgnoredSentence(FactCheckBaseModel):
    text: str
    ignored_reason: str


class Claim(FactCheckBaseModel):
    claim_id: str
    original_text: str
    normalized_claim: str
    claim_type: ClaimType
    entities: list[str] = Field(default_factory=list)
    numbers: list[str] = Field(default_factory=list)
    time_scope: str | None = None
    location_scope: str | None = None
    checkability_score: float = Field(..., ge=0, le=1)
    importance_score: float = Field(..., ge=0, le=1)
    priority_score: float = Field(..., ge=0, le=1)
    is_sensitive_domain: bool
    ignored_reason: str | None = None

    @model_validator(mode="after")
    def validate_priority_and_sensitive_domain(self) -> "Claim":
        expected = round(0.6 * self.importance_score + 0.4 * self.checkability_score, 4)
        if abs(self.priority_score - expected) > 0.0001:
            self.priority_score = expected
        if self.claim_type in {ClaimType.HEALTH, ClaimType.FINANCE, ClaimType.LEGAL}:
            self.is_sensitive_domain = True
        return self


class SearchQuery(FactCheckBaseModel):
    query_id: str
    claim_id: str
    query: str = Field(..., min_length=5, max_length=300)
    query_type: SearchQueryType
    language: Language
    must_include_terms: list[str] = Field(default_factory=list)
    freshness_days: int | None = Field(default=None, ge=1, le=3650)
    rationale: str


class SearchResult(FactCheckBaseModel):
    result_id: str
    query_id: str
    claim_id: str
    title: str
    url: str
    domain: str
    snippet: str = ""
    published_at: str | None = None
    rank: int = Field(..., ge=1)
    provider: SearchProviderName
    source_type: SourceType
    source_score: float = Field(..., ge=0, le=1)


class EvidenceDocument(FactCheckBaseModel):
    doc_id: str
    result_id: str
    claim_id: str
    url: str
    domain: str
    title: str
    text: str = ""
    published_at: str | None = None
    fetched_at: str
    fetch_status: FetchStatus
    error_message: str | None = None
    source_type: SourceType
    source_score: float = Field(..., ge=0, le=1)
    content_hash: str


class EvidencePassage(FactCheckBaseModel):
    passage_id: str
    doc_id: str
    claim_id: str
    text: str = Field(..., min_length=1, max_length=1200)
    start_char: int = Field(..., ge=0)
    end_char: int = Field(..., ge=0)
    bm25_score: float = Field(..., ge=0, le=1)
    source_score: float = Field(..., ge=0, le=1)
    freshness_score: float = Field(..., ge=0, le=1)
    query_match_score: float = Field(..., ge=0, le=1)
    final_rank_score: float = Field(..., ge=0, le=1)
    rank: int = Field(..., ge=1)
    url: str
    title: str

    @model_validator(mode="after")
    def validate_offsets(self) -> "EvidencePassage":
        if self.end_char < self.start_char:
            raise ValueError("end_char must be greater than or equal to start_char")
        return self


def default_numeric_check() -> dict[str, list[str]]:
    return {
        "detected_numbers": [],
        "matched_numbers": [],
        "mismatched_numbers": [],
        "unit_issues": [],
    }


class ClaimVerdict(FactCheckBaseModel):
    claim_id: str
    stance_label: StanceLabel
    confidence: float = Field(..., ge=0, le=1)
    fact_explanation: str
    reasoning_summary: str
    evidence_used: list[str] = Field(default_factory=list)
    supporting_points: list[str] = Field(default_factory=list)
    contradicting_points: list[str] = Field(default_factory=list)
    uncertain_points: list[str] = Field(default_factory=list)
    numeric_check: dict[str, list[str]] = Field(default_factory=default_numeric_check)
    recommended_user_action: str

    @model_validator(mode="after")
    def enforce_confidence_caps(self) -> "ClaimVerdict":
        if self.stance_label == StanceLabel.INSUFFICIENT_EVIDENCE and self.confidence > 0.55:
            self.confidence = 0.55
        if not self.evidence_used and self.stance_label not in {
            StanceLabel.INSUFFICIENT_EVIDENCE,
            StanceLabel.UNVERIFIABLE,
        }:
            raise ValueError("evidence-based stance labels require evidence_used")
        for key in ("detected_numbers", "matched_numbers", "mismatched_numbers", "unit_issues"):
            self.numeric_check.setdefault(key, [])
        return self


class ArticleReport(FactCheckBaseModel):
    analysis_id: str
    title: str
    overall_verdict: str
    risk_level: RiskLevel
    risk_score: float = Field(..., ge=0, le=100)
    summary: str
    claim_count: int = Field(..., ge=0)
    stance_counts: dict[str, int]
    claim_reports: list[ClaimVerdict]
    source_summary: dict[str, Any]
    limitations: list[str] = Field(default_factory=list)
    created_at: str
    runtime_seconds: float = Field(..., ge=0)


class PipelineResult(FactCheckBaseModel):
    analysis_id: str
    request: AnalysisRequest
    cleaned_input: CleanedInput | None = None
    ignored_sentences: list[IgnoredSentence] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    queries: list[SearchQuery] = Field(default_factory=list)
    search_results: list[SearchResult] = Field(default_factory=list)
    evidence_documents: list[EvidenceDocument] = Field(default_factory=list)
    evidence_passages: list[EvidencePassage] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    article_report: ArticleReport | None = None
    status: JobStatus = JobStatus.PENDING
    errors: list[str] = Field(default_factory=list)

    def to_export_dict(self) -> dict[str, Any]:
        """Return a complete JSON-serializable export envelope."""

        return self.model_dump(mode="json")

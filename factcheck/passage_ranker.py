"""Evidence passage segmentation and ranking."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from factcheck.schemas import (
    Claim,
    EvidenceDocument,
    EvidencePassage,
    FetchStatus,
    SearchDepth,
    SearchQuery,
)
from factcheck.utils import normalize_whitespace


@dataclass
class _CandidatePassage:
    doc: EvidenceDocument
    text: str
    start_char: int
    end_char: int
    bm25_score: float = 0.0
    query_match_score: float = 0.0
    freshness_score: float = 0.5
    final_rank_score: float = 0.0


class PassageRanker:
    """Rank candidate evidence passages using BM25 and source quality signals."""

    def __init__(self, max_chars: int = 900, overlap_chars: int = 120) -> None:
        self.max_chars = max_chars
        self.overlap_chars = overlap_chars

    def rank(
        self,
        claims: list[Claim],
        queries: list[SearchQuery],
        documents: list[EvidenceDocument],
        search_depth: SearchDepth = SearchDepth.STANDARD,
    ) -> list[EvidencePassage]:
        if not claims or not documents:
            return []

        query_by_claim: dict[str, list[SearchQuery]] = {}
        for query in queries:
            query_by_claim.setdefault(query.claim_id, []).append(query)

        docs_by_claim: dict[str, list[EvidenceDocument]] = {}
        for doc in documents:
            if doc.fetch_status == FetchStatus.SUCCESS and doc.text.strip():
                docs_by_claim.setdefault(doc.claim_id, []).append(doc)

        ranked: list[EvidencePassage] = []
        top_k = _top_k_for_depth(search_depth)
        for claim in claims:
            candidates = self._candidate_passages(docs_by_claim.get(claim.claim_id, []))
            if not candidates:
                continue

            self._score_bm25(claim, query_by_claim.get(claim.claim_id, []), candidates)
            for candidate in candidates:
                candidate.query_match_score = _query_match_score(
                    candidate.text,
                    claim,
                    query_by_claim.get(claim.claim_id, []),
                )
                candidate.freshness_score = _freshness_score(candidate.doc.published_at)

            ranked_candidates = _apply_final_scores(candidates)
            for rank, candidate in enumerate(ranked_candidates[:top_k], start=1):
                ranked.append(
                    EvidencePassage(
                        passage_id=_passage_id(candidate.doc.doc_id, candidate.start_char, candidate.end_char),
                        doc_id=candidate.doc.doc_id,
                        claim_id=claim.claim_id,
                        text=candidate.text[:1200],
                        start_char=candidate.start_char,
                        end_char=candidate.end_char,
                        bm25_score=round(candidate.bm25_score, 4),
                        source_score=round(candidate.doc.source_score, 4),
                        freshness_score=round(candidate.freshness_score, 4),
                        query_match_score=round(candidate.query_match_score, 4),
                        final_rank_score=round(candidate.final_rank_score, 4),
                        rank=rank,
                        url=candidate.doc.url,
                        title=candidate.doc.title,
                    )
                )
        return ranked

    def _candidate_passages(self, documents: list[EvidenceDocument]) -> list[_CandidatePassage]:
        candidates: list[_CandidatePassage] = []
        for doc in documents:
            text = normalize_whitespace(doc.text)
            if not text:
                continue
            for start, end, chunk in _split_text(text, self.max_chars, self.overlap_chars):
                candidates.append(_CandidatePassage(doc=doc, text=chunk, start_char=start, end_char=end))
        return candidates

    def _score_bm25(
        self,
        claim: Claim,
        queries: list[SearchQuery],
        candidates: list[_CandidatePassage],
    ) -> None:
        query_text = " ".join(
            [
                claim.normalized_claim,
                claim.original_text,
                " ".join(term for query in queries for term in query.must_include_terms),
                " ".join(query.query for query in queries),
            ]
        )
        query_tokens = _tokenize(query_text)
        corpus_tokens = [_tokenize(candidate.text) for candidate in candidates]
        if not query_tokens or not any(corpus_tokens):
            for candidate in candidates:
                candidate.bm25_score = 0.0
            return

        scores = _bm25_scores(corpus_tokens, query_tokens)
        max_score = max(scores) if scores else 0.0
        for candidate, score in zip(candidates, scores, strict=False):
            candidate.bm25_score = 0.0 if max_score <= 0 else min(1.0, score / max_score)
            if _relation_evidence_bonus(claim.normalized_claim, candidate.text):
                candidate.bm25_score = max(candidate.bm25_score, 0.96)


def _split_text(text: str, max_chars: int, overlap_chars: int) -> list[tuple[int, int, str]]:
    if len(text) <= max_chars:
        return [(0, len(text), text)]

    boundaries = [match.end() for match in re.finditer(r"[。！？.!?]\s*", text)]
    chunks: list[tuple[int, int, str]] = []
    start = 0
    while start < len(text):
        hard_end = min(len(text), start + max_chars)
        end = _best_boundary(boundaries, start, hard_end) or hard_end
        chunk = text[start:end].strip()
        if chunk:
            chunks.append((start, end, chunk))
        if end >= len(text):
            break
        start = max(end - overlap_chars, start + 1)
    return chunks


def _best_boundary(boundaries: list[int], start: int, hard_end: int) -> int | None:
    usable = [point for point in boundaries if start + 250 <= point <= hard_end]
    return usable[-1] if usable else None


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[\u4e00-\u9fff]", lowered)
    if any("\u4e00" <= char <= "\u9fff" for char in lowered):
        try:
            import jieba

            words = [word.strip().lower() for word in jieba.cut(lowered) if word.strip()]
            tokens.extend(word for word in words if len(word) > 1)
        except Exception:
            pass
    return tokens


def _bm25_scores(corpus_tokens: list[list[str]], query_tokens: list[str]) -> list[float]:
    try:
        from rank_bm25 import BM25Okapi

        bm25 = BM25Okapi(corpus_tokens)
        return [float(score) for score in bm25.get_scores(query_tokens)]
    except Exception:
        return _simple_bm25_scores(corpus_tokens, query_tokens)


def _simple_bm25_scores(corpus_tokens: list[list[str]], query_tokens: list[str]) -> list[float]:
    doc_count = len(corpus_tokens)
    avgdl = sum(len(doc) for doc in corpus_tokens) / max(doc_count, 1)
    dfs: dict[str, int] = {}
    for doc in corpus_tokens:
        for token in set(doc):
            dfs[token] = dfs.get(token, 0) + 1

    k1 = 1.5
    b = 0.75
    scores: list[float] = []
    for doc in corpus_tokens:
        doc_len = max(len(doc), 1)
        frequencies: dict[str, int] = {}
        for token in doc:
            frequencies[token] = frequencies.get(token, 0) + 1
        score = 0.0
        for token in query_tokens:
            tf = frequencies.get(token, 0)
            if not tf:
                continue
            df = dfs.get(token, 0)
            idf = math.log(1 + (doc_count - df + 0.5) / (df + 0.5))
            denom = tf + k1 * (1 - b + b * doc_len / max(avgdl, 1))
            score += idf * tf * (k1 + 1) / denom
        scores.append(score)
    return scores


def _query_match_score(text: str, claim: Claim, queries: list[SearchQuery]) -> float:
    passage_tokens = set(_tokenize(text))
    terms = set(_tokenize(claim.normalized_claim))
    for query in queries:
        terms.update(_tokenize(query.query))
        for term in query.must_include_terms:
            terms.update(_tokenize(term))
    if not terms or not passage_tokens:
        return 0.0
    score = min(1.0, len(terms & passage_tokens) / max(len(terms), 1))
    if _relation_evidence_bonus(claim.normalized_claim, text):
        score = max(score, 0.85)
    return score


def _relation_evidence_bonus(claim_text: str, passage_text: str) -> bool:
    claim_subjects = _capital_subjects(claim_text)
    if not claim_subjects:
        return False
    passage_subjects = _capital_subjects(passage_text)
    return any(left and right and (left in right or right in left) for left in claim_subjects for right in passage_subjects)


def _capital_subjects(text: str) -> set[str]:
    subjects: set[str] = set()
    for pattern in (
        r"(?:the\s+)?capital(?:\s+city)?\s+of\s+(?P<subject>[A-Za-z .\-]{2,40})",
        r"(?P<subject>[A-Za-z .\-]{2,40})\s+capital(?:\s+city)?",
    ):
        for match in re.finditer(pattern, text, flags=re.I):
            subject = re.sub(r"[^a-z0-9]+", "", match.group("subject").lower())
            if subject:
                subjects.add(subject)

    for match in re.finditer(r"(?P<subject>[\u4e00-\u9fffA-Za-z·.\-]{2,30})(?:的)?(?:首都|首府)", text, flags=re.I):
        subject = re.sub(r"[\W_]+", "", match.group("subject").lower())
        if subject:
            subjects.add(subject)
    return subjects


def _freshness_score(published_at: str | None) -> float:
    if not published_at:
        return 0.5
    parsed = _parse_date(published_at)
    if not parsed:
        return 0.5
    now = datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    age_days = max((now - parsed).days, 0)
    if age_days <= 30:
        return 1.0
    if age_days >= 1825:
        return 0.2
    return max(0.2, 1.0 - (age_days - 30) / 2243)


def _parse_date(value: str) -> datetime | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    for pattern in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return datetime.strptime(cleaned.replace("Z", "+0000"), pattern)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError:
        return None


def _apply_final_scores(candidates: list[_CandidatePassage]) -> list[_CandidatePassage]:
    domain_counts: dict[str, int] = {}
    prelim = sorted(
        candidates,
        key=lambda item: (item.bm25_score, item.query_match_score, item.doc.source_score),
        reverse=True,
    )
    for candidate in prelim:
        domain = candidate.doc.domain
        prior_count = domain_counts.get(domain, 0)
        diversity_bonus = 1.0 if prior_count == 0 else max(0.0, 0.5 - prior_count * 0.15)
        domain_counts[domain] = prior_count + 1
        candidate.final_rank_score = min(
            1.0,
            max(
                0.0,
                0.45 * candidate.bm25_score
                + 0.25 * candidate.doc.source_score
                + 0.15 * candidate.freshness_score
                + 0.10 * candidate.query_match_score
                + 0.05 * diversity_bonus,
            ),
        )
    return sorted(prelim, key=lambda item: item.final_rank_score, reverse=True)


def _top_k_for_depth(search_depth: SearchDepth) -> int:
    if search_depth == SearchDepth.QUICK:
        return 4
    if search_depth == SearchDepth.DEEP:
        return 10
    return 6


def _passage_id(doc_id: str, start: int, end: int) -> str:
    digest = hashlib.sha256(f"{doc_id}:{start}:{end}".encode("utf-8")).hexdigest()[:16]
    return f"passage_{digest}"

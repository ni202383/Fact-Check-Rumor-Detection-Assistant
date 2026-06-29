"""Shared utility helpers."""

from __future__ import annotations

import hashlib
import ipaddress
import re
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse

from factcheck.schemas import SourceType


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def normalize_whitespace(text: str) -> str:
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def domain_from_url(url: str) -> str:
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    return domain[4:] if domain.startswith("www.") else domain


def is_private_or_local_hostname(hostname: str) -> bool:
    host = hostname.lower().strip()
    if host in {"localhost", "0.0.0.0"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False


def is_safe_http_url(url: str) -> tuple[bool, str | None]:
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        return False, "only http and https URLs are allowed"
    if not parsed.hostname:
        return False, "URL hostname is missing"
    if is_private_or_local_hostname(parsed.hostname):
        return False, "localhost, private IPs and intranet hosts are blocked"
    return True, None


def classify_source(domain: str, title: str = "") -> SourceType:
    value = f"{domain} {title}".lower()
    if any(token in value for token in [".gov", "who.int", "un.org", "europa.eu", "court", "监管", "政府"]):
        return SourceType.OFFICIAL
    if any(token in value for token in ["doi.org", "pubmed", "arxiv", ".edu", "university", "journal"]):
        return SourceType.ACADEMIC
    if any(token in value for token in ["data.", "stats", "stat", "统计局", "open data"]):
        return SourceType.DATA_PORTAL
    if any(token in value for token in ["association", "society", "standard", "协会", "学会"]):
        return SourceType.PROFESSIONAL_ORG
    if any(token in value for token in ["reuters", "apnews", "bbc", "cnn", "nytimes", "xinhua", "people.com.cn", "news"]):
        return SourceType.MAINSTREAM_MEDIA
    if any(token in value for token in ["wikipedia", "baike", "百科"]):
        return SourceType.ENCYCLOPEDIA
    if any(token in value for token in ["reddit", "weibo", "twitter", "x.com", "facebook"]):
        return SourceType.SOCIAL_MEDIA
    if any(token in value for token in ["blog", "forum", "bbs", "知乎", "zhihu"]):
        return SourceType.BLOG_FORUM
    if any(token in value for token in ["company", "corp", "inc", "ltd", "官网"]):
        return SourceType.COMPANY
    return SourceType.UNKNOWN


SOURCE_BASE_SCORE = {
    SourceType.OFFICIAL: 0.95,
    SourceType.ACADEMIC: 0.90,
    SourceType.DATA_PORTAL: 0.88,
    SourceType.PROFESSIONAL_ORG: 0.82,
    SourceType.MAINSTREAM_MEDIA: 0.72,
    SourceType.ENCYCLOPEDIA: 0.62,
    SourceType.COMPANY: 0.55,
    SourceType.BLOG_FORUM: 0.35,
    SourceType.SOCIAL_MEDIA: 0.25,
    SourceType.UNKNOWN: 0.45,
}


def source_score(source_type: SourceType, domain_bonus: float = 0.0, risk_penalty: float = 0.0) -> float:
    score = SOURCE_BASE_SCORE[source_type] + min(domain_bonus, 0.05) - min(risk_penalty, 0.25)
    return max(0.0, min(1.0, round(score, 4)))

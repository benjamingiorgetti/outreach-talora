from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Iterable
from urllib.parse import urlparse


def utc_now() -> datetime:
    return datetime.now(UTC)


def isoformat(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-")


def normalize_url(value: str) -> str:
    if not value:
        return ""
    parsed = urlparse(value.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    return f"{host}{path}"


def domain_from_url(value: str) -> str:
    if not value:
        return ""
    return urlparse(value).netloc.lower().removeprefix("www.")


def dedupe_key(maps_url: str, website_url: str, business_name: str) -> str:
    basis = normalize_url(maps_url) or f"{domain_from_url(website_url)}::{normalize_text(business_name)}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def compute_followup_due(sent_at: datetime, delay_hours: int = 72) -> datetime:
    return sent_at + timedelta(hours=delay_hours)


def jitter_seconds(min_seconds: int = 90, max_seconds: int = 180, rng: random.Random | None = None) -> int:
    random_source = rng or random
    return random_source.randint(min_seconds, max_seconds)


def chunked(items: Iterable, size: int):
    bucket = []
    for item in items:
        bucket.append(item)
        if len(bucket) == size:
            yield bucket
            bucket = []
    if bucket:
        yield bucket

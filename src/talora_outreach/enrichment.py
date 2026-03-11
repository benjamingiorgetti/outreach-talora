from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup


EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
BOOKING_TERMS = [
    "turnos",
    "reserva",
    "reservá",
    "reserva tu turno",
    "agenda",
    "agendá",
    "sacar turno",
    "book",
    "whatsapp",
]


@dataclass(slots=True)
class WebsiteEnrichmentResult:
    contact_email: str = ""
    booking_signals: list[str] | None = None
    notes: str = ""
    visited_urls: list[str] | None = None


def extract_emails_from_html(html: str) -> list[str]:
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    emails = set()
    for tag in soup.select("a[href^='mailto:']"):
        href = tag.get("href", "").replace("mailto:", "")
        href = href.split("?")[0].strip()
        if EMAIL_RE.fullmatch(href):
            emails.add(href.lower())
    text = unescape(soup.get_text(" ", strip=True))
    emails.update(email.lower() for email in EMAIL_RE.findall(text))
    for script in soup.select("script[type='application/ld+json']"):
        emails.update(_extract_emails_from_json_blob(script.string or ""))
    return sorted(emails)


def _extract_emails_from_json_blob(blob: str) -> set[str]:
    emails = set()
    if not blob.strip():
        return emails
    try:
        payload = json.loads(blob)
    except json.JSONDecodeError:
        payload = blob

    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str):
            for email in EMAIL_RE.findall(node):
                emails.add(email.lower())

    walk(payload)
    return emails


def detect_booking_signals(text: str) -> list[str]:
    lowered = unescape(text or "").lower()
    found = []
    for term in BOOKING_TERMS:
        if term in lowered:
            found.append(term)
    return found


def candidate_urls(base_url: str) -> list[str]:
    parsed = urlparse(base_url)
    if not parsed.scheme:
        base_url = f"https://{base_url}"
    base = base_url.rstrip("/")
    paths = ["", "/contact", "/contacto", "/about", "/turnos", "/reservas"]
    return [urljoin(base + "/", path.lstrip("/")) for path in paths]


def enrich_website(website_url: str, client: httpx.Client | None = None, timeout: float = 10.0) -> WebsiteEnrichmentResult:
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout, headers={"User-Agent": "TaloraOutreachBot/0.1"})
    close_client = client is None
    emails: list[str] = []
    signals: list[str] = []
    visited: list[str] = []
    notes: list[str] = []
    try:
        for url in candidate_urls(website_url):
            try:
                response = http_client.get(url)
                if response.status_code >= 400:
                    notes.append(f"http_{response.status_code}:{url}")
                    continue
            except httpx.HTTPError as exc:
                notes.append(f"fetch_error:{url}:{exc.__class__.__name__}")
                continue
            visited.append(str(response.url))
            html = response.text
            emails.extend(extract_emails_from_html(html))
            signals.extend(detect_booking_signals(html))
    finally:
        if close_client:
            http_client.close()
    deduped_emails = sorted({email for email in emails})
    deduped_signals = sorted({signal for signal in signals})
    return WebsiteEnrichmentResult(
        contact_email=deduped_emails[0] if deduped_emails else "",
        booking_signals=deduped_signals,
        notes="; ".join(notes),
        visited_urls=visited,
    )

from datetime import UTC, datetime

from talora_outreach.copywriting import heuristic_reply_classification
from talora_outreach.models import ReplyClass
from talora_outreach.utils import compute_followup_due, dedupe_key


def test_dedupe_key_uses_maps_url_when_available():
    one = dedupe_key("https://maps.google.com/?cid=123", "https://example.com", "Salón A")
    two = dedupe_key("https://maps.google.com/?cid=123", "https://other.com", "Otro")
    assert one == two


def test_dedupe_key_falls_back_to_domain_and_name():
    one = dedupe_key("", "https://example.com", "Salón A")
    two = dedupe_key("", "https://www.example.com/contact", "Salón A")
    assert one == two


def test_compute_followup_due_adds_hours():
    sent_at = datetime(2026, 3, 11, 12, 0, tzinfo=UTC)
    due = compute_followup_due(sent_at, 72)
    assert due.isoformat() == "2026-03-14T12:00:00+00:00"


def test_heuristic_reply_classification():
    assert heuristic_reply_classification("Estoy fuera de oficina") == ReplyClass.AUTO_REPLY
    assert heuristic_reply_classification("No gracias") == ReplyClass.NOT_INTERESTED
    assert heuristic_reply_classification("Me interesa, mandame info") == ReplyClass.INTERESTED
    assert heuristic_reply_classification("¿Cómo funciona?") == ReplyClass.OPERATIONAL

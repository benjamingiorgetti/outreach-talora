from datetime import datetime, timezone
import json
from pathlib import Path

from talora_outreach.clients.agentmail import extract_inbound_content
from talora_outreach.clients.calendar import GoogleCalendarClient
from talora_outreach.replies import ReplyService

FIXTURES = Path(__file__).parent / "fixtures"


def test_agentmail_inbound_payload_parses_official_shape():
    payload = {
        "message": {
            "id": "msg_123",
            "thread_id": "thr_123",
            "text": "Me interesa",
            "html": "<p>Me interesa</p>",
            "created_at": "2026-04-01T18:00:00Z",
        },
        "thread": {"id": "thr_123"},
    }
    content = extract_inbound_content(payload["message"])
    assert content["raw_text"] == "Me interesa"
    assert content["html"] == "<p>Me interesa</p>"


def test_agentmail_payload_without_text_uses_html_fallback():
    payload = {
        "message": {
            "message_id": "msg_124",
            "thread_id": "thr_123",
            "html": "<div>Me interesa</div>",
        }
    }
    content = extract_inbound_content(payload["message"])
    assert content["raw_text"] == "Me interesa"


def test_reply_service_flags_missing_content_for_manual_review():
    analysis = ReplyService(openai_client=None).analyze("")
    assert analysis.reason == "missing_message_text"
    assert analysis.needs_human_review is True


def test_calendar_insert_response_parses_missing_conference_link():
    event = {
        "id": "evt_1",
        "htmlLink": "https://calendar.google.com/event?eid=1",
        "start": {"dateTime": "2026-04-02T14:00:00Z"},
        "end": {"dateTime": "2026-04-02T14:30:00Z"},
        "extendedProperties": {"private": {"booking_attempt_token": "token-1"}},
    }
    result = GoogleCalendarClient._result_from_event(event)
    assert result.calendar_event_id == "evt_1"
    assert result.meeting_url is None
    assert result.booking_attempt_token == "token-1"


def test_calendar_busy_ranges_filter_slot_overlaps():
    start_at = datetime(2026, 4, 2, 14, 0, tzinfo=timezone.utc)
    end_at = datetime(2026, 4, 2, 14, 30, tzinfo=timezone.utc)
    busy = [("2026-04-02T14:15:00Z", "2026-04-02T15:00:00Z")]
    assert GoogleCalendarClient._is_busy(start_at, end_at, busy) is True


def test_realish_received_fixture_is_supported():
    payload = json.loads((FIXTURES / "agentmail_message_received_real.json").read_text())
    content = extract_inbound_content(payload["message"])
    assert content["raw_text"]


def test_realish_calendar_fixture_is_supported():
    payload = json.loads((FIXTURES / "google_calendar_event_insert_real.json").read_text())
    result = GoogleCalendarClient._result_from_event(payload)
    assert result.calendar_event_id

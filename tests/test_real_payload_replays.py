from __future__ import annotations

import json
from pathlib import Path

from talora_outreach.clients.calendar import GoogleCalendarClient
from talora_outreach.jobs.sanitize_fixture import sanitize_payload
from talora_outreach.models import LeadRecord, LeadStatus
from talora_outreach.utils import isoformat, utc_now
from talora_outreach.workflow import apply_webhook_event


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_real_received_fixture_replays_without_duplicate_side_effects(runtime):
    payload = _load("agentmail_message_received_real.json")
    thread_id = payload["message"]["thread_id"]
    lead = LeadRecord(
        lead_id="lead-real-1",
        created_at=isoformat(utc_now()),
        business_name="Salón Replay",
        contact_email="hola@salonreplay.example",
        thread_id=thread_id,
        status=LeadStatus.SENT,
    )
    runtime.sheets.append_leads([lead])
    apply_webhook_event(runtime, payload["type"], payload)
    apply_webhook_event(runtime, payload["type"], payload)
    updated = runtime.sheets.find_lead_by_id(lead.lead_id)
    assert updated.status == LeadStatus.BOOKING_PENDING
    assert len(runtime.sheets.list_messages()) == 1
    assert len(runtime.sheets.list_bookings()) == 1


def test_real_bounce_fixture_marks_terminal(runtime):
    payload = _load("agentmail_message_bounced_real.json")
    lead = LeadRecord(
        lead_id="lead-real-2",
        created_at=isoformat(utc_now()),
        business_name="Salón Replay",
        contact_email="hola@salonreplay.example",
        thread_id=payload["bounce"]["thread_id"],
        status=LeadStatus.SENT,
    )
    runtime.sheets.append_leads([lead])
    apply_webhook_event(runtime, payload["type"], payload)
    updated = runtime.sheets.find_lead_by_id(lead.lead_id)
    assert updated.status == LeadStatus.BOUNCED


def test_real_calendar_event_fixture_preserves_booking_token():
    payload = _load("google_calendar_event_insert_real.json")
    result = GoogleCalendarClient._result_from_event(payload)
    assert result.booking_attempt_token == "token_1e6da41a23"


def test_real_freebusy_fixture_yields_busy_overlap():
    payload = _load("google_calendar_freebusy_real.json")
    busy = [(slot["start"], slot["end"]) for slot in payload["calendars"]["calendar-id"]["busy"]]
    from datetime import datetime, timezone

    start_at = datetime(2026, 4, 2, 14, 0, tzinfo=timezone.utc)
    end_at = datetime(2026, 4, 2, 14, 30, tzinfo=timezone.utc)
    assert GoogleCalendarClient._is_busy(start_at, end_at, busy) is True


def test_sanitizer_is_deterministic_and_drops_secrets():
    payload = {
        "headers": {"svix-signature": "secret"},
        "message": {
            "message_id": "real-msg-id",
            "thread_id": "real-thread-id",
            "from": {"email": "someone@realdomain.com", "name": "Real Person"},
        },
    }
    sanitized = sanitize_payload(payload)
    assert "headers" not in sanitized
    assert sanitized["message"]["message_id"].startswith("msg_")
    assert sanitized["message"]["thread_id"].startswith("thr_")
    assert sanitized["message"]["from"]["email"].endswith("@example.test")
    assert sanitize_payload(payload)["message"]["message_id"] == sanitized["message"]["message_id"]

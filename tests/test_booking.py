import json

import pytest

from talora_outreach.models import BookingStatus, LeadRecord, LeadStatus, ThreadRecord
from talora_outreach.utils import isoformat, utc_now


def _sent_lead():
    return LeadRecord(
        lead_id="lead-1",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        contact_email="hola@salonprisma.example",
        thread_id="thread-1",
        status=LeadStatus.SENT,
    )


def test_propose_slots_creates_booking(runtime):
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    assert booking.status == BookingStatus.SLOTS_PROPOSED
    assert len(json.loads(booking.proposed_slots_json)) == 3
    assert booking.booking_attempt_token


def test_confirm_booking_marks_booked(runtime):
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    slot = json.loads(booking.proposed_slots_json)[0]["start_iso"]
    confirmed = runtime.booking_service.confirm_booking(
        lead,
        thread_id="thread-1",
        selected_slot_iso=slot,
        booking_attempt_token=booking.booking_attempt_token,
    )
    updated = runtime.sheets.find_lead_by_id(lead.lead_id)
    assert confirmed.status == BookingStatus.BOOKED
    assert updated.status == LeadStatus.BOOKED


def test_confirm_booking_rejects_invalid_slot(runtime):
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    with pytest.raises(RuntimeError):
        runtime.booking_service.confirm_booking(
            lead,
            thread_id="thread-1",
            selected_slot_iso="2026-04-09T15:00:00Z",
            booking_attempt_token=booking.booking_attempt_token,
        )
    updated = runtime.sheets.find_lead_by_id(lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW


def test_confirm_booking_is_idempotent_for_same_token(runtime):
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    slot = json.loads(booking.proposed_slots_json)[0]["start_iso"]
    first = runtime.booking_service.confirm_booking(
        lead,
        thread_id="thread-1",
        selected_slot_iso=slot,
        booking_attempt_token=booking.booking_attempt_token,
    )
    second = runtime.booking_service.confirm_booking(
        lead,
        thread_id="thread-1",
        selected_slot_iso=slot,
        booking_attempt_token=booking.booking_attempt_token,
    )
    assert first.calendar_event_id == second.calendar_event_id
    assert len(runtime.calendar.events) == 1


def test_propose_slots_respects_auto_reply_kill_switch(runtime):
    runtime.settings.auto_reply_enabled = False
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    assert booking.status == BookingStatus.SLOTS_PROPOSED
    assert runtime.agentmail.sent == []


def test_confirm_booking_respects_auto_booking_kill_switch(runtime):
    runtime.settings.auto_booking_enabled = False
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    slot = json.loads(booking.proposed_slots_json)[0]["start_iso"]
    confirmed = runtime.booking_service.confirm_booking(
        lead,
        thread_id="thread-1",
        selected_slot_iso=slot,
        booking_attempt_token=booking.booking_attempt_token,
    )
    updated = runtime.sheets.find_lead_by_id(lead.lead_id)
    assert confirmed.status == BookingStatus.MANUAL_REVIEW
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert len(runtime.calendar.events) == 0


def test_force_manual_review_bypasses_booking(runtime):
    runtime.settings.force_manual_review = True
    lead = _sent_lead()
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id=lead.lead_id))
    booking = runtime.booking_service.propose_slots(lead, thread_id="thread-1")
    assert booking.status == BookingStatus.MANUAL_REVIEW

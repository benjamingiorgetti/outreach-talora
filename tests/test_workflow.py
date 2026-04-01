from datetime import timedelta

from talora_outreach.clients.places import PlaceResult
from talora_outreach.models import BookingStatus, LeadRecord, LeadStatus, ReplyClass
from talora_outreach.replies import ReplyAnalysis
from talora_outreach.utils import isoformat, utc_now
from talora_outreach.workflow import apply_webhook_event, run_discovery, run_followups, run_send_queue


def test_run_discovery_inserts_only_results_with_website(runtime):
    runtime.places.results = {
        ("peluquería", "Palermo"): [
            PlaceResult(
                place_id="1",
                business_name="Salon Norte",
                formatted_address="Palermo",
                website_url="https://salonnorte.example",
                maps_url="https://maps.google.com/?cid=1",
                phone="1111",
                primary_type="hair_salon",
                query="peluquería",
                zone="Palermo",
            ),
            PlaceResult(
                place_id="2",
                business_name="Salon Sin Web",
                formatted_address="Palermo",
                website_url="",
                maps_url="https://maps.google.com/?cid=2",
                phone="2222",
                primary_type="hair_salon",
                query="peluquería",
                zone="Palermo",
            ),
        ]
    }
    inserted = run_discovery(runtime, keywords=["peluquería"], zones=["Palermo"], max_results_per_query=10)
    assert inserted == 1
    assert len(runtime.sheets.leads) == 1


def test_send_queue_respects_approval_and_sets_thread(runtime, sample_lead):
    runtime.sheets.append_leads([sample_lead])
    runtime.sheets.update_lead(sample_lead.lead_id, {"approve_send": "YES"})
    sent = run_send_queue(runtime, sleep_fn=lambda _: None, jitter_fn=lambda: 90)
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    thread = runtime.sheets.find_thread_by_id("thread-1")
    assert sent == 1
    assert updated.status == LeadStatus.SENT
    assert updated.thread_id == "thread-1"
    assert thread is not None
    assert thread.last_message_id == "msg-1"


def test_followup_sends_only_due_leads(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
                "sent_at": isoformat(utc_now() - timedelta(hours=73)),
                "followup_due_at": isoformat(utc_now() - timedelta(hours=1)),
            }
        )
    ])
    sent = run_followups(runtime)
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert sent == 1
    assert updated.status == LeadStatus.FOLLOWUP_SENT
    assert updated.followup_sent_at


def test_webhook_interested_reply_proposes_slots(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "inbound-1", "thread_id": "thread-1", "text": "Me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    booking = runtime.sheets.find_active_booking_by_thread("thread-1")
    assert updated.status == LeadStatus.BOOKING_PENDING
    assert updated.reply_class == ReplyClass.INTERESTED.value
    assert booking is not None
    assert booking.status == BookingStatus.SLOTS_PROPOSED
    assert booking.booking_attempt_token


def test_webhook_duplicate_does_not_duplicate_booking(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    payload = {
        "message": {"id": "dup-1", "thread_id": "thread-1", "text": "Me interesa"},
        "thread": {"thread_id": "thread-1"},
    }
    apply_webhook_event(runtime, "message.received", payload)
    apply_webhook_event(runtime, "message.received", payload)
    assert len(runtime.sheets.list_messages()) == 1
    assert len(runtime.sheets.list_bookings()) == 1


def test_webhook_manual_review_for_mid_confidence(runtime, sample_lead):
    runtime.reply_service.analyze = lambda message_text, proposed_slots=None: ReplyAnalysis(
        reply_class=ReplyClass.INTERESTED,
        confidence=0.8,
        reason="borderline",
        next_action="manual_review",
        normalized_text="interested",
        raw_text=message_text,
        needs_human_review=True,
    )
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "mid-1", "thread_id": "thread-1", "text": "Quizás me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert updated.needs_human_review == "YES"


def test_webhook_low_confidence_does_not_advance(runtime, sample_lead):
    runtime.reply_service.analyze = lambda message_text, proposed_slots=None: ReplyAnalysis(
        reply_class=ReplyClass.INTERESTED,
        confidence=0.7,
        reason="weak",
        next_action="no_advance",
        normalized_text="weak",
        raw_text=message_text,
    )
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "low-1", "thread_id": "thread-1", "text": "Puede ser"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.SENT
    assert updated.reply_confidence == "0.70"


def test_webhook_bounce_marks_terminal(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(runtime, "message.bounced", {"bounce": {"thread_id": "thread-1"}})
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.BOUNCED
    assert updated.last_event == "message.bounced"
    assert updated.booking_status == BookingStatus.FAILED.value


def test_webhook_missing_text_uses_html_fallback(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "html-1", "thread_id": "thread-1", "html": "<p>Me interesa</p>"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    message = runtime.sheets.find_message_by_id("html-1")
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert message is not None
    assert message.raw_text == "Me interesa"
    assert updated.status == LeadStatus.BOOKING_PENDING


def test_webhook_missing_text_and_html_forces_manual_review(runtime, sample_lead):
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "empty-1", "thread_id": "thread-1"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert updated.needs_human_review == "YES"


def test_webhook_force_manual_review_kill_switch(runtime, sample_lead):
    runtime.settings.force_manual_review = True
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "force-1", "thread_id": "thread-1", "text": "Me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert runtime.agentmail.sent == []


def test_webhook_auto_reply_disabled_prevents_slot_proposal(runtime, sample_lead):
    runtime.settings.auto_reply_enabled = False
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "no-auto-reply", "thread_id": "thread-1", "text": "Me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert runtime.agentmail.sent == []


def test_webhook_exact_slot_match_respects_auto_booking_kill_switch(runtime, sample_lead):
    runtime.settings.auto_booking_enabled = False
    runtime.sheets.append_leads([
        LeadRecord.from_sheet_dict(
            {
                **sample_lead.to_sheet_dict(),
                "status": LeadStatus.SENT.value,
                "thread_id": "thread-1",
            }
        )
    ])
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "interest-1", "thread_id": "thread-1", "text": "Me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    booking = runtime.sheets.find_active_booking_by_thread("thread-1")
    slot = booking.proposed_slots()[0]["start_iso"]
    apply_webhook_event(
        runtime,
        "message.received",
        {
            "message": {"id": "confirm-1", "thread_id": "thread-1", "text": slot},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.MANUAL_REVIEW
    assert len(runtime.calendar.events) == 0

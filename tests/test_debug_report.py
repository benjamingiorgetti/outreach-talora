from __future__ import annotations

import sys

from talora_outreach.debug_report import api_debug_report, cli_debug_report
from talora_outreach.jobs import debug_report as debug_report_job
from talora_outreach.jobs.demo_scenario import run_demo_scenario
from talora_outreach.models import BookingRecord, BookingStatus, LeadRecord, LeadStatus, ThreadRecord
from talora_outreach.utils import isoformat, utc_now


def test_debug_report_for_booked_lead(runtime):
    from talora_outreach.workflow import apply_webhook_event

    lead = LeadRecord(
        lead_id="lead-1",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        contact_email="hola@salonprisma.example",
        thread_id="thread-1",
        status=LeadStatus.SENT,
    )
    runtime.sheets.append_leads([lead])
    apply_webhook_event(runtime, "message.received", {"message": {"id": "m1", "thread_id": "thread-1", "text": "Me interesa"}, "thread": {"thread_id": "thread-1"}})
    booking = runtime.sheets.find_active_booking_by_thread("thread-1")
    slot = booking.proposed_slots()[0]["start_iso"]
    apply_webhook_event(runtime, "message.received", {"message": {"id": "m2", "thread_id": "thread-1", "text": slot}, "thread": {"thread_id": "thread-1"}})
    report = api_debug_report(runtime.sheets.build_debug_snapshot("lead-1"))
    assert report["lead_status"] == "booked"
    assert report["thread_status"] == "booked"
    assert report["calendar_event_id"].startswith("evt-")
    assert report["dedupe_key_last"] == "m2"


def test_debug_report_for_manual_review_lead(runtime):
    lead = LeadRecord(
        lead_id="lead-2",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        contact_email="hola@salonprisma.example",
        thread_id="thread-2",
        status=LeadStatus.MANUAL_REVIEW,
        needs_human_review="YES",
    )
    runtime.sheets.append_leads([lead])
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-2", lead_id="lead-2", thread_state="manual_review"))
    runtime.sheets.upsert_booking(
        BookingRecord(
            booking_id="booking-2",
            lead_id="lead-2",
            thread_id="thread-2",
            status=BookingStatus.MANUAL_REVIEW,
            last_error="ambiguous_slot_confirmation",
        )
    )
    report = api_debug_report(runtime.sheets.build_debug_snapshot("lead-2"))
    assert report["manual_review_reason"] == "ambiguous_slot_confirmation"


def test_debug_report_for_lead_without_booking(runtime):
    lead = LeadRecord(
        lead_id="lead-3",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        contact_email="hola@salonprisma.example",
        status=LeadStatus.SENT,
    )
    runtime.sheets.append_leads([lead])
    report = api_debug_report(runtime.sheets.build_debug_snapshot("lead-3"))
    assert report["proposed_slots"] == []
    assert report["selected_slot"] == ""


def test_cli_debug_report_contains_required_fields():
    demo = run_demo_scenario()
    snapshot = {
        "lead": demo["snapshot"]["lead"],
        "thread": demo["snapshot"]["thread"],
        "booking": demo["snapshot"]["booking"],
        "latest_message": demo["messages"][-1],
        "manual_review_reason": "",
        "kill_switches": {
            "auto_reply_enabled": True,
            "auto_booking_enabled": True,
            "force_manual_review": False,
        },
    }
    output = cli_debug_report(snapshot)
    assert "Lead status:" in output
    assert "Booking token:" in output
    assert "Kill switches:" in output


def test_debug_report_job_prints_snapshot(monkeypatch, capsys, runtime):
    lead = LeadRecord(
        lead_id="lead-9",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        contact_email="hola@salonprisma.example",
        status=LeadStatus.SENT,
    )
    runtime.sheets.append_leads([lead])
    monkeypatch.setattr(debug_report_job, "build_runtime", lambda settings: runtime)
    monkeypatch.setattr(debug_report_job, "Settings", type("StubSettings", (), {"from_env": staticmethod(lambda: object())}))
    monkeypatch.setattr(sys, "argv", ["debug_report", "--lead-id", "lead-9"])
    debug_report_job.main()
    output = capsys.readouterr().out
    assert "Lead: lead-9" in output

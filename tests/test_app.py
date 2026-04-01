import json

from fastapi.testclient import TestClient

from talora_outreach.app import create_app
from talora_outreach.models import LeadRecord, LeadStatus, ThreadRecord
from talora_outreach.utils import isoformat, utc_now


def test_health(runtime):
    app = create_app(runtime)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "places_configured": True,
        "agentmail_configured": True,
        "webhook_configured": True,
    }


def test_webhook_updates_lead(runtime):
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                thread_id="thread-1",
                status=LeadStatus.SENT,
            )
        ]
    )
    runtime.webhook_verifier.payload = {"type": "message.bounced", "bounce": {"thread_id": "thread-1"}}
    app = create_app(runtime)
    client = TestClient(app)
    response = client.post("/webhooks/agentmail", content=b"{}", headers={"svix-id": "1", "svix-timestamp": "1", "svix-signature": "sig"})
    assert response.status_code == 200
    updated = runtime.sheets.find_lead_by_id("lead-1")
    assert updated.status == LeadStatus.BOUNCED


def test_internal_propose_slots(runtime):
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                contact_email="hola@salonprisma.example",
                thread_id="thread-1",
                status=LeadStatus.SENT,
            )
        ]
    )
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id="lead-1"))
    app = create_app(runtime)
    client = TestClient(app)
    response = client.post("/internal/bookings/propose-slots", json={"lead_id": "lead-1"})
    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "slots_proposed"


def test_internal_confirm_booking(runtime):
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                contact_email="hola@salonprisma.example",
                thread_id="thread-1",
                status=LeadStatus.SENT,
            )
        ]
    )
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id="lead-1"))
    booking = runtime.booking_service.propose_slots(runtime.sheets.find_lead_by_id("lead-1"), thread_id="thread-1")
    slot = json.loads(booking.proposed_slots_json)[0]["start_iso"]
    app = create_app(runtime)
    client = TestClient(app)
    response = client.post(
        "/internal/bookings/confirm",
        json={
            "thread_id": "thread-1",
            "selected_slot_iso": slot,
            "booking_attempt_token": booking.booking_attempt_token,
        },
    )
    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "booked"


def test_internal_lead_snapshot(runtime):
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                contact_email="hola@salonprisma.example",
                thread_id="thread-1",
                status=LeadStatus.SENT,
            )
        ]
    )
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id="lead-1"))
    runtime.booking_service.propose_slots(runtime.sheets.find_lead_by_id("lead-1"), thread_id="thread-1")
    app = create_app(runtime)
    client = TestClient(app)
    response = client.get("/internal/leads/lead-1")
    assert response.status_code == 200
    body = response.json()
    assert body["lead"]["lead_id"] == "lead-1"
    assert body["thread"]["thread_id"] == "thread-1"
    assert body["booking"]["lead_id"] == "lead-1"


def test_internal_debug_lead_snapshot(runtime):
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                contact_email="hola@salonprisma.example",
                thread_id="thread-1",
                status=LeadStatus.SENT,
                reply_class="interesado",
                reply_confidence="0.90",
            )
        ]
    )
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id="lead-1", thread_state="received"))
    app = create_app(runtime)
    client = TestClient(app)
    response = client.get("/internal/debug/leads/lead-1")
    assert response.status_code == 200
    body = response.json()
    assert body["lead_id"] == "lead-1"
    assert body["lead_status"] == "sent"
    assert "kill_switches" in body


def test_internal_confirm_booking_respects_kill_switch(runtime):
    runtime.settings.auto_booking_enabled = False
    runtime.sheets.append_leads(
        [
            LeadRecord(
                lead_id="lead-1",
                created_at=isoformat(utc_now()),
                business_name="Salon Prisma",
                contact_email="hola@salonprisma.example",
                thread_id="thread-1",
                status=LeadStatus.SENT,
            )
        ]
    )
    runtime.sheets.upsert_thread(ThreadRecord(thread_id="thread-1", lead_id="lead-1"))
    booking = runtime.booking_service.propose_slots(runtime.sheets.find_lead_by_id("lead-1"), thread_id="thread-1")
    slot = json.loads(booking.proposed_slots_json)[0]["start_iso"]
    app = create_app(runtime)
    client = TestClient(app)
    response = client.post(
        "/internal/bookings/confirm",
        json={
            "thread_id": "thread-1",
            "selected_slot_iso": slot,
            "booking_attempt_token": booking.booking_attempt_token,
        },
    )
    assert response.status_code == 200
    assert response.json()["booking"]["status"] == "manual_review"

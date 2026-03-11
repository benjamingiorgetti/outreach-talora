from datetime import timedelta

from talora_outreach.clients.places import PlaceResult
from talora_outreach.models import LeadRecord, LeadStatus, ReplyClass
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
    assert sent == 1
    assert updated.status == LeadStatus.SENT
    assert updated.thread_id == "thread-1"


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


def test_webhook_reply_cuts_followup(runtime, sample_lead):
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
            "message": {"thread_id": "thread-1", "text": "Me interesa"},
            "thread": {"thread_id": "thread-1"},
        },
    )
    updated = runtime.sheets.find_lead_by_id(sample_lead.lead_id)
    assert updated.status == LeadStatus.REPLIED_INTERESTED
    assert updated.reply_class == ReplyClass.INTERESTED.value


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

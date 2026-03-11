from __future__ import annotations

import pytest

from talora_outreach.config import Settings
from talora_outreach.copywriting import CopyService
from talora_outreach.models import DEFAULT_SETTINGS, LeadRecord, LeadStatus
from talora_outreach.utils import isoformat, utc_now


class FakeSheets:
    def __init__(self):
        self.leads: dict[str, LeadRecord] = {}
        self.logs: list[tuple[str, str, object]] = []
        self.searches: list[tuple] = []
        self.settings = dict(DEFAULT_SETTINGS)
        self.schema_ready = False

    def ensure_schema(self):
        self.schema_ready = True

    def list_leads(self):
        return list(self.leads.values())

    def append_leads(self, leads):
        for lead in leads:
            self.leads[lead.lead_id] = lead

    def update_lead(self, lead_id, updates):
        lead = self.leads[lead_id]
        data = lead.to_sheet_dict()
        data.update(updates)
        self.leads[lead_id] = LeadRecord.from_sheet_dict(data)

    def find_lead_by_thread(self, thread_id):
        for lead in self.leads.values():
            if lead.thread_id == thread_id:
                return lead
        return None

    def find_lead_by_id(self, lead_id):
        return self.leads.get(lead_id)

    def count_sent_today(self, date_prefix):
        return sum(1 for lead in self.leads.values() if lead.sent_at.startswith(date_prefix))

    def get_settings(self):
        return self.settings

    def append_search_log(self, *args):
        self.searches.append(args)

    def append_log(self, level, event, details):
        self.logs.append((level, event, details))


class FakePlaces:
    def __init__(self, results=None):
        self.results = results or {}

    def search_text(self, keyword, zone, max_results=10):
        return self.results.get((keyword, zone), [])


class FakeAgentMail:
    def __init__(self):
        self.sent = []
        self.labels = set()

    def ensure_label(self, name):
        self.labels.add(name)

    def send_initial(self, to, subject, text, from_name, labels=None, client_id=None):
        self.sent.append((to, subject, text, from_name, labels, client_id))
        return type("SendResult", (), {"message_id": "msg-1", "thread_id": "thread-1"})()

    def reply_to_thread(self, thread_id, text, from_name, labels=None):
        self.sent.append((thread_id, text, from_name, labels))
        return type("SendResult", (), {"message_id": "msg-2", "thread_id": thread_id})()


class FakeVerifier:
    def __init__(self, payload):
        self.payload = payload

    def verify(self, body, headers):
        return self.payload


class Runtime:
    def __init__(self):
        self.settings = Settings(
            google_places_api_key="test",
            google_sheets_spreadsheet_id="sheet-id",
            google_service_account_json="{}",
            agentmail_api_key="agentmail",
            agentmail_inbox_id="inbox",
            agentmail_webhook_secret="whsec_test",
        )
        self.sheets = FakeSheets()
        self.places = FakePlaces()
        self.agentmail = FakeAgentMail()
        self.copy_service = CopyService(openai_client=None)
        self.webhook_verifier = FakeVerifier({"type": "message.sent", "send": {"thread_id": "thread-1"}})


@pytest.fixture
def runtime():
    return Runtime()


@pytest.fixture
def sample_lead():
    return LeadRecord(
        lead_id="lead-1",
        created_at=isoformat(utc_now()),
        business_name="Salón Prisma",
        zone="Palermo",
        maps_url="https://maps.google.com/?cid=123",
        website_url="https://salonprisma.example",
        contact_email="hola@salonprisma.example",
        booking_signals=["turnos", "whatsapp"],
        status=LeadStatus.PENDING_REVIEW,
        subject_initial="Salón Prisma: menos tiempo operativo en WhatsApp",
        body_initial="Hola desde Talora",
        body_followup_1="Vuelvo sobre esto",
    )

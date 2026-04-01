from __future__ import annotations

from types import SimpleNamespace

import pytest

from talora_outreach.booking import BookingService
from talora_outreach.clients.calendar import CalendarCreateResult, SlotOption
from talora_outreach.config import Settings
from talora_outreach.copywriting import CopyService
from talora_outreach.models import BookingRecord, DEFAULT_SETTINGS, LeadRecord, LeadStatus, MessageRecord, ThreadRecord
from talora_outreach.replies import ReplyService
from talora_outreach.utils import isoformat, utc_now


class FakeSheets:
    def __init__(self):
        self.leads: dict[str, LeadRecord] = {}
        self.threads: dict[str, ThreadRecord] = {}
        self.messages: dict[str, MessageRecord] = {}
        self.bookings: dict[str, BookingRecord] = {}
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

    def list_threads(self):
        return list(self.threads.values())

    def find_thread_by_id(self, thread_id):
        return self.threads.get(thread_id)

    def upsert_thread(self, thread):
        self.threads[thread.thread_id] = thread

    def list_messages(self):
        return list(self.messages.values())

    def append_message(self, message):
        self.messages[message.dedupe_key] = message

    def message_already_processed(self, dedupe_key):
        return dedupe_key in self.messages

    def find_message_by_id(self, message_id):
        for message in self.messages.values():
            if message.message_id == message_id:
                return message
        return None

    def list_bookings(self):
        return list(self.bookings.values())

    def find_booking_by_id(self, booking_id):
        return self.bookings.get(booking_id)

    def find_active_booking_by_thread(self, thread_id):
        matches = [booking for booking in self.bookings.values() if booking.thread_id == thread_id]
        return matches[-1] if matches else None

    def find_booking_by_attempt_token(self, booking_attempt_token):
        for booking in self.bookings.values():
            if booking.booking_attempt_token == booking_attempt_token:
                return booking
        return None

    def upsert_booking(self, booking):
        self.bookings[booking.booking_id] = booking

    def get_lead_snapshot(self, lead_id):
        lead = self.find_lead_by_id(lead_id)
        thread = self.find_thread_by_id(lead.thread_id) if lead and lead.thread_id else None
        booking = self.find_active_booking_by_thread(lead.thread_id) if lead and lead.thread_id else None
        return {
            "lead": lead.to_sheet_dict() if lead else None,
            "thread": thread.to_sheet_dict() if thread else None,
            "booking": booking.to_sheet_dict() if booking else None,
        }

    def build_debug_snapshot(self, lead_id):
        lead = self.find_lead_by_id(lead_id)
        if lead is None:
            return None
        thread = self.find_thread_by_id(lead.thread_id) if lead.thread_id else None
        booking = self.find_active_booking_by_thread(lead.thread_id) if lead.thread_id else None
        latest_message = None
        thread_messages = [message for message in self.messages.values() if message.thread_id == lead.thread_id]
        if thread_messages:
            latest_message = max(thread_messages, key=lambda message: (message.processed_at, message.received_at, message.message_id))
        reason = booking.last_error if booking else ""
        for level, event, details in reversed(self.logs):
            if event == "reply.manual_review" and isinstance(details, dict) and details.get("lead_id") == lead.lead_id:
                reason = str(details.get("reason", reason))
                break
        return {
            "lead": lead.to_sheet_dict(),
            "thread": thread.to_sheet_dict() if thread else None,
            "booking": booking.to_sheet_dict() if booking else None,
            "latest_message": latest_message.to_sheet_dict() if latest_message else None,
            "manual_review_reason": reason,
            "kill_switches": {
                "auto_reply_enabled": self.settings.get("auto_reply_enabled", "true").lower() == "true",
                "auto_booking_enabled": self.settings.get("auto_booking_enabled", "true").lower() == "true",
                "force_manual_review": self.settings.get("force_manual_review", "false").lower() == "true",
            },
        }


class FakePlaces:
    def __init__(self, results=None):
        self.results = results or {}

    def search_text(self, keyword, zone, max_results=10):
        return self.results.get((keyword, zone), [])


class FakeAgentMail:
    def __init__(self):
        self.sent = []
        self.labels = set()
        self._counter = 0

    def ensure_label(self, name):
        self.labels.add(name)

    def send_initial(self, to, subject, text, from_name, labels=None, client_id=None):
        self._counter += 1
        self.sent.append(("initial", to, subject, text, from_name, labels, client_id))
        return SimpleNamespace(message_id=f"msg-{self._counter}", thread_id="thread-1")

    def reply_to_thread(self, thread_id, text, from_name, labels=None):
        self._counter += 1
        self.sent.append(("reply", thread_id, text, from_name, labels))
        return SimpleNamespace(message_id=f"msg-{self._counter}", thread_id=thread_id)


class FakeCalendar:
    def __init__(self):
        self.slots = [
            SlotOption(
                start_iso="2026-04-02T14:00:00Z",
                end_iso="2026-04-02T14:30:00Z",
                timezone="America/Argentina/Buenos_Aires",
                display_label="Thursday 02/04 11:00",
            ),
            SlotOption(
                start_iso="2026-04-02T15:00:00Z",
                end_iso="2026-04-02T15:30:00Z",
                timezone="America/Argentina/Buenos_Aires",
                display_label="Thursday 02/04 12:00",
            ),
            SlotOption(
                start_iso="2026-04-03T14:00:00Z",
                end_iso="2026-04-03T14:30:00Z",
                timezone="America/Argentina/Buenos_Aires",
                display_label="Friday 03/04 11:00",
            ),
        ]
        self.events: dict[str, CalendarCreateResult] = {}

    def find_available_slots(self, **kwargs):
        return list(self.slots[: kwargs.get("count", 3)])

    def create_event(self, request):
        if request.booking_attempt_token in self.events:
            return self.events[request.booking_attempt_token]
        result = CalendarCreateResult(
            calendar_event_id=f"evt-{len(self.events) + 1}",
            html_link="https://calendar.example/event",
            meeting_url="https://meet.example/room",
            start_iso=request.selected_slot_iso,
            end_iso="2026-04-02T14:30:00Z",
            booking_attempt_token=request.booking_attempt_token,
        )
        self.events[request.booking_attempt_token] = result
        return result

    def get_event_by_booking_token(self, booking_attempt_token):
        return self.events.get(booking_attempt_token)

    def cancel_event(self, calendar_event_id):
        return None

    @staticmethod
    def slot_to_dict(slot):
        return {
            "start_iso": slot.start_iso,
            "end_iso": slot.end_iso,
            "timezone": slot.timezone,
            "display_label": slot.display_label,
        }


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
            google_calendar_id="calendar-id",
            auto_reply_enabled=True,
            auto_booking_enabled=True,
            force_manual_review=False,
        )
        self.sheets = FakeSheets()
        self.places = FakePlaces()
        self.agentmail = FakeAgentMail()
        self.calendar = FakeCalendar()
        self.copy_service = CopyService(openai_client=None)
        self.reply_service = ReplyService(openai_client=None)
        self.booking_service = BookingService(
            sheets=self.sheets,
            settings=self.settings,
            calendar=self.calendar,
            agentmail=self.agentmail,
        )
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

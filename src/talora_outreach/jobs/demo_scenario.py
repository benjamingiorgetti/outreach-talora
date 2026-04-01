from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from types import SimpleNamespace

from talora_outreach.booking import BookingService
from talora_outreach.config import Settings
from talora_outreach.copywriting import CopyService
from talora_outreach.models import BookingRecord, DEFAULT_SETTINGS, LeadRecord, LeadStatus, MessageRecord, ThreadRecord
from talora_outreach.replies import ReplyService
from talora_outreach.utils import isoformat, utc_now
from talora_outreach.workflow import apply_webhook_event, run_send_queue


class DemoSheets:
    def __init__(self):
        self.leads: dict[str, LeadRecord] = {}
        self.threads: dict[str, ThreadRecord] = {}
        self.messages: dict[str, MessageRecord] = {}
        self.bookings: dict[str, BookingRecord] = {}
        self.settings = dict(DEFAULT_SETTINGS)
        self.logs: list[tuple[str, str, object]] = []

    def ensure_schema(self):
        return None

    def list_leads(self):
        return list(self.leads.values())

    def append_leads(self, leads):
        for lead in leads:
            self.leads[lead.lead_id] = lead

    def update_lead(self, lead_id, updates):
        current = self.leads[lead_id]
        data = current.to_sheet_dict()
        data.update(updates)
        self.leads[lead_id] = LeadRecord.from_sheet_dict(data)

    def find_lead_by_id(self, lead_id):
        return self.leads.get(lead_id)

    def find_lead_by_thread(self, thread_id):
        for lead in self.leads.values():
            if lead.thread_id == thread_id:
                return lead
        return None

    def count_sent_today(self, date_prefix):
        return sum(1 for lead in self.leads.values() if lead.sent_at.startswith(date_prefix))

    def get_settings(self):
        return self.settings

    def append_search_log(self, *args):
        return None

    def append_log(self, level, event, details):
        self.logs.append((level, event, details))

    def find_thread_by_id(self, thread_id):
        return self.threads.get(thread_id)

    def upsert_thread(self, thread):
        self.threads[thread.thread_id] = thread

    def append_message(self, message):
        self.messages[message.dedupe_key] = message

    def message_already_processed(self, dedupe_key):
        return dedupe_key in self.messages

    def find_message_by_id(self, message_id):
        for message in self.messages.values():
            if message.message_id == message_id:
                return message
        return None

    def list_messages(self):
        return list(self.messages.values())

    def upsert_booking(self, booking):
        self.bookings[booking.booking_id] = booking

    def list_bookings(self):
        return list(self.bookings.values())

    def find_active_booking_by_thread(self, thread_id):
        matches = [booking for booking in self.bookings.values() if booking.thread_id == thread_id]
        return matches[-1] if matches else None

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
                "auto_reply_enabled": True,
                "auto_booking_enabled": True,
                "force_manual_review": False,
            },
        }


class DemoAgentMail:
    def __init__(self):
        self.sent = []
        self._counter = 0

    def ensure_label(self, name):
        return None

    def send_initial(self, to, subject, text, from_name, labels=None, client_id=None):
        self._counter += 1
        self.sent.append({"kind": "initial", "to": to, "subject": subject, "text": text})
        return SimpleNamespace(message_id=f"msg-{self._counter}", thread_id="thread-1")

    def reply_to_thread(self, thread_id, text, from_name, labels=None):
        self._counter += 1
        self.sent.append({"kind": "reply", "thread_id": thread_id, "text": text})
        return SimpleNamespace(message_id=f"msg-{self._counter}", thread_id=thread_id)


class DemoCalendar:
    def __init__(self):
        self.events = {}
        self.slots = [
            {
                "start_iso": "2026-04-02T14:00:00Z",
                "end_iso": "2026-04-02T14:30:00Z",
                "timezone": "America/Argentina/Buenos_Aires",
                "display_label": "Thursday 02/04 11:00",
            },
            {
                "start_iso": "2026-04-02T15:00:00Z",
                "end_iso": "2026-04-02T15:30:00Z",
                "timezone": "America/Argentina/Buenos_Aires",
                "display_label": "Thursday 02/04 12:00",
            },
            {
                "start_iso": "2026-04-03T14:00:00Z",
                "end_iso": "2026-04-03T14:30:00Z",
                "timezone": "America/Argentina/Buenos_Aires",
                "display_label": "Friday 03/04 11:00",
            },
        ]

    def find_available_slots(self, **kwargs):
        count = kwargs.get("count", 3)
        return [SimpleNamespace(**slot) for slot in self.slots[:count]]

    def create_event(self, request):
        if request.booking_attempt_token not in self.events:
            self.events[request.booking_attempt_token] = {
                "calendar_event_id": f"evt-{len(self.events) + 1}",
                "html_link": "https://calendar.example/event",
                "meeting_url": "https://meet.example/room",
                "start_iso": request.selected_slot_iso,
                "end_iso": "2026-04-02T14:30:00Z",
                "booking_attempt_token": request.booking_attempt_token,
            }
        return SimpleNamespace(**self.events[request.booking_attempt_token])

    def get_event_by_booking_token(self, booking_attempt_token):
        event = self.events.get(booking_attempt_token)
        return SimpleNamespace(**event) if event else None

    def cancel_event(self, calendar_event_id):
        return None

    @staticmethod
    def slot_to_dict(slot):
        return dict(asdict(slot) if hasattr(slot, "__dataclass_fields__") else slot.__dict__)


class DemoRuntime:
    def __init__(self):
        self.settings = Settings(
            google_places_api_key="demo",
            google_sheets_spreadsheet_id="demo-sheet",
            google_service_account_json="{}",
            agentmail_api_key="demo",
            agentmail_inbox_id="demo",
            agentmail_webhook_secret="demo",
            google_calendar_id="demo-calendar",
        )
        self.sheets = DemoSheets()
        self.agentmail = DemoAgentMail()
        self.calendar = DemoCalendar()
        self.places = None
        self.copy_service = CopyService(openai_client=None)
        self.reply_service = ReplyService(openai_client=None)
        self.booking_service = BookingService(self.sheets, self.settings, calendar=self.calendar, agentmail=self.agentmail)


def run_demo_scenario() -> dict[str, object]:
    runtime = DemoRuntime()
    lead = LeadRecord(
        lead_id="demo-lead-1",
        created_at=isoformat(utc_now()),
        business_name="Salón Demo",
        contact_email="hola@salondemo.example",
        status=LeadStatus.PENDING_REVIEW,
        subject_initial="Demo outreach",
        body_initial="Hola, demo inicial",
        body_followup_1="Demo followup",
        approve_send="YES",
    )
    runtime.sheets.append_leads([lead])
    run_send_queue(runtime, sleep_fn=lambda _: None, jitter_fn=lambda: 0)
    apply_webhook_event(
        runtime,
        "message.received",
        {"message": {"id": "inbound-1", "thread_id": "thread-1", "text": "Me interesa"}, "thread": {"thread_id": "thread-1"}},
    )
    booking = runtime.sheets.find_active_booking_by_thread("thread-1")
    selected_slot_iso = booking.proposed_slots()[0]["start_iso"]
    apply_webhook_event(
        runtime,
        "message.received",
        {"message": {"id": "inbound-2", "thread_id": "thread-1", "text": selected_slot_iso}, "thread": {"thread_id": "thread-1"}},
    )
    return {
        "snapshot": runtime.sheets.get_lead_snapshot("demo-lead-1"),
        "messages": [message.to_sheet_dict() for message in runtime.sheets.list_messages()],
        "bookings": [booking.to_sheet_dict() for booking in runtime.sheets.list_bookings()],
        "outbound_messages": runtime.agentmail.sent,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a fully local seeded demo for the booking-aware outreach flow")
    parser.add_argument("--json", action="store_true", help="Print the full result as JSON")
    args = parser.parse_args()

    result = run_demo_scenario()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print("Lead status:", result["snapshot"]["lead"]["status"])
    print("Booking status:", result["snapshot"]["booking"]["status"])
    print("Calendar event:", result["snapshot"]["booking"]["calendar_event_id"])
    print("Outbound messages:", len(result["outbound_messages"]))


if __name__ == "__main__":
    main()

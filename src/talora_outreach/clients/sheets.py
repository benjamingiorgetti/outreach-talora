from __future__ import annotations

import json
from typing import Any

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from talora_outreach.models import (
    BOOKING_COLUMNS,
    DEFAULT_SETTINGS,
    LEAD_COLUMNS,
    LOGS_COLUMNS,
    MESSAGE_COLUMNS,
    SEARCHES_COLUMNS,
    SETTINGS_COLUMNS,
    THREAD_COLUMNS,
    BookingRecord,
    TEMPLATES_COLUMNS,
    LeadRecord,
    MessageRecord,
    ThreadRecord,
)

SHEET_HEADERS = {
    "Leads": LEAD_COLUMNS,
    "Searches": SEARCHES_COLUMNS,
    "Templates": TEMPLATES_COLUMNS,
    "Logs": LOGS_COLUMNS,
    "Settings": SETTINGS_COLUMNS,
    "Threads": THREAD_COLUMNS,
    "Messages": MESSAGE_COLUMNS,
    "Bookings": BOOKING_COLUMNS,
}


class GoogleSheetsClient:
    def __init__(self, spreadsheet_id: str, service_account_info: dict[str, Any], service=None):
        if not spreadsheet_id:
            raise RuntimeError("GOOGLE_SHEETS_SPREADSHEET_ID is required")
        self.spreadsheet_id = spreadsheet_id
        self.service = service or self._build_service(service_account_info)

    @staticmethod
    def _build_service(service_account_info: dict[str, Any]):
        credentials = Credentials.from_service_account_info(
            service_account_info,
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        return build("sheets", "v4", credentials=credentials, cache_discovery=False)

    def ensure_schema(self) -> None:
        existing = self._existing_sheet_names()
        missing = [sheet for sheet in SHEET_HEADERS if sheet not in existing]
        if missing:
            body = {"requests": [{"addSheet": {"properties": {"title": name}}} for name in missing]}
            self.service.spreadsheets().batchUpdate(spreadsheetId=self.spreadsheet_id, body=body).execute()
        for sheet_name, headers in SHEET_HEADERS.items():
            values = self._get_values(f"{sheet_name}!1:2")
            current_header = values[0] if values else []
            if current_header != headers:
                self._update_values(f"{sheet_name}!1:1", [headers])
        settings_rows = self._get_values("Settings!A:B")
        if len(settings_rows) <= 1:
            rows = [[key, value] for key, value in DEFAULT_SETTINGS.items()]
            self._update_values("Settings!A2:B", rows)

    def list_leads(self) -> list[LeadRecord]:
        rows = self.read_rows("Leads")
        return [LeadRecord.from_sheet_dict(row) for row in rows if row.get("lead_id")]

    def read_rows(self, sheet_name: str) -> list[dict[str, str]]:
        values = self._get_values(self._sheet_range(sheet_name))
        if not values:
            return []
        headers = values[0]
        rows = []
        for row in values[1:]:
            if not any(cell.strip() for cell in row if isinstance(cell, str)):
                continue
            rows.append({header: row[index] if index < len(row) else "" for index, header in enumerate(headers)})
        return rows

    def append_leads(self, leads: list[LeadRecord]) -> None:
        if not leads:
            return
        rows = [[lead.to_sheet_dict()[column] for column in LEAD_COLUMNS] for lead in leads]
        self._append_values(self._sheet_range("Leads"), rows)

    def update_lead(self, lead_id: str, updates: dict[str, str]) -> None:
        row_index, current = self._find_row("Leads", "lead_id", lead_id)
        if row_index is None or current is None:
            raise KeyError(f"Lead not found: {lead_id}")
        merged = {**current, **updates}
        row = [merged.get(column, "") for column in LEAD_COLUMNS]
        self._update_values(self._row_range("Leads", row_index), [row])

    def find_lead_by_thread(self, thread_id: str) -> LeadRecord | None:
        _, row = self._find_row("Leads", "thread_id", thread_id)
        return LeadRecord.from_sheet_dict(row) if row else None

    def find_lead_by_id(self, lead_id: str) -> LeadRecord | None:
        _, row = self._find_row("Leads", "lead_id", lead_id)
        return LeadRecord.from_sheet_dict(row) if row else None

    def count_sent_today(self, date_prefix: str) -> int:
        return sum(1 for lead in self.list_leads() if lead.sent_at.startswith(date_prefix))

    def get_settings(self) -> dict[str, str]:
        data = self._get_values("Settings!A:B")
        settings = {}
        for row in data[1:]:
            if row and row[0]:
                settings[row[0]] = row[1] if len(row) > 1 else ""
        return settings

    def append_search_log(self, executed_at: str, keyword: str, zone: str, query: str, result_count: int, inserted_count: int) -> None:
        self._append_values("Searches!A:F", [[executed_at, keyword, zone, query, str(result_count), str(inserted_count)]])

    def append_log(self, level: str, event: str, details: dict[str, Any] | str) -> None:
        detail_string = details if isinstance(details, str) else json.dumps(details, ensure_ascii=False)
        self._append_values("Logs!A:D", [[self._now_iso(), level, event, detail_string]])

    def list_threads(self) -> list[ThreadRecord]:
        return [ThreadRecord.from_sheet_dict(row) for row in self.read_rows("Threads") if row.get("thread_id")]

    def find_thread_by_id(self, thread_id: str) -> ThreadRecord | None:
        _, row = self._find_row("Threads", "thread_id", thread_id)
        return ThreadRecord.from_sheet_dict(row) if row else None

    def upsert_thread(self, thread: ThreadRecord) -> None:
        row_index, current = self._find_row("Threads", "thread_id", thread.thread_id)
        if row_index is None or current is None:
            row = [thread.to_sheet_dict()[column] for column in THREAD_COLUMNS]
            self._append_values(self._sheet_range("Threads"), [row])
            return
        merged = {**current, **thread.to_sheet_dict()}
        row = [merged.get(column, "") for column in THREAD_COLUMNS]
        self._update_values(self._row_range("Threads", row_index), [row])

    def list_messages(self) -> list[MessageRecord]:
        return [MessageRecord.from_sheet_dict(row) for row in self.read_rows("Messages") if row.get("message_id")]

    def append_message(self, message: MessageRecord) -> None:
        row = [message.to_sheet_dict()[column] for column in MESSAGE_COLUMNS]
        self._append_values(self._sheet_range("Messages"), [row])

    def message_already_processed(self, dedupe_key: str) -> bool:
        if not dedupe_key:
            return False
        _, row = self._find_row("Messages", "dedupe_key", dedupe_key)
        return row is not None

    def find_message_by_id(self, message_id: str) -> MessageRecord | None:
        _, row = self._find_row("Messages", "message_id", message_id)
        return MessageRecord.from_sheet_dict(row) if row else None

    def list_bookings(self) -> list[BookingRecord]:
        return [BookingRecord.from_sheet_dict(row) for row in self.read_rows("Bookings") if row.get("booking_id")]

    def find_booking_by_id(self, booking_id: str) -> BookingRecord | None:
        _, row = self._find_row("Bookings", "booking_id", booking_id)
        return BookingRecord.from_sheet_dict(row) if row else None

    def find_active_booking_by_thread(self, thread_id: str) -> BookingRecord | None:
        bookings = [booking for booking in self.list_bookings() if booking.thread_id == thread_id]
        if not bookings:
            return None
        return bookings[-1]

    def find_booking_by_attempt_token(self, booking_attempt_token: str) -> BookingRecord | None:
        _, row = self._find_row("Bookings", "booking_attempt_token", booking_attempt_token)
        return BookingRecord.from_sheet_dict(row) if row else None

    def upsert_booking(self, booking: BookingRecord) -> None:
        row_index, current = self._find_row("Bookings", "booking_id", booking.booking_id)
        if row_index is None or current is None:
            row = [booking.to_sheet_dict()[column] for column in BOOKING_COLUMNS]
            self._append_values(self._sheet_range("Bookings"), [row])
            return
        merged = {**current, **booking.to_sheet_dict()}
        row = [merged.get(column, "") for column in BOOKING_COLUMNS]
        self._update_values(self._row_range("Bookings", row_index), [row])

    def get_lead_snapshot(self, lead_id: str) -> dict[str, dict[str, str] | None]:
        lead = self.find_lead_by_id(lead_id)
        thread = self.find_thread_by_id(lead.thread_id) if lead and lead.thread_id else None
        booking = self.find_active_booking_by_thread(lead.thread_id) if lead and lead.thread_id else None
        return {
            "lead": lead.to_sheet_dict() if lead else None,
            "thread": thread.to_sheet_dict() if thread else None,
            "booking": booking.to_sheet_dict() if booking else None,
        }

    def build_debug_snapshot(self, lead_id: str) -> dict[str, object] | None:
        lead = self.find_lead_by_id(lead_id)
        if lead is None:
            return None
        thread = self.find_thread_by_id(lead.thread_id) if lead.thread_id else None
        booking = self.find_active_booking_by_thread(lead.thread_id) if lead.thread_id else None
        latest_message = self._latest_message_for_thread(lead.thread_id) if lead.thread_id else None
        return {
            "lead": lead.to_sheet_dict(),
            "thread": thread.to_sheet_dict() if thread else None,
            "booking": booking.to_sheet_dict() if booking else None,
            "latest_message": latest_message.to_sheet_dict() if latest_message else None,
            "manual_review_reason": self._manual_review_reason(lead, booking),
            "kill_switches": {
                "auto_reply_enabled": self._setting_bool("auto_reply_enabled", True),
                "auto_booking_enabled": self._setting_bool("auto_booking_enabled", True),
                "force_manual_review": self._setting_bool("force_manual_review", False),
            },
        }

    def _find_row(self, sheet_name: str, key: str, value: str) -> tuple[int | None, dict[str, str] | None]:
        values = self._get_values(self._sheet_range(sheet_name))
        if not values:
            return None, None
        headers = values[0]
        if key not in headers:
            return None, None
        key_index = headers.index(key)
        for row_number, row in enumerate(values[1:], start=2):
            if key_index < len(row) and row[key_index] == value:
                return row_number, {header: row[index] if index < len(row) else "" for index, header in enumerate(headers)}
        return None, None

    def _existing_sheet_names(self) -> set[str]:
        metadata = self.service.spreadsheets().get(spreadsheetId=self.spreadsheet_id, fields="sheets.properties.title").execute()
        return {sheet["properties"]["title"] for sheet in metadata.get("sheets", [])}

    def _get_values(self, cell_range: str) -> list[list[str]]:
        result = self.service.spreadsheets().values().get(spreadsheetId=self.spreadsheet_id, range=cell_range).execute()
        return result.get("values", [])

    def _update_values(self, cell_range: str, values: list[list[str]]) -> None:
        self.service.spreadsheets().values().update(
            spreadsheetId=self.spreadsheet_id,
            range=cell_range,
            valueInputOption="RAW",
            body={"values": values},
        ).execute()

    def _append_values(self, cell_range: str, values: list[list[str]]) -> None:
        self.service.spreadsheets().values().append(
            spreadsheetId=self.spreadsheet_id,
            range=cell_range,
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": values},
        ).execute()

    @staticmethod
    def _now_iso() -> str:
        from talora_outreach.utils import isoformat, utc_now

        return isoformat(utc_now())

    @staticmethod
    def _column_name(index: int) -> str:
        result = ""
        value = index
        while value > 0:
            value, remainder = divmod(value - 1, 26)
            result = chr(65 + remainder) + result
        return result

    def _sheet_range(self, sheet_name: str) -> str:
        last_column = self._column_name(len(SHEET_HEADERS[sheet_name]))
        return f"{sheet_name}!A:{last_column}"

    def _row_range(self, sheet_name: str, row_index: int) -> str:
        last_column = self._column_name(len(SHEET_HEADERS[sheet_name]))
        return f"{sheet_name}!A{row_index}:{last_column}{row_index}"

    def _latest_message_for_thread(self, thread_id: str) -> MessageRecord | None:
        messages = [message for message in self.list_messages() if message.thread_id == thread_id]
        if not messages:
            return None
        return max(messages, key=lambda message: (message.processed_at, message.received_at, message.message_id))

    def _manual_review_reason(self, lead: LeadRecord, booking: BookingRecord | None) -> str:
        if booking and booking.last_error:
            return booking.last_error
        logs = self.read_rows("Logs")
        for row in reversed(logs):
            try:
                details = json.loads(row.get("details", "") or "{}")
            except json.JSONDecodeError:
                details = {}
            if details.get("lead_id") == lead.lead_id and row.get("event") == "reply.manual_review":
                return str(details.get("reason", ""))
        return ""

    def _setting_bool(self, key: str, default: bool) -> bool:
        value = self.get_settings().get(key)
        if value is None or value == "":
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

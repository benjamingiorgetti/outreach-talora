from __future__ import annotations

import json
from typing import Any

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from talora_outreach.models import (
    DEFAULT_SETTINGS,
    LEAD_COLUMNS,
    LOGS_COLUMNS,
    SEARCHES_COLUMNS,
    SETTINGS_COLUMNS,
    TEMPLATES_COLUMNS,
    LeadRecord,
)

SHEET_HEADERS = {
    "Leads": LEAD_COLUMNS,
    "Searches": SEARCHES_COLUMNS,
    "Templates": TEMPLATES_COLUMNS,
    "Logs": LOGS_COLUMNS,
    "Settings": SETTINGS_COLUMNS,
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
        values = self._get_values(f"{sheet_name}!A:Z")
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
        self._append_values("Leads!A:Z", rows)

    def update_lead(self, lead_id: str, updates: dict[str, str]) -> None:
        row_index, current = self._find_row("Leads", "lead_id", lead_id)
        if row_index is None or current is None:
            raise KeyError(f"Lead not found: {lead_id}")
        merged = {**current, **updates}
        row = [merged.get(column, "") for column in LEAD_COLUMNS]
        self._update_values(f"Leads!A{row_index}:Y{row_index}", [row])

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

    def _find_row(self, sheet_name: str, key: str, value: str) -> tuple[int | None, dict[str, str] | None]:
        values = self._get_values(f"{sheet_name}!A:Z")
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

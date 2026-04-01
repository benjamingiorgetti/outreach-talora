from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from talora_outreach.utils import isoformat, parse_datetime, utc_now


@dataclass(slots=True)
class SlotOption:
    start_iso: str
    end_iso: str
    timezone: str
    display_label: str


@dataclass(slots=True)
class CalendarCreateRequest:
    booking_attempt_token: str
    selected_slot_iso: str
    duration_minutes: int
    timezone: str
    summary: str
    description: str
    attendee_email: str


@dataclass(slots=True)
class CalendarCreateResult:
    calendar_event_id: str
    html_link: str
    meeting_url: str | None
    start_iso: str
    end_iso: str
    booking_attempt_token: str = ""


class GoogleCalendarClient:
    def __init__(
        self,
        calendar_id: str,
        service_account_info: dict[str, Any],
        timezone: str = "America/Argentina/Buenos_Aires",
        service=None,
    ):
        if not calendar_id:
            raise RuntimeError("GOOGLE_CALENDAR_ID is required")
        self.calendar_id = calendar_id
        self.timezone = timezone
        self.service = service or self._build_service(service_account_info)

    @staticmethod
    def _build_service(service_account_info: dict[str, Any]):
        credentials = Credentials.from_service_account_info(
            service_account_info,
            scopes=["https://www.googleapis.com/auth/calendar"],
        )
        return build("calendar", "v3", credentials=credentials, cache_discovery=False)

    def find_available_slots(
        self,
        *,
        count: int = 3,
        duration_minutes: int = 30,
        horizon_days: int = 7,
        timezone: str | None = None,
    ) -> list[SlotOption]:
        tz_name = timezone or self.timezone
        tz = ZoneInfo(tz_name)
        now_local = utc_now().astimezone(tz)
        time_min = now_local.replace(minute=0, second=0, microsecond=0)
        if time_min <= now_local:
            time_min += timedelta(hours=1)
        time_max = time_min + timedelta(days=horizon_days)
        busy = self._busy_ranges(isoformat(time_min), isoformat(time_max), tz_name)
        slots: list[SlotOption] = []
        current = time_min
        while current < time_max and len(slots) < count:
            if current.weekday() < 5 and 10 <= current.hour < 18:
                candidate_end = current + timedelta(minutes=duration_minutes)
                if candidate_end.hour <= 18 and not self._is_busy(current, candidate_end, busy):
                    slots.append(
                        SlotOption(
                            start_iso=isoformat(current),
                            end_iso=isoformat(candidate_end),
                            timezone=tz_name,
                            display_label=current.strftime("%A %d/%m %H:%M"),
                        )
                    )
            current += timedelta(hours=1)
        return slots

    def create_event(self, request: CalendarCreateRequest) -> CalendarCreateResult:
        existing = self.get_event_by_booking_token(request.booking_attempt_token)
        if existing:
            return existing
        start_at = parse_datetime(request.selected_slot_iso)
        if start_at is None:
            raise RuntimeError("selected_slot_iso must be a valid ISO timestamp")
        end_at = start_at + timedelta(minutes=request.duration_minutes)
        payload = {
            "summary": request.summary,
            "description": request.description,
            "start": {"dateTime": isoformat(start_at), "timeZone": request.timezone},
            "end": {"dateTime": isoformat(end_at), "timeZone": request.timezone},
            "attendees": [{"email": request.attendee_email}],
            "extendedProperties": {"private": {"booking_attempt_token": request.booking_attempt_token}},
        }
        event = self.service.events().insert(calendarId=self.calendar_id, body=payload, sendUpdates="all").execute()
        return self._result_from_event(event, fallback_start_iso=payload["start"]["dateTime"], fallback_end_iso=payload["end"]["dateTime"])

    def get_event_by_booking_token(self, booking_attempt_token: str) -> CalendarCreateResult | None:
        if not booking_attempt_token:
            return None
        events = self.service.events().list(
            calendarId=self.calendar_id,
            privateExtendedProperty=f"booking_attempt_token={booking_attempt_token}",
            singleEvents=True,
        ).execute()
        items = events.get("items", [])
        if not items:
            return None
        event = items[0]
        return self._result_from_event(event)

    def cancel_event(self, calendar_event_id: str) -> None:
        if not calendar_event_id:
            return
        self.service.events().delete(calendarId=self.calendar_id, eventId=calendar_event_id, sendUpdates="all").execute()

    def _busy_ranges(self, time_min: str, time_max: str, timezone: str) -> list[tuple[str, str]]:
        payload = {
            "timeMin": time_min,
            "timeMax": time_max,
            "timeZone": timezone,
            "items": [{"id": self.calendar_id}],
        }
        response = self.service.freebusy().query(body=payload).execute()
        calendar = (response.get("calendars") or {}).get(self.calendar_id, {})
        return [(slot["start"], slot["end"]) for slot in calendar.get("busy", [])]

    @staticmethod
    def _is_busy(start_at, end_at, busy_ranges: list[tuple[str, str]]) -> bool:
        for busy_start_raw, busy_end_raw in busy_ranges:
            busy_start = parse_datetime(busy_start_raw)
            busy_end = parse_datetime(busy_end_raw)
            if busy_start is None or busy_end is None:
                continue
            if start_at < busy_end and end_at > busy_start:
                return True
        return False

    @staticmethod
    def slot_to_dict(slot: SlotOption) -> dict[str, str]:
        return asdict(slot)

    @staticmethod
    def _result_from_event(event: dict[str, Any], *, fallback_start_iso: str = "", fallback_end_iso: str = "") -> CalendarCreateResult:
        extended = (event.get("extendedProperties") or {}).get("private") or {}
        conference_data = event.get("conferenceData") or {}
        entry_points = conference_data.get("entryPoints") or []
        meeting_url = entry_points[0].get("uri") if entry_points else None
        return CalendarCreateResult(
            calendar_event_id=event.get("id", ""),
            html_link=event.get("htmlLink", ""),
            meeting_url=meeting_url,
            start_iso=((event.get("start") or {}).get("dateTime") or fallback_start_iso),
            end_iso=((event.get("end") or {}).get("dateTime") or fallback_end_iso),
            booking_attempt_token=str(extended.get("booking_attempt_token", "")),
        )

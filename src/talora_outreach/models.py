from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import json
from typing import Any


class LeadStatus(str, Enum):
    DISCOVERED = "discovered"
    MESSAGE_GENERATED = "message_generated"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    SENT = "sent"
    FOLLOWUP_SCHEDULED = "followup_scheduled"
    FOLLOWUP_SENT = "followup_sent"
    INTERESTED = "interested"
    REPLIED_NOT_INTERESTED = "replied_not_interested"
    AUTO_REPLY = "auto_reply"
    BOUNCED = "bounced"
    COMPLAINED = "complained"
    CLOSED_NO_EMAIL = "closed_no_email"
    BOOKING_PENDING = "booking_pending"
    BOOKED = "booked"
    MANUAL_REVIEW = "manual_review"

    @property
    def is_terminal(self) -> bool:
        return self in {
            LeadStatus.INTERESTED,
            LeadStatus.REPLIED_NOT_INTERESTED,
            LeadStatus.AUTO_REPLY,
            LeadStatus.BOUNCED,
            LeadStatus.COMPLAINED,
            LeadStatus.CLOSED_NO_EMAIL,
            LeadStatus.BOOKED,
        }


class ReplyClass(str, Enum):
    INTERESTED = "interesado"
    NOT_INTERESTED = "no_interesado"
    OPERATIONAL = "respuesta_operativa/consulta"
    AUTO_REPLY = "auto_reply"


class BookingStatus(str, Enum):
    NONE = "none"
    SLOTS_PROPOSED = "slots_proposed"
    BOOKED = "booked"
    FAILED = "failed"
    MANUAL_REVIEW = "manual_review"


LEAD_COLUMNS = [
    "lead_id",
    "created_at",
    "campaign_id",
    "business_name",
    "vertical",
    "zone",
    "maps_url",
    "website_url",
    "contact_email",
    "phone_visible",
    "booking_signals",
    "notes",
    "source_query",
    "status",
    "subject_initial",
    "body_initial",
    "body_followup_1",
    "approve_send",
    "sent_at",
    "followup_due_at",
    "followup_sent_at",
    "thread_id",
    "last_message_id",
    "last_event",
    "reply_class",
    "reply_confidence",
    "next_action",
    "needs_human_review",
    "reply_excerpt",
    "booking_status",
    "calendar_event_id",
    "owner",
]

SEARCHES_COLUMNS = [
    "executed_at",
    "keyword",
    "zone",
    "query",
    "result_count",
    "inserted_count",
]

TEMPLATES_COLUMNS = [
    "template_name",
    "subject_template",
    "body_template",
    "followup_template",
    "updated_at",
]

LOGS_COLUMNS = ["timestamp", "level", "event", "details"]
SETTINGS_COLUMNS = ["key", "value"]
THREAD_COLUMNS = [
    "thread_id",
    "lead_id",
    "thread_state",
    "last_message_id",
    "last_inbound_at",
    "last_outbound_at",
    "message_count",
    "active_booking_id",
    "booking_attempt_token",
]
MESSAGE_COLUMNS = [
    "message_id",
    "thread_id",
    "lead_id",
    "direction",
    "event_type",
    "raw_text",
    "normalized_text",
    "excerpt",
    "received_at",
    "processed_at",
    "dedupe_key",
]
BOOKING_COLUMNS = [
    "booking_id",
    "lead_id",
    "thread_id",
    "status",
    "proposed_slots_json",
    "selected_slot_iso",
    "booking_attempt_token",
    "calendar_event_id",
    "meeting_url",
    "last_error",
    "created_at",
    "updated_at",
]

DEFAULT_SETTINGS = {
    "daily_send_limit": "20",
    "from_name": "Nombre Apellido | Talora",
    "followup_delay_hours": "72",
    "base_domain": "outreach.talora.vip",
    "market": "Argentina",
    "vertical": "salones y estética",
    "booking_timezone": "America/Argentina/Buenos_Aires",
    "booking_duration_minutes": "30",
    "booking_horizon_days": "7",
    "booking_slot_count": "3",
    "reply_confidence_threshold": "0.85",
    "auto_reply_enabled": "true",
    "auto_booking_enabled": "true",
    "force_manual_review": "false",
}

DEFAULT_KEYWORDS = [
    "peluquería",
    "barbería",
    "centro de estética",
    "salón de uñas",
    "depilación",
    "cejas y pestañas",
    "masajes",
    "cosmiatría",
]

DEFAULT_ZONES = [
    "CABA",
    "Palermo",
    "Recoleta",
    "Belgrano",
    "Caballito",
    "Microcentro",
    "GBA norte",
    "GBA sur",
    "GBA oeste",
]


@dataclass(slots=True)
class LeadRecord:
    lead_id: str
    created_at: str = ""
    campaign_id: str = ""
    business_name: str = ""
    vertical: str = "salones y estética"
    zone: str = ""
    maps_url: str = ""
    website_url: str = ""
    contact_email: str = ""
    phone_visible: str = ""
    booking_signals: list[str] = field(default_factory=list)
    notes: str = ""
    source_query: str = ""
    status: LeadStatus = LeadStatus.DISCOVERED
    subject_initial: str = ""
    body_initial: str = ""
    body_followup_1: str = ""
    approve_send: str = ""
    sent_at: str = ""
    followup_due_at: str = ""
    followup_sent_at: str = ""
    thread_id: str = ""
    last_message_id: str = ""
    last_event: str = ""
    reply_class: str = ""
    reply_confidence: str = ""
    next_action: str = ""
    needs_human_review: str = ""
    reply_excerpt: str = ""
    booking_status: str = BookingStatus.NONE.value
    calendar_event_id: str = ""
    owner: str = ""

    def to_sheet_dict(self) -> dict[str, str]:
        data = asdict(self)
        data["booking_signals"] = ", ".join(self.booking_signals)
        data["status"] = self.status.value
        return {column: str(data.get(column, "") or "") for column in LEAD_COLUMNS}

    @classmethod
    def from_sheet_dict(cls, row: dict[str, Any]) -> "LeadRecord":
        status = row.get("status") or LeadStatus.DISCOVERED.value
        signals = row.get("booking_signals") or ""
        return cls(
            lead_id=str(row.get("lead_id", "")),
            created_at=str(row.get("created_at", "")),
            campaign_id=str(row.get("campaign_id", "")),
            business_name=str(row.get("business_name", "")),
            vertical=str(row.get("vertical", "salones y estética")),
            zone=str(row.get("zone", "")),
            maps_url=str(row.get("maps_url", "")),
            website_url=str(row.get("website_url", "")),
            contact_email=str(row.get("contact_email", "")),
            phone_visible=str(row.get("phone_visible", "")),
            booking_signals=[s.strip() for s in str(signals).split(",") if s.strip()],
            notes=str(row.get("notes", "")),
            source_query=str(row.get("source_query", "")),
            status=LeadStatus(status),
            subject_initial=str(row.get("subject_initial", "")),
            body_initial=str(row.get("body_initial", "")),
            body_followup_1=str(row.get("body_followup_1", "")),
            approve_send=str(row.get("approve_send", "")),
            sent_at=str(row.get("sent_at", "")),
            followup_due_at=str(row.get("followup_due_at", "")),
            followup_sent_at=str(row.get("followup_sent_at", "")),
            thread_id=str(row.get("thread_id", "")),
            last_message_id=str(row.get("last_message_id", "")),
            last_event=str(row.get("last_event", "")),
            reply_class=str(row.get("reply_class", "")),
            reply_confidence=str(row.get("reply_confidence", "")),
            next_action=str(row.get("next_action", "")),
            needs_human_review=str(row.get("needs_human_review", "")),
            reply_excerpt=str(row.get("reply_excerpt", "")),
            booking_status=str(row.get("booking_status", BookingStatus.NONE.value)),
            calendar_event_id=str(row.get("calendar_event_id", "")),
            owner=str(row.get("owner", "")),
        )


@dataclass(slots=True)
class ThreadRecord:
    thread_id: str
    lead_id: str = ""
    thread_state: str = ""
    last_message_id: str = ""
    last_inbound_at: str = ""
    last_outbound_at: str = ""
    message_count: str = "0"
    active_booking_id: str = ""
    booking_attempt_token: str = ""

    def to_sheet_dict(self) -> dict[str, str]:
        data = asdict(self)
        return {column: str(data.get(column, "") or "") for column in THREAD_COLUMNS}

    @classmethod
    def from_sheet_dict(cls, row: dict[str, Any]) -> "ThreadRecord":
        return cls(**{column: str(row.get(column, "") or "") for column in THREAD_COLUMNS})


@dataclass(slots=True)
class MessageRecord:
    message_id: str
    thread_id: str = ""
    lead_id: str = ""
    direction: str = ""
    event_type: str = ""
    raw_text: str = ""
    normalized_text: str = ""
    excerpt: str = ""
    received_at: str = ""
    processed_at: str = ""
    dedupe_key: str = ""

    def to_sheet_dict(self) -> dict[str, str]:
        data = asdict(self)
        return {column: str(data.get(column, "") or "") for column in MESSAGE_COLUMNS}

    @classmethod
    def from_sheet_dict(cls, row: dict[str, Any]) -> "MessageRecord":
        return cls(**{column: str(row.get(column, "") or "") for column in MESSAGE_COLUMNS})


@dataclass(slots=True)
class BookingRecord:
    booking_id: str
    lead_id: str = ""
    thread_id: str = ""
    status: BookingStatus = BookingStatus.NONE
    proposed_slots_json: str = "[]"
    selected_slot_iso: str = ""
    booking_attempt_token: str = ""
    calendar_event_id: str = ""
    meeting_url: str = ""
    last_error: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_sheet_dict(self) -> dict[str, str]:
        data = asdict(self)
        data["status"] = self.status.value
        return {column: str(data.get(column, "") or "") for column in BOOKING_COLUMNS}

    @classmethod
    def from_sheet_dict(cls, row: dict[str, Any]) -> "BookingRecord":
        status = row.get("status") or BookingStatus.NONE.value
        return cls(
            booking_id=str(row.get("booking_id", "")),
            lead_id=str(row.get("lead_id", "")),
            thread_id=str(row.get("thread_id", "")),
            status=BookingStatus(status),
            proposed_slots_json=str(row.get("proposed_slots_json", "[]") or "[]"),
            selected_slot_iso=str(row.get("selected_slot_iso", "")),
            booking_attempt_token=str(row.get("booking_attempt_token", "")),
            calendar_event_id=str(row.get("calendar_event_id", "")),
            meeting_url=str(row.get("meeting_url", "")),
            last_error=str(row.get("last_error", "")),
            created_at=str(row.get("created_at", "")),
            updated_at=str(row.get("updated_at", "")),
        )

    def proposed_slots(self) -> list[dict[str, str]]:
        try:
            data = json.loads(self.proposed_slots_json or "[]")
        except json.JSONDecodeError:
            return []
        return [item for item in data if isinstance(item, dict)]

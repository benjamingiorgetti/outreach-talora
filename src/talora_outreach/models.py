from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class LeadStatus(str, Enum):
    DISCOVERED = "discovered"
    MESSAGE_GENERATED = "message_generated"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    SENT = "sent"
    FOLLOWUP_SCHEDULED = "followup_scheduled"
    FOLLOWUP_SENT = "followup_sent"
    REPLIED_INTERESTED = "replied_interested"
    REPLIED_NOT_INTERESTED = "replied_not_interested"
    AUTO_REPLY = "auto_reply"
    BOUNCED = "bounced"
    COMPLAINED = "complained"
    CLOSED_NO_EMAIL = "closed_no_email"

    @property
    def is_terminal(self) -> bool:
        return self in {
            LeadStatus.REPLIED_INTERESTED,
            LeadStatus.REPLIED_NOT_INTERESTED,
            LeadStatus.AUTO_REPLY,
            LeadStatus.BOUNCED,
            LeadStatus.COMPLAINED,
            LeadStatus.CLOSED_NO_EMAIL,
        }


class ReplyClass(str, Enum):
    INTERESTED = "interesado"
    NOT_INTERESTED = "no_interesado"
    OPERATIONAL = "respuesta_operativa/consulta"
    AUTO_REPLY = "auto_reply"


LEAD_COLUMNS = [
    "lead_id",
    "created_at",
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
    "last_event",
    "reply_class",
    "reply_excerpt",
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

DEFAULT_SETTINGS = {
    "daily_send_limit": "20",
    "from_name": "Nombre Apellido | Talora",
    "followup_delay_hours": "72",
    "base_domain": "outreach.talora.vip",
    "market": "Argentina",
    "vertical": "salones y estética",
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
    last_event: str = ""
    reply_class: str = ""
    reply_excerpt: str = ""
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
            last_event=str(row.get("last_event", "")),
            reply_class=str(row.get("reply_class", "")),
            reply_excerpt=str(row.get("reply_excerpt", "")),
            owner=str(row.get("owner", "")),
        )

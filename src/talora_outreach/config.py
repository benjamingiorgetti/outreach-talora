from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    google_places_api_key: str = ""
    google_sheets_spreadsheet_id: str = ""
    google_service_account_json: str = ""
    agentmail_api_key: str = ""
    agentmail_inbox_id: str = ""
    agentmail_webhook_secret: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    app_base_url: str = "http://localhost:8000"
    agentmail_base_url: str = "https://api.agentmail.to/v0"
    google_calendar_id: str = ""
    from_name: str = "Nombre Apellido | Talora"
    daily_send_limit: int = 20
    followup_delay_hours: int = 72
    base_domain: str = "outreach.talora.vip"
    market: str = "Argentina"
    vertical: str = "salones y estética"
    booking_timezone: str = "America/Argentina/Buenos_Aires"
    booking_duration_minutes: int = 30
    booking_horizon_days: int = 7
    booking_slot_count: int = 3
    reply_confidence_threshold: float = 0.85
    auto_reply_enabled: bool = True
    auto_booking_enabled: bool = True
    force_manual_review: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            google_places_api_key=os.getenv("GOOGLE_PLACES_API_KEY", ""),
            google_sheets_spreadsheet_id=os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", ""),
            google_service_account_json=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", ""),
            agentmail_api_key=os.getenv("AGENTMAIL_API_KEY", ""),
            agentmail_inbox_id=os.getenv("AGENTMAIL_INBOX_ID", ""),
            agentmail_webhook_secret=os.getenv("AGENTMAIL_WEBHOOK_SECRET", ""),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000"),
            agentmail_base_url=os.getenv("AGENTMAIL_BASE_URL", "https://api.agentmail.to/v0"),
            google_calendar_id=os.getenv("GOOGLE_CALENDAR_ID", ""),
            from_name=os.getenv("FROM_NAME", "Nombre Apellido | Talora"),
            daily_send_limit=int(os.getenv("DAILY_SEND_LIMIT", "20")),
            followup_delay_hours=int(os.getenv("FOLLOWUP_DELAY_HOURS", "72")),
            base_domain=os.getenv("BASE_DOMAIN", "outreach.talora.vip"),
            market=os.getenv("MARKET", "Argentina"),
            vertical=os.getenv("VERTICAL", "salones y estética"),
            booking_timezone=os.getenv("BOOKING_TIMEZONE", "America/Argentina/Buenos_Aires"),
            booking_duration_minutes=int(os.getenv("BOOKING_DURATION_MINUTES", "30")),
            booking_horizon_days=int(os.getenv("BOOKING_HORIZON_DAYS", "7")),
            booking_slot_count=int(os.getenv("BOOKING_SLOT_COUNT", "3")),
            reply_confidence_threshold=float(os.getenv("REPLY_CONFIDENCE_THRESHOLD", "0.85")),
            auto_reply_enabled=_env_bool("AUTO_REPLY_ENABLED", True),
            auto_booking_enabled=_env_bool("AUTO_BOOKING_ENABLED", True),
            force_manual_review=_env_bool("FORCE_MANUAL_REVIEW", False),
        )

    def require(self, *fields: str) -> None:
        missing = [field for field in fields if not getattr(self, field)]
        if missing:
            raise RuntimeError(f"Missing required settings: {', '.join(missing)}")

    def service_account_info(self) -> dict[str, Any]:
        raw = self.google_service_account_json.strip()
        if not raw:
            raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON is required")
        if raw.startswith("{"):
            return json.loads(raw)
        path = Path(raw)
        if not path.exists():
            raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON must be inline JSON or an existing file path")
        return json.loads(path.read_text())

from __future__ import annotations

from dataclasses import dataclass

from svix.webhooks import Webhook

from talora_outreach.booking import BookingService
from talora_outreach.clients.agentmail import AgentMailClient
from talora_outreach.clients.calendar import GoogleCalendarClient
from talora_outreach.clients.openai_client import OpenAIClient
from talora_outreach.clients.places import GooglePlacesClient
from talora_outreach.clients.sheets import GoogleSheetsClient
from talora_outreach.config import Settings
from talora_outreach.copywriting import CopyService
from talora_outreach.replies import ReplyService


@dataclass(slots=True)
class Runtime:
    settings: Settings
    sheets: GoogleSheetsClient
    places: GooglePlacesClient | None
    agentmail: AgentMailClient | None
    calendar: GoogleCalendarClient | None
    copy_service: CopyService
    reply_service: ReplyService
    booking_service: BookingService
    webhook_verifier: Webhook | None


def build_runtime(
    settings: Settings | None = None,
    *,
    include_places: bool = True,
    include_agentmail: bool = True,
    include_calendar: bool = True,
    include_webhook: bool | None = None,
) -> Runtime:
    settings = settings or Settings.from_env()
    if include_webhook is None:
        include_webhook = include_agentmail
    sheets = GoogleSheetsClient(
        spreadsheet_id=settings.google_sheets_spreadsheet_id,
        service_account_info=settings.service_account_info(),
    )
    places = GooglePlacesClient(api_key=settings.google_places_api_key) if include_places else None
    agentmail = (
        AgentMailClient(
            api_key=settings.agentmail_api_key,
            inbox_id=settings.agentmail_inbox_id,
            base_url=settings.agentmail_base_url,
        )
        if include_agentmail
        else None
    )
    calendar = (
        GoogleCalendarClient(
            calendar_id=settings.google_calendar_id,
            service_account_info=settings.service_account_info(),
            timezone=settings.booking_timezone,
        )
        if include_calendar and settings.google_calendar_id
        else None
    )
    openai_client = OpenAIClient(api_key=settings.openai_api_key, model=settings.openai_model)
    copy_service = CopyService(openai_client=openai_client)
    reply_service = ReplyService(openai_client=openai_client)
    booking_service = BookingService(sheets=sheets, settings=settings, calendar=calendar, agentmail=agentmail)
    webhook_verifier = Webhook(settings.agentmail_webhook_secret) if include_webhook else None
    return Runtime(
        settings=settings,
        sheets=sheets,
        places=places,
        agentmail=agentmail,
        calendar=calendar,
        copy_service=copy_service,
        reply_service=reply_service,
        booking_service=booking_service,
        webhook_verifier=webhook_verifier,
    )

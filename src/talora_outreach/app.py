from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from talora_outreach.bootstrap import build_runtime
from talora_outreach.config import Settings
from talora_outreach.debug_report import api_debug_report
from talora_outreach.workflow import apply_webhook_event


class ProposeSlotsRequest(BaseModel):
    lead_id: str | None = None
    thread_id: str | None = None
    force: bool = False


class ConfirmBookingRequest(BaseModel):
    thread_id: str
    selected_slot_iso: str
    booking_attempt_token: str


def create_app(runtime=None) -> FastAPI:
    if runtime is None:
        settings = Settings.from_env()
        has_places = bool(settings.google_places_api_key)
        has_agentmail = bool(settings.agentmail_api_key and settings.agentmail_inbox_id)
        has_webhook = bool(has_agentmail and settings.agentmail_webhook_secret)
        has_calendar = bool(settings.google_calendar_id)
        runtime = build_runtime(
            settings,
            include_places=has_places,
            include_agentmail=has_agentmail,
            include_calendar=has_calendar,
            include_webhook=has_webhook,
        )
    app = FastAPI(title="Talora Outreach MVP")
    app.state.runtime = runtime

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "places_configured": app.state.runtime.places is not None,
            "agentmail_configured": app.state.runtime.agentmail is not None,
            "webhook_configured": app.state.runtime.webhook_verifier is not None,
        }

    @app.post("/webhooks/agentmail", status_code=200)
    async def agentmail_webhook(request: Request) -> dict[str, str]:
        if app.state.runtime.webhook_verifier is None:
            raise HTTPException(status_code=503, detail="Webhook verifier is not configured")
        raw_body = await request.body()
        try:
            payload = app.state.runtime.webhook_verifier.verify(raw_body, request.headers)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid webhook signature: {exc}") from exc
        event_type = payload.get("type") or payload.get("event_type")
        if not event_type:
            raise HTTPException(status_code=400, detail="Missing event type")
        apply_webhook_event(app.state.runtime, event_type, payload)
        app.state.runtime.sheets.append_log("INFO", "webhook.received", {"type": event_type})
        return {"ok": "true"}

    @app.post("/internal/bookings/propose-slots", status_code=200)
    async def propose_slots(payload: ProposeSlotsRequest) -> dict[str, object]:
        lead = None
        if payload.lead_id:
            lead = app.state.runtime.sheets.find_lead_by_id(payload.lead_id)
        elif payload.thread_id:
            lead = app.state.runtime.sheets.find_lead_by_thread(payload.thread_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        thread_id = payload.thread_id or lead.thread_id
        if not thread_id:
            raise HTTPException(status_code=400, detail="thread_id is required")
        booking = app.state.runtime.booking_service.propose_slots(lead, thread_id=thread_id, force=payload.force)
        return {"booking": booking.to_sheet_dict()}

    @app.post("/internal/bookings/confirm", status_code=200)
    async def confirm_booking(payload: ConfirmBookingRequest) -> dict[str, object]:
        lead = app.state.runtime.sheets.find_lead_by_thread(payload.thread_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        try:
            booking = app.state.runtime.booking_service.confirm_booking(
                lead,
                thread_id=payload.thread_id,
                selected_slot_iso=payload.selected_slot_iso,
                booking_attempt_token=payload.booking_attempt_token,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"booking": booking.to_sheet_dict()}

    @app.get("/internal/leads/{lead_id}", status_code=200)
    async def lead_snapshot(lead_id: str) -> dict[str, object]:
        snapshot = app.state.runtime.sheets.get_lead_snapshot(lead_id)
        if snapshot["lead"] is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        return snapshot

    @app.get("/internal/debug/leads/{lead_id}", status_code=200)
    async def debug_lead_snapshot(lead_id: str) -> dict[str, object]:
        snapshot = app.state.runtime.sheets.build_debug_snapshot(lead_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        return api_debug_report(snapshot)

    return app


def _build_default_app() -> FastAPI:
    try:
        return create_app()
    except Exception:
        fallback = FastAPI(title="Talora Outreach MVP")

        @fallback.get("/health")
        async def health() -> dict[str, object]:
            return {"status": "boot_error", "places_configured": False, "agentmail_configured": False, "webhook_configured": False}

        return fallback


app = _build_default_app()

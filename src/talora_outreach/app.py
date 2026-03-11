from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request

from talora_outreach.bootstrap import build_runtime
from talora_outreach.config import Settings
from talora_outreach.workflow import apply_webhook_event


def create_app(runtime=None) -> FastAPI:
    if runtime is None:
        settings = Settings.from_env()
        has_places = bool(settings.google_places_api_key)
        has_agentmail = bool(settings.agentmail_api_key and settings.agentmail_inbox_id)
        has_webhook = bool(has_agentmail and settings.agentmail_webhook_secret)
        runtime = build_runtime(
            settings,
            include_places=has_places,
            include_agentmail=has_agentmail,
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

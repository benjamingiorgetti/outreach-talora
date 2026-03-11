from __future__ import annotations

from talora_outreach.config import Settings
from talora_outreach.phase1 import run_agentmail_preflight, run_google_preflight


class FakeSheets:
    def ensure_schema(self):
        return None


class FakeRuntime:
    def __init__(self, *, with_agentmail: bool):
        self.sheets = FakeSheets()
        self.agentmail = FakeAgentMail() if with_agentmail else None


class FakeAgentMail:
    def get_inbox(self):
        return {"id": "inbox_123"}


def test_run_google_preflight_success(monkeypatch):
    settings = Settings(
        google_places_api_key="places",
        google_sheets_spreadsheet_id="sheet",
        google_service_account_json="{}",
    )

    monkeypatch.setattr("talora_outreach.phase1.build_google_runtime", lambda provided=None: FakeRuntime(with_agentmail=False))

    checks = run_google_preflight(settings)
    assert [check.ok for check in checks] == [True, True]
    assert checks[0].name == "env.google"
    assert checks[1].name == "sheets.schema"


def test_run_agentmail_preflight_success(monkeypatch):
    settings = Settings(
        agentmail_api_key="agentmail",
        agentmail_inbox_id="inbox",
        agentmail_webhook_secret="whsec_test",
        app_base_url="https://example.com",
    )

    monkeypatch.setattr("talora_outreach.phase1.build_delivery_runtime", lambda provided=None: FakeRuntime(with_agentmail=True))

    checks = run_agentmail_preflight(settings)
    assert [check.ok for check in checks] == [True, True]
    assert checks[1].details.startswith("Inbox reachable")

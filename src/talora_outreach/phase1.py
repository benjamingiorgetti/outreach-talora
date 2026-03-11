from __future__ import annotations

from dataclasses import dataclass

from talora_outreach.bootstrap import Runtime, build_runtime
from talora_outreach.config import Settings
from talora_outreach.workflow import run_discovery, run_generate_copy


@dataclass(slots=True)
class CheckResult:
    name: str
    ok: bool
    details: str


def build_google_runtime(settings: Settings | None = None) -> Runtime:
    return build_runtime(settings, include_agentmail=False, include_webhook=False)


def build_delivery_runtime(settings: Settings | None = None) -> Runtime:
    return build_runtime(settings, include_places=False)


def run_google_preflight(settings: Settings | None = None) -> list[CheckResult]:
    settings = settings or Settings.from_env()
    checks: list[CheckResult] = []
    try:
        settings.require(
            "google_places_api_key",
            "google_sheets_spreadsheet_id",
            "google_service_account_json",
        )
        checks.append(CheckResult("env.google", True, "Google env vars present"))
    except Exception as exc:
        checks.append(CheckResult("env.google", False, str(exc)))
        return checks

    try:
        runtime = build_google_runtime(settings)
        runtime.sheets.ensure_schema()
        tabs = ["Leads", "Searches", "Templates", "Logs", "Settings"]
        checks.append(CheckResult("sheets.schema", True, f"Tabs ensured: {', '.join(tabs)}"))
    except Exception as exc:
        checks.append(CheckResult("sheets.schema", False, str(exc)))
        return checks

    return checks


def run_agentmail_preflight(settings: Settings | None = None) -> list[CheckResult]:
    settings = settings or Settings.from_env()
    checks: list[CheckResult] = []
    try:
        settings.require(
            "agentmail_api_key",
            "agentmail_inbox_id",
            "agentmail_webhook_secret",
            "app_base_url",
        )
        checks.append(CheckResult("env.agentmail", True, "AgentMail env vars present"))
    except Exception as exc:
        checks.append(CheckResult("env.agentmail", False, str(exc)))
        return checks

    try:
        runtime = build_delivery_runtime(settings)
        inbox = runtime.agentmail.get_inbox() if runtime.agentmail else {}
        checks.append(CheckResult("agentmail.inbox", True, f"Inbox reachable: {inbox.get('id', settings.agentmail_inbox_id)}"))
    except Exception as exc:
        checks.append(CheckResult("agentmail.inbox", False, str(exc)))

    return checks


def run_phase1_google_smoke(settings: Settings | None = None, *, keyword: str, zone: str, max_results: int, copy_limit: int) -> dict[str, int]:
    runtime = build_google_runtime(settings)
    inserted = run_discovery(runtime, keywords=[keyword], zones=[zone], max_results_per_query=max_results)
    processed = run_generate_copy(runtime, limit=copy_limit)
    return {"inserted": inserted, "processed": processed}

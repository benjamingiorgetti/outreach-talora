from __future__ import annotations

import json


def api_debug_report(snapshot: dict[str, object]) -> dict[str, object]:
    lead = snapshot.get("lead") or {}
    thread = snapshot.get("thread") or {}
    booking = snapshot.get("booking") or {}
    latest_message = snapshot.get("latest_message") or {}
    proposed_slots = _safe_load_slots(booking.get("proposed_slots_json", "[]"))
    return {
        "lead_id": lead.get("lead_id", ""),
        "lead_status": lead.get("status", ""),
        "thread_status": thread.get("thread_state", ""),
        "latest_classification": lead.get("reply_class", ""),
        "confidence": lead.get("reply_confidence", ""),
        "manual_review_reason": snapshot.get("manual_review_reason", ""),
        "proposed_slots": proposed_slots,
        "selected_slot": booking.get("selected_slot_iso", ""),
        "booking_attempt_token": booking.get("booking_attempt_token", "") or thread.get("booking_attempt_token", ""),
        "calendar_event_id": booking.get("calendar_event_id", "") or lead.get("calendar_event_id", ""),
        "dedupe_key_last": latest_message.get("dedupe_key", ""),
        "kill_switches": snapshot.get("kill_switches", {}),
        "last_event": lead.get("last_event", ""),
        "last_message_excerpt": latest_message.get("excerpt", "") or lead.get("reply_excerpt", ""),
    }


def cli_debug_report(snapshot: dict[str, object]) -> str:
    report = api_debug_report(snapshot)
    kill_switches = report["kill_switches"]
    lines = [
        f"Lead: {report['lead_id']}",
        f"Lead status: {report['lead_status']}",
        f"Thread status: {report['thread_status']}",
        f"Latest classification: {report['latest_classification']}",
        f"Confidence: {report['confidence']}",
        f"Manual review reason: {report['manual_review_reason']}",
        f"Selected slot: {report['selected_slot']}",
        f"Booking token: {report['booking_attempt_token']}",
        f"Calendar event: {report['calendar_event_id']}",
        f"Dedupe key last: {report['dedupe_key_last']}",
        f"Last event: {report['last_event']}",
        f"Last message excerpt: {report['last_message_excerpt']}",
        "Kill switches:",
        f"  auto_reply_enabled={kill_switches.get('auto_reply_enabled')}",
        f"  auto_booking_enabled={kill_switches.get('auto_booking_enabled')}",
        f"  force_manual_review={kill_switches.get('force_manual_review')}",
        "Proposed slots:",
    ]
    for slot in report["proposed_slots"]:
        lines.append(f"  - {slot.get('display_label', '')} | {slot.get('start_iso', '')}")
    if not report["proposed_slots"]:
        lines.append("  - none")
    return "\n".join(lines)


def _safe_load_slots(raw: str) -> list[dict[str, str]]:
    try:
        payload = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return [item for item in payload if isinstance(item, dict)]

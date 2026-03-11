from __future__ import annotations

from dataclasses import replace

from talora_outreach.copywriting import truncate_excerpt
from talora_outreach.enrichment import enrich_website
from talora_outreach.models import DEFAULT_KEYWORDS, DEFAULT_ZONES, LeadRecord, LeadStatus, ReplyClass
from talora_outreach.utils import compute_followup_due, dedupe_key, isoformat, jitter_seconds, parse_datetime, utc_now


def run_discovery(runtime, keywords: list[str] | None = None, zones: list[str] | None = None, max_results_per_query: int = 10) -> int:
    runtime.sheets.ensure_schema()
    existing_keys = {
        dedupe_key(lead.maps_url, lead.website_url, lead.business_name)
        for lead in runtime.sheets.list_leads()
    }
    inserted = 0
    keywords = keywords or DEFAULT_KEYWORDS
    zones = zones or DEFAULT_ZONES
    executed_at = isoformat(utc_now())
    for keyword in keywords:
        for zone in zones:
            query = f"{keyword} {zone}"
            places = runtime.places.search_text(keyword, zone, max_results=max_results_per_query)
            new_leads = []
            for place in places:
                if not place.website_url:
                    continue
                key = dedupe_key(place.maps_url, place.website_url, place.business_name)
                if key in existing_keys:
                    continue
                lead = LeadRecord(
                    lead_id=key,
                    created_at=executed_at,
                    business_name=place.business_name,
                    zone=place.zone,
                    maps_url=place.maps_url,
                    website_url=place.website_url,
                    phone_visible=place.phone,
                    source_query=query,
                    status=LeadStatus.DISCOVERED,
                )
                new_leads.append(lead)
                existing_keys.add(key)
            runtime.sheets.append_leads(new_leads)
            runtime.sheets.append_search_log(executed_at, keyword, zone, query, len(places), len(new_leads))
            inserted += len(new_leads)
    runtime.sheets.append_log("INFO", "discovery.completed", {"inserted": inserted})
    return inserted


def run_generate_copy(runtime, limit: int | None = None) -> int:
    runtime.sheets.ensure_schema()
    leads = [lead for lead in runtime.sheets.list_leads() if lead.status == LeadStatus.DISCOVERED]
    if limit is not None:
        leads = leads[:limit]
    processed = 0
    for lead in leads:
        enrichment = enrich_website(lead.website_url)
        updates = {
            "contact_email": enrichment.contact_email,
            "booking_signals": ", ".join(enrichment.booking_signals or []),
            "notes": enrichment.notes,
        }
        if not enrichment.contact_email:
            updates["status"] = LeadStatus.CLOSED_NO_EMAIL.value
            runtime.sheets.update_lead(lead.lead_id, updates)
            runtime.sheets.append_log("INFO", "generate_copy.closed_no_email", {"lead_id": lead.lead_id})
            processed += 1
            continue
        notes = enrichment.notes
        if not enrichment.booking_signals:
            notes = "; ".join(filter(None, [notes, "weak_fit"]))
        enriched_lead = replace(
            lead,
            contact_email=enrichment.contact_email,
            booking_signals=enrichment.booking_signals or [],
            notes=notes,
        )
        bundle = runtime.copy_service.generate(enriched_lead)
        updates.update(
            {
                "notes": notes,
                "subject_initial": bundle.subject,
                "body_initial": bundle.body_initial,
                "body_followup_1": bundle.body_followup_1,
                "status": LeadStatus.PENDING_REVIEW.value,
            }
        )
        runtime.sheets.update_lead(lead.lead_id, updates)
        runtime.sheets.append_log("INFO", "generate_copy.ready_for_review", {"lead_id": lead.lead_id})
        processed += 1
    return processed


def run_send_queue(runtime, limit: int | None = None, sleep_fn=None, jitter_fn=None) -> int:
    runtime.sheets.ensure_schema()
    settings = runtime.sheets.get_settings()
    daily_limit = int(settings.get("daily_send_limit", runtime.settings.daily_send_limit))
    send_limit = limit or daily_limit
    sent_today = runtime.sheets.count_sent_today(isoformat(utc_now())[:10])
    remaining = max(daily_limit - sent_today, 0)
    if remaining <= 0:
        return 0
    candidates = []
    for lead in runtime.sheets.list_leads():
        if lead.approve_send.strip().upper() != "YES":
            continue
        if lead.status not in {LeadStatus.PENDING_REVIEW, LeadStatus.APPROVED, LeadStatus.MESSAGE_GENERATED}:
            continue
        if not lead.contact_email or lead.sent_at:
            continue
        candidates.append(lead)
    candidates = candidates[: min(send_limit, remaining)]
    sent = 0
    for index, lead in enumerate(candidates):
        runtime.agentmail.ensure_label("talora-outreach")
        runtime.sheets.update_lead(lead.lead_id, {"status": LeadStatus.APPROVED.value})
        result = runtime.agentmail.send_initial(
            to=lead.contact_email,
            subject=lead.subject_initial,
            text=lead.body_initial,
            from_name=settings.get("from_name", runtime.settings.from_name),
            labels=["talora-outreach"],
            client_id=lead.lead_id,
        )
        sent_at = utc_now()
        followup_due = compute_followup_due(sent_at, int(settings.get("followup_delay_hours", runtime.settings.followup_delay_hours)))
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.SENT.value,
                "sent_at": isoformat(sent_at),
                "followup_due_at": isoformat(followup_due),
                "thread_id": result.thread_id,
                "last_event": "message.sent",
            },
        )
        runtime.sheets.append_log("INFO", "send_queue.sent", {"lead_id": lead.lead_id, "thread_id": result.thread_id})
        sent += 1
        if index < len(candidates) - 1 and sleep_fn is not None:
            wait_seconds = (jitter_fn or jitter_seconds)()
            sleep_fn(wait_seconds)
    return sent


def run_followups(runtime, limit: int | None = None) -> int:
    runtime.sheets.ensure_schema()
    settings = runtime.sheets.get_settings()
    now = utc_now()
    candidates = []
    for lead in runtime.sheets.list_leads():
        if lead.status != LeadStatus.SENT:
            continue
        due = parse_datetime(lead.followup_due_at)
        if not due or due > now:
            continue
        if lead.followup_sent_at:
            continue
        candidates.append(lead)
    if limit is not None:
        candidates = candidates[:limit]
    sent = 0
    for lead in candidates:
        runtime.agentmail.reply_to_thread(
            thread_id=lead.thread_id,
            text=lead.body_followup_1,
            from_name=settings.get("from_name", runtime.settings.from_name),
            labels=["talora-outreach"],
        )
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.FOLLOWUP_SENT.value,
                "followup_sent_at": isoformat(utc_now()),
                "last_event": "followup.sent",
            },
        )
        runtime.sheets.append_log("INFO", "followup.sent", {"lead_id": lead.lead_id})
        sent += 1
    return sent


def apply_webhook_event(runtime, event_type: str, payload: dict) -> None:
    if event_type == "message.received":
        message = payload.get("message", {})
        thread = payload.get("thread", {})
        thread_id = thread.get("thread_id") or thread.get("id") or message.get("thread_id") or ""
        if not thread_id:
            return
        lead = runtime.sheets.find_lead_by_thread(thread_id)
        if not lead:
            return
        text = message.get("text") or message.get("body") or ""
        reply_class = runtime.copy_service.classify_reply(text)
        status = {
            ReplyClass.INTERESTED: LeadStatus.REPLIED_INTERESTED,
            ReplyClass.NOT_INTERESTED: LeadStatus.REPLIED_NOT_INTERESTED,
            ReplyClass.OPERATIONAL: LeadStatus.SENT,
            ReplyClass.AUTO_REPLY: LeadStatus.AUTO_REPLY,
        }[reply_class]
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                "status": status.value,
                "last_event": event_type,
                "reply_class": reply_class.value,
                "reply_excerpt": truncate_excerpt(text),
            },
        )
        return
    event_map = {
        "message.sent": ("send", None, "message.sent"),
        "message.delivered": ("delivery", None, "message.delivered"),
        "message.bounced": ("bounce", LeadStatus.BOUNCED.value, "message.bounced"),
        "message.complained": ("complaint", LeadStatus.COMPLAINED.value, "message.complained"),
        "message.rejected": ("reject", LeadStatus.COMPLAINED.value, "message.rejected"),
    }
    descriptor = event_map.get(event_type)
    if not descriptor:
        return
    root_key, forced_status, last_event = descriptor
    node = payload.get(root_key, {})
    thread_id = node.get("thread_id") or node.get("thread", {}).get("thread_id") or ""
    if not thread_id:
        return
    lead = runtime.sheets.find_lead_by_thread(thread_id)
    if not lead:
        return
    updates = {"last_event": last_event}
    if forced_status:
        updates["status"] = forced_status
    runtime.sheets.update_lead(lead.lead_id, updates)

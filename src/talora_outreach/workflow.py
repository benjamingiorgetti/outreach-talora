from __future__ import annotations

from dataclasses import replace
import hashlib

from talora_outreach.clients.agentmail import extract_inbound_content
from talora_outreach.copywriting import truncate_excerpt
from talora_outreach.enrichment import enrich_website
from talora_outreach.models import BookingStatus, DEFAULT_KEYWORDS, DEFAULT_ZONES, LeadRecord, LeadStatus, MessageRecord, ReplyClass, ThreadRecord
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
                "last_message_id": result.message_id,
                "last_event": "message.sent",
            },
        )
        runtime.sheets.upsert_thread(
            ThreadRecord(
                thread_id=result.thread_id,
                lead_id=lead.lead_id,
                thread_state="sent",
                last_message_id=result.message_id,
                last_outbound_at=isoformat(sent_at),
                message_count="1",
            )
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
        result = runtime.agentmail.reply_to_thread(
            thread_id=lead.thread_id,
            text=lead.body_followup_1,
            from_name=settings.get("from_name", runtime.settings.from_name),
            labels=["talora-outreach"],
        )
        thread = runtime.sheets.find_thread_by_id(lead.thread_id) or ThreadRecord(thread_id=lead.thread_id, lead_id=lead.lead_id)
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.FOLLOWUP_SENT.value,
                "followup_sent_at": isoformat(utc_now()),
                "last_message_id": result.message_id,
                "last_event": "followup.sent",
            },
        )
        runtime.sheets.upsert_thread(
            replace(
                thread,
                thread_state="followup_sent",
                last_message_id=result.message_id,
                last_outbound_at=isoformat(utc_now()),
                message_count=str(int(thread.message_count or "0") + 1),
            )
        )
        runtime.sheets.append_log("INFO", "followup.sent", {"lead_id": lead.lead_id})
        sent += 1
    return sent


def apply_webhook_event(runtime, event_type: str, payload: dict) -> None:
    if event_type == "message.received":
        _handle_message_received(runtime, payload)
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
        if forced_status in {LeadStatus.BOUNCED.value, LeadStatus.COMPLAINED.value}:
            updates["booking_status"] = BookingStatus.FAILED.value
    runtime.sheets.update_lead(lead.lead_id, updates)


def _handle_message_received(runtime, payload: dict) -> None:
    message = payload.get("message", {})
    thread = payload.get("thread", {})
    thread_id = thread.get("thread_id") or thread.get("id") or message.get("thread_id") or ""
    if not thread_id:
        return
    lead = runtime.sheets.find_lead_by_thread(thread_id)
    if not lead:
        return
    content = extract_inbound_content(message)
    raw_text = content["raw_text"]
    message_id = message.get("message_id") or message.get("id") or ""
    received_at = message.get("received_at") or message.get("created_at") or isoformat(utc_now())
    dedupe_token = _message_dedupe_key(message_id, thread_id, raw_text or content["html"])
    if runtime.sheets.message_already_processed(dedupe_token):
        return

    active_booking = runtime.sheets.find_active_booking_by_thread(thread_id)
    analysis = runtime.reply_service.analyze(raw_text, proposed_slots=active_booking.proposed_slots() if active_booking else [])
    runtime.sheets.append_message(
        MessageRecord(
            message_id=message_id or dedupe_token,
            thread_id=thread_id,
            lead_id=lead.lead_id,
            direction="inbound",
            event_type="message.received",
            raw_text=analysis.raw_text,
            normalized_text=analysis.normalized_text,
            excerpt=truncate_excerpt(analysis.raw_text or content["html"]),
            received_at=received_at,
            processed_at=isoformat(utc_now()),
            dedupe_key=dedupe_token,
        )
    )
    thread_record = runtime.sheets.find_thread_by_id(thread_id) or ThreadRecord(thread_id=thread_id, lead_id=lead.lead_id)
    runtime.sheets.upsert_thread(
        replace(
            thread_record,
            thread_state="received",
            last_message_id=message_id or dedupe_token,
            last_inbound_at=received_at,
            message_count=str(int(thread_record.message_count or "0") + 1),
        )
    )

    analysis = _apply_kill_switches(runtime, analysis)
    lead_updates = {
        "last_event": "message.received",
        "last_message_id": message_id or dedupe_token,
        "reply_class": analysis.reply_class.value,
        "reply_confidence": f"{analysis.confidence:.2f}",
        "next_action": analysis.next_action,
        "reply_excerpt": truncate_excerpt(analysis.raw_text or content["html"]),
    }

    if analysis.reply_class == ReplyClass.NOT_INTERESTED:
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.REPLIED_NOT_INTERESTED.value,
                "booking_status": BookingStatus.FAILED.value,
            },
        )
        return
    if analysis.reply_class == ReplyClass.AUTO_REPLY:
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.AUTO_REPLY.value,
            },
        )
        return

    if analysis.needs_human_review:
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.MANUAL_REVIEW.value,
                "needs_human_review": "YES",
                "booking_status": BookingStatus.MANUAL_REVIEW.value,
                "next_action": "manual_review",
            },
        )
        runtime.sheets.append_log("INFO", "reply.manual_review", {"lead_id": lead.lead_id, "reason": analysis.reason})
        return

    if analysis.selected_slot_iso_candidate and active_booking and analysis.confidence >= runtime.settings.reply_confidence_threshold:
        updated_booking = runtime.booking_service.confirm_booking(
            lead,
            thread_id=thread_id,
            selected_slot_iso=analysis.selected_slot_iso_candidate,
            booking_attempt_token=active_booking.booking_attempt_token,
        )
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.BOOKED.value,
                "booking_status": updated_booking.status.value,
                "calendar_event_id": updated_booking.calendar_event_id,
            },
        )
        runtime.sheets.append_log("INFO", "booking.confirmed", {"lead_id": lead.lead_id, "thread_id": thread_id})
        return

    if analysis.reply_class == ReplyClass.INTERESTED and analysis.confidence >= runtime.settings.reply_confidence_threshold:
        updated_booking = runtime.booking_service.propose_slots(lead, thread_id=thread_id)
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.BOOKING_PENDING.value,
                "booking_status": updated_booking.status.value,
                "needs_human_review": "",
            },
        )
        runtime.sheets.append_log("INFO", "booking.slots_proposed", {"lead_id": lead.lead_id, "thread_id": thread_id})
        return

    if analysis.reply_class == ReplyClass.INTERESTED and analysis.confidence >= 0.75:
        runtime.sheets.update_lead(
            lead.lead_id,
            {
                **lead_updates,
                "status": LeadStatus.MANUAL_REVIEW.value,
                "needs_human_review": "YES",
                "booking_status": BookingStatus.MANUAL_REVIEW.value,
            },
        )
        runtime.sheets.append_log("INFO", "reply.manual_review", {"lead_id": lead.lead_id, "reason": analysis.reason})
        return

    runtime.sheets.update_lead(
        lead.lead_id,
        {
            **lead_updates,
            "status": lead.status.value,
            "needs_human_review": "",
        },
    )


def _message_dedupe_key(message_id: str, thread_id: str, raw_text: str) -> str:
    if message_id:
        return message_id
    basis = f"{thread_id}:{truncate_excerpt(raw_text, length=120)}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _apply_kill_switches(runtime, analysis):
    if runtime.settings.force_manual_review and analysis.reply_class not in {ReplyClass.NOT_INTERESTED, ReplyClass.AUTO_REPLY}:
        return replace(
            analysis,
            reason="kill_switch_force_manual_review",
            next_action="manual_review",
            needs_human_review=True,
            selected_slot_iso_candidate=None,
        )
    if not runtime.settings.auto_reply_enabled and analysis.reply_class == ReplyClass.INTERESTED and not analysis.selected_slot_iso_candidate:
        return replace(
            analysis,
            reason="kill_switch_auto_reply_disabled",
            next_action="manual_review",
            needs_human_review=True,
        )
    if not runtime.settings.auto_booking_enabled and analysis.selected_slot_iso_candidate:
        return replace(
            analysis,
            reason="kill_switch_auto_booking_disabled",
            next_action="manual_review",
            needs_human_review=True,
            selected_slot_iso_candidate=None,
        )
    return analysis

from __future__ import annotations

from dataclasses import replace
import json
import uuid

from talora_outreach.clients.calendar import CalendarCreateRequest, GoogleCalendarClient
from talora_outreach.models import BookingRecord, BookingStatus, LeadRecord, LeadStatus, ThreadRecord
from talora_outreach.utils import isoformat, utc_now


class BookingService:
    def __init__(self, sheets, settings, calendar: GoogleCalendarClient | None = None, agentmail=None):
        self.sheets = sheets
        self.settings = settings
        self.calendar = calendar
        self.agentmail = agentmail

    def propose_slots(self, lead: LeadRecord, *, thread_id: str, force: bool = False) -> BookingRecord:
        if self.settings.force_manual_review and not force:
            return self._mark_manual_review_record(lead, thread_id, "kill_switch_force_manual_review")
        if not self.calendar:
            raise RuntimeError("Calendar client is not configured")
        if not thread_id:
            raise RuntimeError("thread_id is required to propose booking slots")
        current = self.sheets.find_active_booking_by_thread(thread_id)
        if current and current.status == BookingStatus.BOOKED and not force:
            return current
        slots = self.calendar.find_available_slots(
            count=self.settings.booking_slot_count,
            duration_minutes=self.settings.booking_duration_minutes,
            horizon_days=self.settings.booking_horizon_days,
            timezone=self.settings.booking_timezone,
        )
        now_iso = isoformat(utc_now())
        booking_id = current.booking_id if current else f"booking-{lead.lead_id}"
        if not slots:
            booking = BookingRecord(
                booking_id=booking_id,
                lead_id=lead.lead_id,
                thread_id=thread_id,
                status=BookingStatus.MANUAL_REVIEW,
                proposed_slots_json="[]",
                selected_slot_iso="",
                booking_attempt_token=current.booking_attempt_token if current else "",
                calendar_event_id=current.calendar_event_id if current else "",
                meeting_url=current.meeting_url if current else "",
                last_error="No slots available",
                created_at=current.created_at if current else now_iso,
                updated_at=now_iso,
            )
            self.sheets.upsert_booking(booking)
            self.sheets.update_lead(
                lead.lead_id,
                {
                    "status": LeadStatus.MANUAL_REVIEW.value,
                    "booking_status": booking.status.value,
                    "needs_human_review": "YES",
                    "next_action": "manual_review",
                },
            )
            return booking

        booking_attempt_token = self._new_attempt_token()
        proposed_slots_json = json.dumps([self.calendar.slot_to_dict(slot) for slot in slots], ensure_ascii=False)
        booking = BookingRecord(
            booking_id=booking_id,
            lead_id=lead.lead_id,
            thread_id=thread_id,
            status=BookingStatus.SLOTS_PROPOSED,
            proposed_slots_json=proposed_slots_json,
            selected_slot_iso="",
            booking_attempt_token=booking_attempt_token,
            calendar_event_id="",
            meeting_url="",
            last_error="",
            created_at=current.created_at if current else now_iso,
            updated_at=now_iso,
        )
        self.sheets.upsert_booking(booking)
        thread = self.sheets.find_thread_by_id(thread_id) or ThreadRecord(thread_id=thread_id, lead_id=lead.lead_id)
        self.sheets.upsert_thread(
            replace(
                thread,
                thread_state="awaiting_booking_confirmation",
                active_booking_id=booking.booking_id,
                booking_attempt_token=booking.booking_attempt_token,
            )
        )
        self.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.BOOKING_PENDING.value,
                "booking_status": booking.status.value,
                "needs_human_review": "",
                "next_action": "await_booking_confirmation",
            },
        )
        if self.agentmail and self.settings.auto_reply_enabled:
            self.agentmail.reply_to_thread(
                thread_id=thread_id,
                text=self._format_slot_message(slots),
                from_name=self.settings.from_name,
                labels=["talora-outreach"],
            )
        elif self.agentmail:
            self.sheets.append_log("INFO", "booking.auto_reply_suppressed", {"lead_id": lead.lead_id, "thread_id": thread_id})
        return booking

    def confirm_booking(self, lead: LeadRecord, *, thread_id: str, selected_slot_iso: str, booking_attempt_token: str) -> BookingRecord:
        if self.settings.force_manual_review:
            return self._mark_manual_review_record(lead, thread_id, "kill_switch_force_manual_review")
        if not self.calendar:
            raise RuntimeError("Calendar client is not configured")
        booking = self.sheets.find_active_booking_by_thread(thread_id)
        if booking is None:
            raise RuntimeError(f"No booking found for thread {thread_id}")
        if booking.status == BookingStatus.BOOKED and booking.booking_attempt_token == booking_attempt_token:
            return booking
        if booking.booking_attempt_token != booking_attempt_token:
            raise RuntimeError("booking_attempt_token does not match the active booking")
        if selected_slot_iso not in {slot.get("start_iso") for slot in booking.proposed_slots()}:
            self._mark_manual_review(lead, booking, "Selected slot is not one of the proposed slots")
            raise RuntimeError("selected_slot_iso is not one of the proposed slots")
        if not self.settings.auto_booking_enabled:
            updated = self._mark_manual_review_record(lead, thread_id, "kill_switch_auto_booking_disabled", booking=booking)
            return updated

        result = self.calendar.create_event(
            CalendarCreateRequest(
                booking_attempt_token=booking_attempt_token,
                selected_slot_iso=selected_slot_iso,
                duration_minutes=self.settings.booking_duration_minutes,
                timezone=self.settings.booking_timezone,
                summary=f"Talora intro - {lead.business_name}",
                description=f"Lead: {lead.business_name}\nEmail: {lead.contact_email}",
                attendee_email=lead.contact_email,
            )
        )
        updated = replace(
            booking,
            status=BookingStatus.BOOKED,
            selected_slot_iso=selected_slot_iso,
            calendar_event_id=result.calendar_event_id,
            meeting_url=result.meeting_url or result.html_link,
            last_error="",
            updated_at=isoformat(utc_now()),
        )
        self.sheets.upsert_booking(updated)
        self.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.BOOKED.value,
                "booking_status": updated.status.value,
                "calendar_event_id": updated.calendar_event_id,
                "needs_human_review": "",
                "next_action": "booked",
            },
        )
        thread = self.sheets.find_thread_by_id(thread_id) or ThreadRecord(thread_id=thread_id, lead_id=lead.lead_id)
        self.sheets.upsert_thread(
            replace(
                thread,
                thread_state="booked",
                active_booking_id=updated.booking_id,
                booking_attempt_token=updated.booking_attempt_token,
            )
        )
        if self.agentmail and self.settings.auto_reply_enabled:
            self.agentmail.reply_to_thread(
                thread_id=thread_id,
                text=self._format_confirmation_message(updated),
                from_name=self.settings.from_name,
                labels=["talora-outreach"],
            )
        elif self.agentmail:
            self.sheets.append_log("INFO", "booking.confirmation_reply_suppressed", {"lead_id": lead.lead_id, "thread_id": thread_id})
        return updated

    def _mark_manual_review(self, lead: LeadRecord, booking: BookingRecord, error: str) -> None:
        updated = replace(booking, status=BookingStatus.MANUAL_REVIEW, last_error=error, updated_at=isoformat(utc_now()))
        self.sheets.upsert_booking(updated)
        self.sheets.update_lead(
            lead.lead_id,
            {
                "status": LeadStatus.MANUAL_REVIEW.value,
                "booking_status": updated.status.value,
                "needs_human_review": "YES",
                "next_action": "manual_review",
            },
        )
        thread = self.sheets.find_thread_by_id(booking.thread_id) or ThreadRecord(thread_id=booking.thread_id, lead_id=lead.lead_id)
        self.sheets.upsert_thread(
            replace(
                thread,
                thread_state="manual_review",
                active_booking_id=updated.booking_id,
                booking_attempt_token=updated.booking_attempt_token,
            )
        )

    def _mark_manual_review_record(
        self,
        lead: LeadRecord,
        thread_id: str,
        error: str,
        booking: BookingRecord | None = None,
    ) -> BookingRecord:
        now_iso = isoformat(utc_now())
        current = booking or self.sheets.find_active_booking_by_thread(thread_id)
        record = BookingRecord(
            booking_id=current.booking_id if current else f"booking-{lead.lead_id}",
            lead_id=lead.lead_id,
            thread_id=thread_id,
            status=BookingStatus.MANUAL_REVIEW,
            proposed_slots_json=current.proposed_slots_json if current else "[]",
            selected_slot_iso=current.selected_slot_iso if current else "",
            booking_attempt_token=current.booking_attempt_token if current else "",
            calendar_event_id=current.calendar_event_id if current else "",
            meeting_url=current.meeting_url if current else "",
            last_error=error,
            created_at=current.created_at if current else now_iso,
            updated_at=now_iso,
        )
        self._mark_manual_review(lead, record, error)
        return self.sheets.find_active_booking_by_thread(thread_id) or record

    @staticmethod
    def _new_attempt_token() -> str:
        return uuid.uuid4().hex[:16]

    @staticmethod
    def _format_slot_message(slots) -> str:
        lines = ["Gracias por el interés. Te propongo estos horarios:", ""]
        for slot in slots:
            lines.append(f"- {slot.display_label} ({slot.start_iso})")
        lines.extend(["", "Respondeme con uno de esos horarios exactos y te lo agendo."])
        return "\n".join(lines)

    @staticmethod
    def _format_confirmation_message(booking: BookingRecord) -> str:
        return (
            "Perfecto, quedó agendado.\n\n"
            f"Horario: {booking.selected_slot_iso}\n"
            f"Link: {booking.meeting_url or booking.calendar_event_id}"
        )

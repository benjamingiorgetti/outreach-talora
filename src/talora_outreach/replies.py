from __future__ import annotations

from dataclasses import dataclass
import json
import unicodedata

from talora_outreach.models import ReplyClass


AUTO_REPLY_MARKERS = ["fuera de oficina", "out of office", "respuesta automática", "auto reply", "automatic reply"]
INTERESTED_MARKERS = ["me interesa", "interesa", "contame", "cuánto sale", "agendemos", "llamame", "quiero ver", "dale"]
NOT_INTERESTED_MARKERS = [
    "no gracias",
    "no me interesa",
    "no nos interesa",
    "dejá",
    "baja",
    "remove",
    "unsubscribe",
]


@dataclass(slots=True)
class ReplyAnalysis:
    reply_class: ReplyClass
    confidence: float
    reason: str
    next_action: str
    normalized_text: str
    raw_text: str
    selected_slot_iso_candidate: str | None = None
    needs_human_review: bool = False


def normalize_message_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(ascii_value.split())


def heuristic_reply_classification(message_text: str) -> ReplyClass:
    text = normalize_message_text(message_text)
    if any(marker in text for marker in AUTO_REPLY_MARKERS):
        return ReplyClass.AUTO_REPLY
    if any(marker in text for marker in NOT_INTERESTED_MARKERS):
        return ReplyClass.NOT_INTERESTED
    if any(marker in text for marker in INTERESTED_MARKERS):
        return ReplyClass.INTERESTED
    return ReplyClass.OPERATIONAL


class ReplyService:
    def __init__(self, openai_client=None):
        self.openai_client = openai_client

    def analyze(self, message_text: str, proposed_slots: list[dict[str, str]] | None = None) -> ReplyAnalysis:
        raw_text = message_text or ""
        normalized_text = normalize_message_text(raw_text)
        if not normalized_text:
            return ReplyAnalysis(
                reply_class=ReplyClass.OPERATIONAL,
                confidence=0.0,
                reason="missing_message_text",
                next_action="manual_review",
                normalized_text=normalized_text,
                raw_text=raw_text,
                needs_human_review=True,
            )
        selected_slot = self._match_slot_candidate(normalized_text, proposed_slots or [])
        if selected_slot:
            return ReplyAnalysis(
                reply_class=ReplyClass.INTERESTED,
                confidence=0.95,
                reason="exact_slot_match",
                next_action="confirm_booking",
                normalized_text=normalized_text,
                raw_text=raw_text,
                selected_slot_iso_candidate=selected_slot,
            )

        heuristic = heuristic_reply_classification(raw_text)
        if heuristic == ReplyClass.AUTO_REPLY:
            return ReplyAnalysis(
                reply_class=heuristic,
                confidence=1.0,
                reason="auto_reply_detected",
                next_action="no_advance",
                normalized_text=normalized_text,
                raw_text=raw_text,
            )
        if heuristic == ReplyClass.NOT_INTERESTED:
            return ReplyAnalysis(
                reply_class=heuristic,
                confidence=0.99,
                reason="not_interested_detected",
                next_action="close_lead",
                normalized_text=normalized_text,
                raw_text=raw_text,
            )
        if heuristic == ReplyClass.INTERESTED:
            return ReplyAnalysis(
                reply_class=heuristic,
                confidence=0.9,
                reason="interest_detected",
                next_action="propose_slots",
                normalized_text=normalized_text,
                raw_text=raw_text,
            )

        if self.openai_client and self.openai_client.enabled:
            try:
                payload = self.openai_client.classify_reply(raw_text)
                reply_class = ReplyClass(payload["reply_class"])
                confidence = float(payload.get("confidence", 0.5))
                candidate = payload.get("selected_slot_iso") or None
                if candidate and not self._slot_is_valid(candidate, proposed_slots or []):
                    candidate = None
                return ReplyAnalysis(
                    reply_class=reply_class,
                    confidence=confidence,
                    reason=str(payload.get("reason", "")) or "llm_analysis",
                    next_action=str(payload.get("next_action", "")) or self._default_next_action(reply_class, candidate),
                    normalized_text=normalized_text,
                    raw_text=raw_text,
                    selected_slot_iso_candidate=candidate,
                    needs_human_review=0.75 <= confidence < 0.85,
                )
            except Exception:
                pass

        return ReplyAnalysis(
            reply_class=ReplyClass.OPERATIONAL,
            confidence=0.5,
            reason="no_decisive_signal",
            next_action="no_advance",
            normalized_text=normalized_text,
            raw_text=raw_text,
        )

    @staticmethod
    def serialize_slots(slots: list[dict[str, str]]) -> str:
        return json.dumps(slots, ensure_ascii=False)

    def _default_next_action(self, reply_class: ReplyClass, selected_slot_iso: str | None) -> str:
        if selected_slot_iso:
            return "confirm_booking"
        if reply_class == ReplyClass.INTERESTED:
            return "propose_slots"
        if reply_class in {ReplyClass.AUTO_REPLY, ReplyClass.NOT_INTERESTED}:
            return "close_lead"
        return "no_advance"

    @staticmethod
    def _slot_is_valid(selected_slot_iso: str, proposed_slots: list[dict[str, str]]) -> bool:
        return any(slot.get("start_iso") == selected_slot_iso for slot in proposed_slots)

    def _match_slot_candidate(self, normalized_text: str, proposed_slots: list[dict[str, str]]) -> str | None:
        for slot in proposed_slots:
            start_iso = slot.get("start_iso", "")
            if start_iso and start_iso.lower() in normalized_text:
                return start_iso
        return None

from __future__ import annotations

import json

import httpx

from talora_outreach.models import LeadRecord


class OpenAIClient:
    def __init__(self, api_key: str = "", model: str = "gpt-4.1-mini", client: httpx.Client | None = None):
        self.api_key = api_key
        self.model = model
        self.client = client or httpx.Client(timeout=30.0)
        self._owns_client = client is None

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def generate_copy(self, lead: LeadRecord) -> dict[str, str]:
        prompt = {
            "business_name": lead.business_name,
            "website_url": lead.website_url,
            "zone": lead.zone,
            "booking_signals": lead.booking_signals,
            "notes": lead.notes,
        }
        response_text = self._responses_request(
            system=(
                "Sos un SDR B2B serio escribiendo outreach por email para Talora. "
                "Escribí en español rioplatense neutro. No inventes casos de éxito ni porcentajes exactos. "
                "No digas que reemplaza personal; decí que reduce tiempo operativo manual. "
                "Respondé JSON con keys subject, body_initial, body_followup_1."
            ),
            user=(
                "Generá un subject, un email inicial y un follow-up 1 para este lead. "
                "CTA: responder al mail. Foco: WhatsApp + Google Calendar + reservas/reprogramaciones/cancelaciones.\n\n"
                f"Lead: {json.dumps(prompt, ensure_ascii=False)}"
            ),
        )
        return json.loads(response_text)

    def classify_reply(self, message_text: str) -> dict[str, str]:
        response_text = self._responses_request(
            system=(
                "Clasificá respuestas de outreach en uno de estos valores exactos: "
                "interesado, no_interesado, respuesta_operativa/consulta, auto_reply. "
                "Respondé sólo JSON con keys: reply_class, confidence, reason, next_action, selected_slot_iso. "
                "confidence debe ser un número entre 0 y 1. "
                "selected_slot_iso puede ser null si el texto no confirma un horario exacto."
            ),
            user=f"Texto: {message_text}",
        )
        return json.loads(response_text)

    def _responses_request(self, system: str, user: str) -> str:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        payload = {
            "model": self.model,
            "input": [
                {"role": "system", "content": [{"type": "input_text", "text": system}]},
                {"role": "user", "content": [{"type": "input_text", "text": user}]},
            ],
        }
        response = self.client.post(
            "https://api.openai.com/v1/responses",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        chunks = []
        for output in data.get("output", []):
            for content in output.get("content", []):
                text = content.get("text")
                if text:
                    chunks.append(text)
        if not chunks and isinstance(data.get("output_text"), str):
            chunks.append(data["output_text"])
        if not chunks:
            raise RuntimeError("OpenAI response did not include text output")
        return "\n".join(chunks)

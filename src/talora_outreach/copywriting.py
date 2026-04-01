from __future__ import annotations

from dataclasses import dataclass

from talora_outreach.models import LeadRecord


@dataclass(slots=True)
class CopyBundle:
    subject: str
    body_initial: str
    body_followup_1: str


class CopyService:
    def __init__(self, openai_client=None):
        self.openai_client = openai_client

    def generate(self, lead: LeadRecord) -> CopyBundle:
        if self.openai_client and self.openai_client.enabled:
            try:
                payload = self.openai_client.generate_copy(lead)
                return CopyBundle(
                    subject=payload["subject"].strip(),
                    body_initial=payload["body_initial"].strip(),
                    body_followup_1=payload["body_followup_1"].strip(),
                )
            except Exception:
                pass
        return fallback_copy(lead)

def fallback_copy(lead: LeadRecord) -> CopyBundle:
    business = lead.business_name or "su equipo"
    service_hint = ""
    if lead.booking_signals:
        service_hint = f" Vi que hoy ya ofrecen algo de agenda/reservas ({', '.join(lead.booking_signals[:2])})."
    subject = f"{business}: menos tiempo operativo en WhatsApp"
    body_initial = (
        f"Hola, ¿cómo va?\n\n"
        f"Soy del equipo de Talora. Ayudamos a negocios que toman turnos por WhatsApp a automatizar lo repetitivo: "
        f"mostrar disponibilidad, reservar, reprogramar y cancelar, usando Google Calendar como fuente de verdad.{service_hint}\n\n"
        f"La idea no es sacar el control humano, sino bajar el tiempo manual del frente/recepción para que el equipo se enfoque en atender mejor y vender más.\n\n"
        f"Si querés, te cuento en un mail corto cómo lo aplicaríamos en {business}.\n\n"
        f"Saludos,"
    )
    body_followup_1 = (
        f"Hola, vuelvo sobre esto por si se te pasó.\n\n"
        f"En Talora estamos resolviendo por WhatsApp consultas de disponibilidad, reservas y reprogramaciones sin tocar la operación actual del negocio.\n\n"
        f"Si te interesa, respondeme este mail y te mando un ejemplo concreto para {business}.\n\n"
        f"Saludos,"
    )
    return CopyBundle(subject=subject, body_initial=body_initial, body_followup_1=body_followup_1)


def truncate_excerpt(text: str, length: int = 240) -> str:
    cleaned = " ".join((text or "").split())
    return cleaned[:length]

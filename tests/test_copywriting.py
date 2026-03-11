from talora_outreach.copywriting import fallback_copy
from talora_outreach.models import LeadRecord


def test_fallback_copy_contains_talora_value_prop():
    lead = LeadRecord(lead_id="1", business_name="Studio Norte", booking_signals=["turnos"])
    bundle = fallback_copy(lead)
    assert "Talora" in bundle.body_initial
    assert "Google Calendar" in bundle.body_initial
    assert "respondeme" in bundle.body_followup_1.lower()

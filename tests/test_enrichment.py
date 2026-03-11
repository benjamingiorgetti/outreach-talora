from talora_outreach.enrichment import detect_booking_signals, extract_emails_from_html


def test_extract_emails_from_mailto_and_visible_text():
    html = '<html><body><a href="mailto:Turnos@Salon.com">Mail</a><p>Escribinos a hola@salon.com</p></body></html>'
    emails = extract_emails_from_html(html)
    assert emails == ["hola@salon.com", "turnos@salon.com"]


def test_detect_booking_signals():
    text = "Reservá tu turno por WhatsApp y agendá online"
    assert set(detect_booking_signals(text)) == {"reservá", "whatsapp", "agendá"}

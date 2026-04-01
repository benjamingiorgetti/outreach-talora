# Talora Outreach MVP

Servicio Python greenfield para correr un MVP de outbound por email orientado a negocios locales de belleza en CABA/GBA.

## Qué incluye
- Discovery oficial con `Google Places API (New)`.
- Enrichment de sitio oficial para extraer emails visibles y señales de agenda.
- CRM operativo en `Google Sheets`.
- Envío, follow-ups y webhooks con `AgentMail`.
- Generación de copy y análisis de replies con `OpenAI`, con fallback determinista.
- Booking-aware replies: propuesta de slots, confirmación exacta y alta en `Google Calendar`.
- App `FastAPI` con `GET /health`, `POST /webhooks/agentmail` y endpoints internos mínimos de booking.

## Estructura
- `src/talora_outreach/app.py`: app HTTP.
- `src/talora_outreach/jobs/`: jobs ejecutables.
- `src/talora_outreach/clients/`: wrappers para Places, Sheets, AgentMail y OpenAI.
- `tests/`: pruebas unitarias e integración liviana.

## Variables de entorno
- `GOOGLE_PLACES_API_KEY`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_JSON` (JSON inline o path a archivo)
- `GOOGLE_CALENDAR_ID`
- `AGENTMAIL_API_KEY`
- `AGENTMAIL_INBOX_ID`
- `AGENTMAIL_WEBHOOK_SECRET`
- `APP_BASE_URL`
- `OPENAI_API_KEY` opcional
- `OPENAI_MODEL` opcional, default `gpt-4.1-mini`
- `BOOKING_TIMEZONE` opcional, default `America/Argentina/Buenos_Aires`
- `BOOKING_DURATION_MINUTES` opcional, default `30`
- `BOOKING_HORIZON_DAYS` opcional, default `7`
- `BOOKING_SLOT_COUNT` opcional, default `3`
- `REPLY_CONFIDENCE_THRESHOLD` opcional, default `0.85`
- `AUTO_REPLY_ENABLED` opcional, default `true`
- `AUTO_BOOKING_ENABLED` opcional, default `true`
- `FORCE_MANUAL_REVIEW` opcional, default `false`

## Instalación
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .[dev]
```

## Comandos
```bash
python -m talora_outreach.jobs.preflight --target google
python -m talora_outreach.jobs.bootstrap_crm
python -m talora_outreach.jobs.discovery --max-results-per-query 10
python -m talora_outreach.jobs.generate_copy --limit 25
python -m talora_outreach.jobs.smoke_test --keyword peluquería --zone Palermo --max-results 5 --copy-limit 5
python -m talora_outreach.jobs.send_queue --limit 10
python -m talora_outreach.jobs.followups --limit 10
python -m talora_outreach.jobs.demo_scenario --json
python -m talora_outreach.jobs.debug_report --lead-id lead-123
uvicorn talora_outreach.app:app --reload
```

## Phase 1
- `python -m talora_outreach.jobs.preflight --target google`: valida env de Google y fuerza el schema inicial en la sheet.
- `python -m talora_outreach.jobs.preflight --target agentmail`: valida env de AgentMail e intenta alcanzar el inbox configurado.
- `python -m talora_outreach.jobs.bootstrap_crm`: asegura tabs y defaults en la sheet real.
- `python -m talora_outreach.jobs.smoke_test`: corre el smoke test del lado Google (`discovery + generate_copy`) y deja listo el paso manual de aprobación/envío.

## Railway
- Se incluye `railway.json` con comando de arranque y healthcheck para `Phase 1`.
- Start command:
```bash
uvicorn talora_outreach.app:app --host 0.0.0.0 --port $PORT
```

## Sheets
El servicio crea/valida estas tabs:
- `Leads`
- `Searches`
- `Templates`
- `Logs`
- `Settings`
- `Threads`
- `Messages`
- `Bookings`

`approve_send` usa `YES` o vacío. El job de envío normaliza `YES -> approved -> sent`.

## Internal endpoints
- `POST /internal/bookings/propose-slots`
- `POST /internal/bookings/confirm`
- `GET /internal/leads/{lead_id}`
- `GET /internal/debug/leads/{lead_id}`

## Fixture capture workflow
1. Capturá un payload real de AgentMail o Google Calendar fuera del repo.
2. Sanitizalo con:
```bash
python -m talora_outreach.jobs.sanitize_fixture --input raw.json --output tests/fixtures/agentmail_message_received_real.json --kind agentmail_webhook
```
3. Repetí lo mismo para bounce, event insert y freebusy.
4. Corré `pytest` y validá que los replay tests sigan verdes.

Los fixtures en `tests/fixtures/` deben reemplazarse por capturas reales sanitizadas antes de considerar rollout real.

## Operator debug
- API: `GET /internal/debug/leads/{lead_id}`
- CLI:
```bash
python -m talora_outreach.jobs.debug_report --lead-id lead-123
```

## Notas operativas
- El dominio de envío esperado es `outreach.talora.vip`.
- El volumen inicial se limita a `20` envíos por día por default.
- Sólo se envía a emails visibles en el sitio oficial del negocio.
- Si OpenAI no está configurado, el sistema sigue funcionando con templates y heurísticas.
- El booking automático sólo avanza con `confidence >= 0.85`; entre `0.75` y `0.84` cae a `manual_review`.

## Kill switches
- `AUTO_REPLY_ENABLED=false`: clasifica y persiste inbound, pero no manda replies automáticos ni propuestas de slots.
- `AUTO_BOOKING_ENABLED=false`: puede proponer slots, pero no crea eventos en Calendar.
- `FORCE_MANUAL_REVIEW=true`: todo inbound no terminal cae en `manual_review`.

## Production readiness
No considerarlo listo para producción hasta cumplir todo esto:
- `pytest` completo en un entorno con dependencias reales
- al menos un payload real de `message.received` archivado como fixture
- al menos una confirmación real de slot archivada como fixture
- al menos un payload real de `message.bounced` archivado como fixture
- al menos una respuesta real de `freebusy` archivada como fixture
- validación de `booking_attempt_token` en `extendedProperties.private` de Calendar
- prueba manual de los tres kill switches
- piloto chico de `5-10` leads máximo
- replay de webhook sin duplicar bookings ni eventos
- confirmación ambigua que termine en `manual_review`

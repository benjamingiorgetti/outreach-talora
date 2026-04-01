# Talora Outreach MVP - Runbook

## Objetivo
Poner operativo el MVP de outreach de Talora para correr un ciclo real:
`discovery -> enrichment -> review -> send -> follow-up -> reply detection -> slot proposal -> booking`

## Stack
- Discovery: `Google Places API (New)`
- CRM: `Google Sheets`
- Mail infra: `AgentMail`
- App / webhooks: `FastAPI`
- Copy / clasificación: `OpenAI` opcional, con fallback local
- Booking: `Google Calendar`

## 1. Prerrequisitos
- Dominio o subdominio listo: `outreach.talora.vip`
- Proyecto de `Google Cloud`
- Cuenta de `AgentMail`
- Un host público para FastAPI
- Python `3.11+`

## 2. Google Cloud
### APIs a habilitar
- `Places API (New)`
- `Google Sheets API`

### Credenciales
- Crear una API key para Places
- Crear una `service account`
- Descargar el JSON o guardar la ruta absoluta del archivo
- Compartir la Google Sheet con el email de la service account como editor

## 3. Google Sheet
Crear una spreadsheet y asegurarse de que el servicio pueda crear o validar estas tabs:
- `Leads`
- `Searches`
- `Templates`
- `Logs`
- `Settings`
- `Threads`
- `Messages`
- `Bookings`

### Recomendación operativa
- Crear una spreadsheet nueva sólo para este MVP
- Guardar el `spreadsheet_id`
- En `Templates`, dejar al menos una fila manual con el nombre de template que quieran usar como referencia futura

## 4. AgentMail
### Setup mínimo
- Crear o identificar un inbox real
- Configurar `outreach.talora.vip` como dominio custom
- Completar todos los DNS records que pida AgentMail
- Esperar verificación de dominio antes de enviar nada real

### Webhook
Crear webhook para estos eventos:
- `message.received`
- `message.sent`
- `message.delivered`
- `message.bounced`
- `message.complained`
- `message.rejected`

### URL del webhook
- `POST {APP_BASE_URL}/webhooks/agentmail`

Guardar:
- `AGENTMAIL_API_KEY`
- `AGENTMAIL_INBOX_ID`
- `AGENTMAIL_WEBHOOK_SECRET`

## 5. Variables de entorno
Copiar `.env.example` a `.env` y completar:
```bash
cp .env.example .env
```

Variables mínimas obligatorias:
- `GOOGLE_PLACES_API_KEY`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_JSON`
- `GOOGLE_CALENDAR_ID`
- `AGENTMAIL_API_KEY`
- `AGENTMAIL_INBOX_ID`
- `AGENTMAIL_WEBHOOK_SECRET`
- `APP_BASE_URL`

Opcional:
- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `BOOKING_TIMEZONE`
- `BOOKING_DURATION_MINUTES`
- `BOOKING_HORIZON_DAYS`
- `BOOKING_SLOT_COUNT`
- `REPLY_CONFIDENCE_THRESHOLD`
- `AUTO_REPLY_ENABLED`
- `AUTO_BOOKING_ENABLED`
- `FORCE_MANUAL_REVIEW`

## 6. Instalación local
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## 7. Levantar la app
```bash
. .venv/bin/activate
uvicorn talora_outreach.app:app --host 0.0.0.0 --port 8000
```

### Healthcheck
```bash
curl http://localhost:8000/health
```

Respuesta esperada:
```json
{"status":"ok","places_configured":true,"agentmail_configured":false,"webhook_configured":false}
```

## 8. Jobs operativos
### Preflight Google
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.preflight --target google
```

### Bootstrap CRM
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.bootstrap_crm
```

### Discovery
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.discovery --max-results-per-query 10
```

### Generación de copy
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.generate_copy --limit 25
```

### Envío de aprobados
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.send_queue --limit 10
```

### Follow-ups
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.followups --limit 10
```

### Smoke test Google-side
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.smoke_test --keyword peluquería --zone Palermo --max-results 5 --copy-limit 5
```

### Demo scenario 100% local
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.demo_scenario --json
```

### Debug report
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.debug_report --lead-id lead-123
```

## 9. Secuencia operativa recomendada
### Primer smoke test
- Correr discovery sobre una sola keyword y zona
- Verificar que entren leads con website en la tab `Leads`
- Correr `generate_copy`
- Revisar manualmente `contact_email`, `subject_initial`, `body_initial`, `body_followup_1`
- Marcar `approve_send=YES` sólo en `1-3` leads
- Correr `send_queue`
- Verificar en Sheet:
  - `status=sent`
  - `sent_at`
  - `followup_due_at`
  - `thread_id`
- Responder desde un inbox de prueba para validar webhook y clasificación

### Operación normal diaria
- Correr `discovery`
- Correr `generate_copy`
- Revisar Sheet
- Aprobar leads manualmente
- Dejar que `send_queue` procese
- Ejecutar `followups` periódicamente
- Revisar `Messages` y `Bookings` para replies ambiguos o casos en `manual_review`

### Booking semi-automático
- Si una respuesta interesada llega con `confidence >= 0.85`, el sistema propone slots automáticamente
- Si la respuesta confirma exactamente uno de los slots ofrecidos, crea el evento en Calendar
- Si la confianza cae entre `0.75` y `0.84`, el lead pasa a `manual_review`
- Si la respuesta es ambigua o el slot no coincide exactamente, revisar manualmente antes de reintentar

### Kill switches
- `AUTO_REPLY_ENABLED=false`: frena propuestas de slots y confirmaciones por email, pero sigue registrando y clasificando replies
- `AUTO_BOOKING_ENABLED=false`: permite detectar interés y hasta proponer slots, pero no crea eventos en Calendar
- `FORCE_MANUAL_REVIEW=true`: cualquier inbound no terminal va a `manual_review`

### Endpoints internos útiles
- `POST /internal/bookings/propose-slots`
- `POST /internal/bookings/confirm`
- `GET /internal/leads/{lead_id}`
- `GET /internal/debug/leads/{lead_id}`

### Captura y sanitización de payloads reales
Cuando llegue el primer webhook real o el primer event insert real:
1. Guardar el payload crudo fuera del repo
2. Sanitizarlo con:
```bash
. .venv/bin/activate
python -m talora_outreach.jobs.sanitize_fixture --input raw.json --output tests/fixtures/agentmail_message_received_real.json --kind agentmail_webhook
```
3. Repetir para:
   - `agentmail_message_bounced_real.json`
   - `google_calendar_event_insert_real.json`
   - `google_calendar_freebusy_real.json`
4. Correr `pytest` otra vez con esos fixtures

## 10. Schedulers sugeridos
Mientras sea MVP, alcanza con cron.

### Frecuencias sugeridas
- `discovery`: 1 vez por día
- `generate_copy`: cada 2-4 horas
- `send_queue`: cada 15 minutos
- `followups`: cada 15 minutos

### Timezone
- `America/Argentina/Buenos_Aires`

## 11. Deliverability
- Si el dominio es nuevo, arrancar con `5-10` emails por día
- No escalar hasta medir:
  - bounce rate
  - complaint rate
  - reply rate
- No enviar a emails que no estén visibles en el sitio oficial
- No cambiar el copy hacia claims agresivos antes del primer aprendizaje real

## 12. Troubleshooting
### `/health` devuelve `boot_error`
- Faltan variables de entorno al importar la app
- Revisar `.env`
- Validar `GOOGLE_SERVICE_ACCOUNT_JSON`

### Google Places devuelve `403`
- API no habilitada
- API key inválida o restringida de más
- Billing no configurado en Google Cloud

### Google Sheets no escribe
- `GOOGLE_SHEETS_SPREADSHEET_ID` incorrecto
- Service account sin permisos sobre la sheet
- JSON de credenciales inválido

### AgentMail devuelve `401`
- `AGENTMAIL_API_KEY` inválida
- Token vencido o mal copiado

### AgentMail devuelve `422`
- Payload inválido
- Inbox incorrecto
- Dominio no verificado

### El webhook no llega
- `APP_BASE_URL` no es pública
- El endpoint configurado en AgentMail no coincide
- El deploy no expone `POST /webhooks/agentmail`

### Replies no actualizan el lead
- `thread_id` no coincide con el guardado en Sheets
- La firma Svix falla
- El evento llegó, pero el payload no trae el thread esperado

### Hay riesgo de doble booking
- Revisar si `booking_attempt_token` cambió entre propuesta y confirmación
- Confirmar que el reply hace match exacto con uno de los `proposed_slots_json`
- Verificar que el thread no tenga ya un `calendar_event_id`

### Cómo frenar rápido
- Para cortar respuestas automáticas sin apagar el sistema: `AUTO_REPLY_ENABLED=false`
- Para cortar altas en Calendar pero mantener clasificación: `AUTO_BOOKING_ENABLED=false`
- Para mandar todo a revisión humana: `FORCE_MANUAL_REVIEW=true`

### OpenAI falla
- El MVP sigue funcionando con fallback
- Revisar `OPENAI_API_KEY`
- Si no hay key, no bloquear la operación

## 13. Rollback simple
Si algo sale mal:
- Pausar cron de `send_queue`
- Pausar cron de `followups`
- Dejar activo sólo `discovery` y `generate_copy` si hace falta
- Hacer review manual en Sheet
- No seguir enviando hasta entender el error

## 14. Criterio de “MVP funcional y práctico”
Considerar el MVP operativo cuando se cumpla todo esto:
- Discovery inserta leads reales en Sheets
- Generate copy deja leads listos para review
- Un lead aprobado se envía de verdad por AgentMail
- El webhook marca al menos un evento real
- Un reply humano o bounce actualiza el lead correctamente
- El equipo puede correr el ciclo sin tocar código

## 15. Production readiness checklist
- `pytest` completo en entorno con dependencias reales
- al menos un fixture con payload real de `message.received`
- al menos un fixture con payload real de `message.bounced`
- al menos un fixture con confirmación real de slot
- al menos un fixture con `freebusy` real
- validación manual de `extendedProperties.private.booking_attempt_token`
- prueba manual de replay de webhook sin duplicar side effects
- prueba manual de `AUTO_REPLY_ENABLED=false`
- prueba manual de `AUTO_BOOKING_ENABLED=false`
- prueba manual de `FORCE_MANUAL_REVIEW=true`
- piloto de `5-10` leads máximo antes de cualquier volumen mayor

## 16. Secuencia exacta del piloto de 5 leads
1. Confirmar:
   - `AUTO_REPLY_ENABLED=true`
   - `AUTO_BOOKING_ENABLED=true`
   - `FORCE_MANUAL_REVIEW=false`
2. Usar una sola inbox real y un solo Calendar real
3. Cargar `5` leads máximo
4. Revisar copy manualmente antes de enviar
5. Enviar primero `1` lead, no los `5`
6. Probar estos casos:
   - reply interesado
   - reply ambiguo
   - reply no interesado
   - confirmación exacta de slot
7. Después de cada evento revisar:
   - `Leads`
   - `Threads`
   - `Messages`
   - `Bookings`
   - `GET /internal/debug/leads/{lead_id}` o `jobs.debug_report`
8. Rejugar el fixture sanitizado para simular webhook duplicado
9. Si algo se ve raro:
   - `AUTO_BOOKING_ENABLED=false`
   - si sigue dudoso, `AUTO_REPLY_ENABLED=false`
   - si sigue dudoso, `FORCE_MANUAL_REVIEW=true`

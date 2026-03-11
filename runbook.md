# Talora Outreach MVP - Runbook

## Objetivo
Poner operativo el MVP de outreach de Talora para correr un ciclo real:
`discovery -> enrichment -> review -> send -> follow-up -> reply detection`

## Stack
- Discovery: `Google Places API (New)`
- CRM: `Google Sheets`
- Mail infra: `AgentMail`
- App / webhooks: `FastAPI`
- Copy / clasificación: `OpenAI` opcional, con fallback local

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
- `AGENTMAIL_API_KEY`
- `AGENTMAIL_INBOX_ID`
- `AGENTMAIL_WEBHOOK_SECRET`
- `APP_BASE_URL`

Opcional:
- `OPENAI_API_KEY`
- `OPENAI_MODEL`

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

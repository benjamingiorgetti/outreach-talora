# Talora Outreach MVP

Servicio Python greenfield para correr un MVP de outbound por email orientado a negocios locales de belleza en CABA/GBA.

## Qué incluye
- Discovery oficial con `Google Places API (New)`.
- Enrichment de sitio oficial para extraer emails visibles y señales de agenda.
- CRM operativo en `Google Sheets`.
- Envío, follow-ups y webhooks con `AgentMail`.
- Generación de copy y clasificación de replies con `OpenAI`, con fallback determinista.
- App `FastAPI` con `GET /health` y `POST /webhooks/agentmail`.

## Estructura
- `src/talora_outreach/app.py`: app HTTP.
- `src/talora_outreach/jobs/`: jobs ejecutables.
- `src/talora_outreach/clients/`: wrappers para Places, Sheets, AgentMail y OpenAI.
- `tests/`: pruebas unitarias e integración liviana.

## Variables de entorno
- `GOOGLE_PLACES_API_KEY`
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_JSON` (JSON inline o path a archivo)
- `AGENTMAIL_API_KEY`
- `AGENTMAIL_INBOX_ID`
- `AGENTMAIL_WEBHOOK_SECRET`
- `APP_BASE_URL`
- `OPENAI_API_KEY` opcional
- `OPENAI_MODEL` opcional, default `gpt-4.1-mini`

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

`approve_send` usa `YES` o vacío. El job de envío normaliza `YES -> approved -> sent`.

## Notas operativas
- El dominio de envío esperado es `outreach.talora.vip`.
- El volumen inicial se limita a `20` envíos por día por default.
- Sólo se envía a emails visibles en el sitio oficial del negocio.
- Si OpenAI no está configurado, el sistema sigue funcionando con templates y heurísticas.

# Talora Outreach MVP - Phase 1 (Primeras 48 horas)

## Objetivo
Cerrar la base mínima para correr el primer smoke test real del MVP.

Al final de esta fase tiene que existir este loop mínimo:
`Google Places -> Google Sheets -> review manual -> AgentMail send -> webhook -> update en Sheets`

## Resultado esperado al terminar
- `Google Cloud` configurado
- `Google Sheets` real conectada
- `AgentMail` real conectado con `outreach.talora.vip`
- app pública con webhook funcionando
- primer envío real a `1-3` leads aprobados
- al menos un evento real reflejado en Sheets

## Regla de la fase
- No abrir features nuevas
- No optimizar nada antes del smoke test
- No subir volumen
- Si algo falla, arreglar el wiring, no rediseñar el producto

## Día 1 - Infra + CRM

### Bloque 1: Google Cloud
#### Objetivo
Tener credenciales reales para discovery y escritura en Sheets.

#### Tareas
- Crear proyecto `talora-outreach-mvp`
- Activar billing
- Habilitar:
  - `Places API (New)`
  - `Google Sheets API`
- Crear API key para Places
- Restringir la key a `Places API (New)`
- Crear `service account`
- Descargar JSON de la `service account`

#### Deliverables
- `GOOGLE_PLACES_API_KEY`
- archivo o contenido para `GOOGLE_SERVICE_ACCOUNT_JSON`

#### Done cuando
- La key funciona
- La service account existe y el JSON está guardado fuera del repo

### Bloque 2: Google Sheet real
#### Objetivo
Tener el CRM real donde el sistema va a operar.

#### Tareas
- Crear una spreadsheet nueva sólo para este MVP
- Copiar el `spreadsheet_id`
- Compartir la sheet con la `service account` como `Editor`
- Completar `.env` con:
  - `GOOGLE_PLACES_API_KEY`
  - `GOOGLE_SHEETS_SPREADSHEET_ID`
  - `GOOGLE_SERVICE_ACCOUNT_JSON`
- Correr localmente el servicio o un job que fuerce `ensure_schema`
- Comando recomendado:
```bash
python -m talora_outreach.jobs.bootstrap_crm
```
- Verificar que existan tabs:
  - `Leads`
  - `Searches`
  - `Templates`
  - `Logs`
  - `Settings`

#### Deliverables
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- sheet real funcional
- `.env` completo para la parte Google

#### Done cuando
- El proyecto escribe en la sheet real sin errores
- `Settings` aparece cargado

### Bloque 3: Verificación local mínima
#### Objetivo
Confirmar que la app arranca con credenciales reales.

#### Tareas
- Activar `.venv`
- Levantar:
```bash
uvicorn talora_outreach.app:app --host 0.0.0.0 --port 8000
```
- Probar:
```bash
curl http://localhost:8000/health
```
- Validar Google antes del primer discovery:
```bash
python -m talora_outreach.jobs.preflight --target google
```
- Correr un discovery pequeño:
```bash
python -m talora_outreach.jobs.discovery --keywords peluquería --zones Palermo --max-results-per-query 5
```

#### Deliverables
- app local levantada
- primeros leads reales insertados o error concreto identificado

#### Done cuando
- `Leads` recibe resultados reales o ya sabemos exactamente qué credencial está mal

## Día 2 - AgentMail + webhook + smoke test

### Bloque 4: AgentMail real
#### Objetivo
Tener el canal de envío real listo para usar.

#### Tareas
- Crear o identificar inbox productivo en AgentMail
- Configurar `outreach.talora.vip` como dominio custom
- Crear los DNS records requeridos
- Esperar la verificación del dominio
- Obtener:
  - `AGENTMAIL_API_KEY`
  - `AGENTMAIL_INBOX_ID`
  - `AGENTMAIL_WEBHOOK_SECRET`
- Completar `.env` con esos valores

#### Deliverables
- inbox real
- dominio verificado
- `.env` completo para AgentMail

#### Done cuando
- AgentMail queda listo para enviar desde `outreach.talora.vip`

### Bloque 5: URL pública + webhook
#### Objetivo
Cerrar el loop de eventos reales hacia la app.

#### Tareas
- Publicar la app en un host simple o exponerla temporalmente con URL pública
- Definir `APP_BASE_URL`
- Configurar webhook en AgentMail con:
  - `message.received`
  - `message.sent`
  - `message.delivered`
  - `message.bounced`
  - `message.complained`
  - `message.rejected`
- Verificar que el endpoint sea:
  - `POST {APP_BASE_URL}/webhooks/agentmail`
- Confirmar que Svix firma correctamente

#### Deliverables
- URL pública
- webhook creado en AgentMail
- `APP_BASE_URL` cargado en `.env`

#### Done cuando
- La app recibe al menos un evento real o de prueba firmado correctamente

### Bloque 6: Smoke test real de punta a punta
#### Objetivo
Probar el loop completo con volumen controlado.

#### Tareas
- Correr discovery con `1` keyword y `1` zona
- O usar el smoke test guiado:
```bash
python -m talora_outreach.jobs.smoke_test --keyword peluquería --zone Palermo --max-results 5 --copy-limit 5
```
- Si preferís los pasos separados, correr:
```bash
python -m talora_outreach.jobs.generate_copy --limit 5
```
- Revisar manualmente `5` leads en Sheets
- Marcar `approve_send=YES` en `1-3` leads
- Correr:
```bash
python -m talora_outreach.jobs.send_queue --limit 3
```
- Verificar en `Leads`:
  - `status=sent`
  - `sent_at`
  - `followup_due_at`
  - `thread_id`
  - `last_event`
- Responder a uno de esos mails desde un inbox de prueba
- Confirmar que el webhook actualiza:
  - `reply_class`
  - `reply_excerpt`
  - `status`

#### Deliverables
- primer envío real
- primer thread real
- primer evento real en Sheets

#### Done cuando
- El pipeline completo funciona al menos una vez de punta a punta

## Checklist final de la fase
- [ ] `GOOGLE_PLACES_API_KEY` real
- [ ] `GOOGLE_SERVICE_ACCOUNT_JSON` real
- [ ] `GOOGLE_SHEETS_SPREADSHEET_ID` real
- [ ] `AGENTMAIL_API_KEY` real
- [ ] `AGENTMAIL_INBOX_ID` real
- [ ] `AGENTMAIL_WEBHOOK_SECRET` real
- [ ] `APP_BASE_URL` real
- [ ] Sheet escribiendo
- [ ] dominio verificado en AgentMail
- [ ] webhook funcionando
- [ ] al menos un lead enviado
- [ ] al menos un evento real reflejado en Sheets

## Bloqueadores típicos
- Billing no activado en Google Cloud
- API key de Places mal restringida
- service account sin acceso a la sheet
- dominio no verificado en AgentMail
- webhook no accesible públicamente
- `thread_id` no persistido correctamente en el primer envío

## Si algo falla
- No seguir con volumen
- No tocar copy primero
- Corregir en este orden:
  1. credenciales
  2. sheet
  3. inbox y dominio
  4. webhook
  5. smoke test

## Qué NO hacer en esta fase
- No agregar nuevas columnas
- No rediseñar el parser todavía
- No sumar Place Details salvo que Text Search falle claramente
- No escalar a más zonas o keywords antes del primer envío real
- No automatizar cron todavía si el smoke test manual no pasó

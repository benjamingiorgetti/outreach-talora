# Talora Outreach MVP - Execution Board

## Contexto
- ICP: `salones y estética` en `CABA + GBA`
- Canal: `email outbound`
- Discovery: `Google Places API + sitio oficial`
- CRM: `Google Sheets`
- Mail infra: `AgentMail`
- Dominio de envío: `outreach.talora.vip`
- Estado actual: base de código implementada, tests locales pasando, falta wiring real con servicios, credenciales, deploy y operación
- Objetivo inmediato: dejar operativo el loop `discovery -> enrichment -> review -> send -> follow-up -> reply detection`

## Riesgos Principales
- Lo más riesgoso no es el código: es `configuración real + deliverability + wiring externo`
- El MVP puede correr sin `OpenAI`, pero no sin:
  - `Google Places`
  - `Google Sheets`
  - `AgentMail`
  - dominio y webhook públicos
- No meter features nuevas antes de hacer pasar un primer ciclo real con pocos leads

## Doing
- [ ] Configurar `Google Cloud` y habilitar `Places API (New)` y `Sheets API`
- [ ] Crear service account y compartir la Google Sheet con esa cuenta
- [ ] Crear la spreadsheet real con tabs `Leads`, `Searches`, `Templates`, `Logs`, `Settings`
- [ ] Configurar `AgentMail` con inbox real y dominio `outreach.talora.vip`
- [ ] Configurar DNS del subdominio para envío y verificación del dominio en AgentMail
- [ ] Definir `AGENTMAIL_WEBHOOK_SECRET`, `AGENTMAIL_INBOX_ID` y demás env vars reales
- [ ] Levantar una URL pública para `POST /webhooks/agentmail`
- [ ] Ejecutar primer smoke test real de punta a punta con `1-3` leads manualmente aprobados

## To do

### Infra y credenciales
- [ ] Crear proyecto de `Google Cloud` dedicado al MVP
- [ ] Restringir API key de Places por IP/origen si aplica
- [ ] Guardar credenciales en `.env` o secret manager del entorno de deploy
- [ ] Elegir entorno de deploy simple para FastAPI: `VPS`, `Railway`, `Render` o `Fly.io`
- [ ] Configurar cron o scheduler para:
  - [ ] discovery diario
  - [ ] generate_copy periódico
  - [ ] send_queue cada `15 min`
  - [ ] followups cada `15 min`
- [ ] Definir zona horaria operativa para jobs: `America/Argentina/Buenos_Aires`

### Operación de Google Sheets
- [ ] Crear headers exactos en `Leads`
- [ ] Cargar defaults reales en `Settings`
- [ ] Agregar una fila de ejemplo en `Templates`
- [ ] Validar permisos de lectura/escritura del service account
- [ ] Validar que `approve_send=YES` sea el único gatillo de envío
- [ ] Definir quién será el `owner` por default en nuevos leads

### AgentMail real
- [ ] Crear o validar inbox productivo
- [ ] Confirmar que el sender use `outreach.talora.vip`, no `@agentmail.to`
- [ ] Crear o validar webhook en AgentMail con eventos:
  - [ ] `message.received`
  - [ ] `message.sent`
  - [ ] `message.delivered`
  - [ ] `message.bounced`
  - [ ] `message.complained`
  - [ ] `message.rejected`
- [ ] Probar verificación de firma Svix con request real
- [ ] Verificar reply threading real con un inbox de prueba
- [ ] Confirmar soporte real de labels usados por el flujo

### Discovery y calidad de leads
- [ ] Ajustar lista inicial de keywords según resultados reales
- [ ] Ajustar zonas iniciales según densidad de negocios y calidad de sitios
- [ ] Revisar si `Text Search` alcanza o si conviene complementar con Place Details
- [ ] Agregar filtros suaves por categoría para evitar falsos positivos
- [ ] Validar que no entren negocios sin website
- [ ] Validar que la deduplicación no genere duplicados por dominios con redirects
- [ ] Revisar si conviene excluir marketplaces y agregadores de reservas

### Enrichment y parsing
- [ ] Probar extracción real en sitios argentinos comunes
- [ ] Mejorar soporte para emails ofuscados o renderizados raro, pero sólo si siguen siendo visibles públicamente
- [ ] Revisar páginas extras útiles:
  - [ ] `/faq`
  - [ ] `/nosotros`
  - [ ] `/book-online`
- [ ] Afinar `booking_signals` para bajar falsos positivos
- [ ] Guardar mejor evidencia de por qué un lead cayó en `weak_fit` o `closed_no_email`

### Copy y templates
- [ ] Reemplazar `Nombre Apellido | Talora` por nombre real del remitente
- [ ] Definir versión final del copy inicial
- [ ] Definir versión final del follow-up 1
- [ ] Agregar subject/body templates en `Templates`
- [ ] Validar tono comercial con `5-10` ejemplos reales
- [ ] Revisar claims para que no suenen agresivos ni humo
- [ ] Agregar una variante de copy para `weak_fit`

### Envío y deliverability
- [ ] Hacer warm-up manual/progresivo del dominio antes de escalar
- [ ] Arrancar con `5-10` emails/día si el dominio es totalmente nuevo
- [ ] Monitorear bounce, complaint y reply rate durante la primera semana
- [ ] Agregar stop conditions más duras si suben rebotes o complaints
- [ ] Revisar si conviene randomizar un poco más el pacing
- [ ] Validar que no se mande follow-up a leads con eventos terminales tardíos

### Webhooks, clasificación y pipeline
- [ ] Validar payloads reales de AgentMail para cada evento
- [ ] Confirmar que `thread_id` venga en todos los eventos relevantes; si no, resolver lookup alternativo
- [ ] Probar `message.received` con reply humano real
- [ ] Probar `auto reply` real
- [ ] Mejorar heurísticas de clasificación si OpenAI no está activo
- [ ] Definir cómo tratar `respuesta_operativa/consulta`
- [ ] Registrar excerpt y metadata útil para revisión humana

### Hardening técnico
- [ ] Agregar manejo más fino de retries y timeouts HTTP
- [ ] Agregar rate limiting básico por job si hace falta
- [ ] Mejorar logs estructurados
- [ ] Agregar idempotencia en webhooks si AgentMail reintenta
- [ ] Agregar protección contra doble envío si corren dos workers
- [ ] Agregar locking simple para `send_queue`
- [ ] Revisar bootstrap para producción sin fallback silencioso si faltan env vars
- [ ] Agregar healthcheck más útil que valide dependencias opcionalmente

### QA operativa
- [ ] Correr smoke test real de discovery sobre `1` keyword y `1` zona
- [ ] Validar inserción correcta en Sheets
- [ ] Validar generate_copy con `5` leads reales
- [ ] Aprobar manualmente `3` leads y disparar envío real
- [ ] Verificar que `thread_id`, `sent_at` y `followup_due_at` se escriban bien
- [ ] Forzar un follow-up en entorno de prueba con delay corto
- [ ] Responder desde un inbox de prueba y confirmar update de status
- [ ] Simular o capturar un bounce real

### Deploy y runbook
- [ ] Documentar deploy mínimo del servicio
- [ ] Documentar variables de entorno requeridas
- [ ] Documentar secuencia operativa diaria:
  - [ ] correr discovery
  - [ ] correr generate_copy
  - [ ] revisar Sheet
  - [ ] aprobar leads
  - [ ] dejar que send_queue procese
- [ ] Documentar troubleshooting básico:
  - [ ] webhook no llega
  - [ ] Places devuelve `403`
  - [ ] Sheets no escribe
  - [ ] AgentMail devuelve `401/422`
  - [ ] OpenAI falla
- [ ] Documentar rollback simple: pausar jobs y dejar sólo review manual

## Built (not tested)
- [ ] Cliente real de `Google Places API (New)`
- [ ] Cliente real de `Google Sheets API`
- [ ] Cliente real de `AgentMail API`
- [ ] Verificación de webhooks con `Svix`
- [ ] Jobs CLI:
  - [ ] discovery
  - [ ] generate_copy
  - [ ] send_queue
  - [ ] followups
- [ ] App `FastAPI` con `/health` y `/webhooks/agentmail`
- [ ] Generación de copy con `OpenAI API`
- [ ] Fallback determinista de copy
- [ ] Clasificación heurística de replies
- [ ] Dedupe por `maps_url` o `domain + business_name`
- [ ] Extracción de email visible y booking signals desde sitio oficial

## Done
- [x] Estructura greenfield del proyecto Python creada
- [x] `pyproject.toml` y entorno instalable listos
- [x] Modelos, estados y defaults del pipeline definidos
- [x] Schema esperado de Google Sheets definido
- [x] Workflow principal implementado:
  - [x] discovery
  - [x] enrichment
  - [x] copy
  - [x] send
  - [x] follow-up
  - [x] webhook handling
- [x] README base con setup y comandos creado
- [x] Suite de tests local armada
- [x] Tests locales pasando (`14 passed`)
- [x] Confirmación documental de APIs oficiales:
  - [x] `Google Places API (New)`
  - [x] `AgentMail API`
  - [x] `AgentMail webhook verification`

## Notas para el próximo agente
- Arrancá por `Doing`, no por `To do`
- No metas nuevas features hasta cerrar el primer ciclo real con pocos leads
- Si hay que priorizar, el orden correcto es:
  - `credenciales`
  - `Sheet real`
  - `AgentMail real`
  - `webhook público`
  - `smoke test`
- Si OpenAI no está disponible, seguí igual con templates y heurísticas
- Antes de aumentar volumen, validar deliverability con volumen bajo

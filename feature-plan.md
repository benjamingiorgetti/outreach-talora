# Talora Outreach MVP - Feature Plan

## Cómo usar este documento
- Este archivo traduce el board de `todos.md` en un plan concreto por feature.
- La regla es simple: no abrir features nuevas hasta cerrar el primer ciclo real.
- Orden obligatorio de ejecución:
  1. Infra y credenciales
  2. Google Sheets CRM real
  3. AgentMail real
  4. Discovery real
  5. Enrichment y parsing real
  6. Copy y templates
  7. Envío real
  8. Webhooks y reply detection
  9. Follow-up real
  10. Deliverability
  11. Deploy y scheduler
  12. Hardening mínimo
  13. QA operativa final

## Feature 1 - Infra y credenciales
### Objetivo
Tener credenciales reales y un entorno mínimo donde el servicio pueda hablar con Google y luego exponerse públicamente.

### Entradas necesarias
- Cuenta con acceso a `Google Cloud`
- Dominio `talora.vip`
- Decisión de host simple para FastAPI. Default: `Railway` o `Render`

### Tareas
- Crear proyecto `Google Cloud` exclusivo para este MVP
- Activar billing
- Habilitar `Places API (New)`
- Habilitar `Google Sheets API`
- Crear API key para Places y restringirla a la API correcta
- Crear `service account` y descargar el JSON
- Guardar secretos fuera del repo
- Definir cómo cargar secretos:
  - local: `.env`
  - producción: variables del host
- Definir timezone operativa: `America/Argentina/Buenos_Aires`

### Salidas esperadas
- `GOOGLE_PLACES_API_KEY`
- `GOOGLE_SERVICE_ACCOUNT_JSON`
- host elegido para FastAPI
- criterio claro de carga de secrets en local/prod

### Criterio de terminado
Existen valores reales para `GOOGLE_PLACES_API_KEY`, `GOOGLE_SERVICE_ACCOUNT_JSON` y una estrategia definida para `APP_BASE_URL`.

## Feature 2 - Google Sheets CRM real
### Objetivo
Tener una spreadsheet real que actúe como CRM operativo del MVP y que el servicio pueda leer y escribir sin fricción.

### Entradas necesarias
- `service account` creada
- proyecto de Google Cloud listo

### Tareas
- Crear una spreadsheet nueva sólo para este MVP
- Compartir la sheet con la `service account` como editor
- Validar que el servicio cree o verifique estas tabs:
  - `Leads`
  - `Searches`
  - `Templates`
  - `Logs`
  - `Settings`
- Cargar valores reales mínimos en `Settings`
- Definir `owner` por default para nuevos leads
- Agregar una fila de ejemplo en `Templates`
- Verificar manualmente que `approve_send=YES` sea el único gatillo de envío

### Salidas esperadas
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- sheet funcional con tabs correctas
- defaults visibles en `Settings`

### Criterio de terminado
El servicio lee y escribe filas reales en la sheet sin intervención manual en la API.

## Feature 3 - AgentMail real
### Objetivo
Tener el motor de envío real listo para mandar y recibir replies bajo `outreach.talora.vip`.

### Entradas necesarias
- Dominio o subdominio controlado
- cuenta de AgentMail

### Tareas
- Crear o identificar inbox productivo en AgentMail
- Configurar `outreach.talora.vip` como dominio custom
- Crear registros DNS requeridos
- Esperar verificación del dominio
- Confirmar que el remitente final no usa `@agentmail.to`
- Crear webhook en AgentMail con eventos:
  - `message.received`
  - `message.sent`
  - `message.delivered`
  - `message.bounced`
  - `message.complained`
  - `message.rejected`
- Guardar:
  - `AGENTMAIL_API_KEY`
  - `AGENTMAIL_INBOX_ID`
  - `AGENTMAIL_WEBHOOK_SECRET`
- Verificar labels y threading real

### Salidas esperadas
- inbox real
- dominio verificado
- webhook creado
- credenciales listas

### Criterio de terminado
Se puede mandar un mail real desde el inbox usando `outreach.talora.vip` y AgentMail marca el thread correctamente.

## Feature 4 - Discovery real
### Objetivo
Validar que el discovery trae leads útiles y no sólo resultados teóricos.

### Entradas necesarias
- Places API funcionando
- Google Sheet funcional

### Tareas
- Ejecutar `discovery` con una sola keyword y una sola zona
- Validar que Places devuelve negocios con `websiteUri`
- Confirmar que el job no inserta negocios sin website
- Revisar si el resultado coincide con el ICP
- Ajustar keywords iniciales si aparecen falsos positivos obvios
- Ajustar zonas si la calidad es mala
- Evaluar si `Text Search` solo alcanza o si conviene sumar `Place Details` después del primer test
- Revisar si conviene filtrar categorías suaves para evitar ruido

### Salidas esperadas
- leads reales insertados en `Leads`
- primera lista de keywords y zonas ajustada

### Criterio de terminado
El job inserta leads reales y útiles en `Leads` sin duplicados obvios.

## Feature 5 - Enrichment y parsing real
### Objetivo
Validar que el parsing de sitios encuentra emails visibles y señales de agenda en sitios argentinos reales.

### Entradas necesarias
- leads descubiertos con website

### Tareas
- Correr `generate_copy` sobre `5` leads reales
- Revisar extracción de email visible
- Revisar detección de `booking_signals`
- Auditar casos que terminan en `closed_no_email`
- Auditar casos que terminan como `weak_fit`
- Decidir si hace falta sumar páginas extra:
  - `/faq`
  - `/nosotros`
  - `/book-online`
- Registrar patrones de sitios donde hoy falla el parser

### Salidas esperadas
- lista corta de aciertos y fallas reales del parser
- señal clara de si hace falta ampliar páginas candidatas

### Criterio de terminado
Al menos algunos leads pasan de `discovered` a `pending_review` con email correcto y señales de agenda razonables.

## Feature 6 - Copy y templates
### Objetivo
Cerrar un copy realista, serio y aprobable manualmente sin reescritura total.

### Entradas necesarias
- leads enriquecidos con email visible
- remitente real definido

### Tareas
- Reemplazar `Nombre Apellido | Talora` por remitente real
- Revisar el copy inicial generado sobre leads reales
- Revisar el follow-up 1 sobre leads reales
- Ajustar tono para que sea:
  - serio
  - corto
  - sin humo
  - sin claims agresivos
- Definir si OpenAI se mantiene activo o si el flujo inicial usa fallback/template. Default: OpenAI opcional
- Crear una variante explícita para `weak_fit` sólo si ese caso aparece suficiente
- Guardar una referencia manual en `Templates`

### Salidas esperadas
- versión final del email inicial
- versión final del follow-up 1
- remitente real definido

### Criterio de terminado
Hay copy aprobable manualmente para al menos `3` leads reales sin reescritura total.

## Feature 7 - Envío real
### Objetivo
Mandar el primer lote controlado y verificar persistencia correcta en Sheets.

### Entradas necesarias
- AgentMail real funcionando
- leads en `pending_review`
- copy ya revisado

### Tareas
- Marcar `approve_send=YES` en `1-3` leads reales
- Ejecutar `send_queue` manualmente
- Verificar en `Leads`:
  - `status=sent`
  - `sent_at`
  - `followup_due_at`
  - `thread_id`
  - `last_event`
- Confirmar que el límite diario no bloquea el test inicial
- Confirmar que el pacing no introduce comportamientos raros en el test
- Mantener volumen bajo si el dominio es nuevo

### Salidas esperadas
- primer lote real enviado
- thread IDs persistidos

### Criterio de terminado
Al menos un mail real fue enviado, quedó persistido en Sheets y existe thread usable para follow-up.

## Feature 8 - Webhooks y reply detection
### Objetivo
Cerrar el loop de eventos reales desde AgentMail hacia la sheet.

### Entradas necesarias
- app pública disponible
- webhook creado en AgentMail

### Tareas
- Exponer una URL pública para `POST /webhooks/agentmail`
- Probar la verificación Svix con request real
- Confirmar que `message.sent` actualiza `last_event`
- Confirmar que `message.delivered` actualiza `last_event`
- Enviar una respuesta humana desde un inbox de prueba y validar `message.received`
- Confirmar cómo llega `thread_id` en cada payload real
- Si falta `thread_id` en algún evento, definir lookup alternativo por `message_id` antes de cambiar código
- Validar un caso de `auto reply`
- Validar un caso de `bounce`

### Salidas esperadas
- mapping real de payloads AgentMail
- loop reply/bounce -> sheet funcionando

### Criterio de terminado
Un reply humano y un bounce real actualizan correctamente el lead en Sheets.

## Feature 9 - Follow-up real
### Objetivo
Comprobar que el follow-up entra en el mismo hilo y respeta estados terminales.

### Entradas necesarias
- al menos un lead enviado con `thread_id`

### Tareas
- Forzar un test con un lead enviado y `followup_due_at` vencido
- Ejecutar `followups`
- Confirmar que el follow-up entra en el mismo thread
- Confirmar que no se envía si hubo:
  - `reply`
  - `bounce`
  - `complaint`
  - `rejected`
- Revisar si hay eventos tardíos que deberían cortar la secuencia

### Salidas esperadas
- validación real del comportamiento del follow-up

### Criterio de terminado
Existe un follow-up real o de prueba enviado en el mismo hilo y no se dispara sobre leads terminales.

## Feature 10 - Deliverability
### Objetivo
Evitar quemar el dominio antes de tener aprendizaje real.

### Entradas necesarias
- dominio verificado
- primeros envíos realizados

### Tareas
- Arrancar con `5-10` emails por día si el dominio es nuevo
- Medir durante la primera semana:
  - bounce rate
  - complaint rate
  - reply rate
- Si suben rebotes o complaints, pausar `send_queue`
- No tocar volumen ni agresividad de copy antes de revisar métricas
- Evaluar si hace falta endurecer stop conditions después de los primeros envíos

### Salidas esperadas
- política de volumen inicial
- primer tablero manual de métricas simples

### Criterio de terminado
El primer lote no muestra señales rojas severas de deliverability.

## Feature 11 - Deploy y scheduler
### Objetivo
Pasar de ejecución manual a operación repetible mínima.

### Entradas necesarias
- credenciales reales
- webhook funcional

### Tareas
- Elegir host y desplegar FastAPI con variables reales
- Confirmar que `/health` responde correctamente en público
- Configurar scheduler para:
  - `discovery` diario
  - `generate_copy` cada `2-4` horas
  - `send_queue` cada `15 min`
  - `followups` cada `15 min`
- Dejar rollback simple documentado: pausar `send_queue` y `followups` sin apagar discovery/copy

### Salidas esperadas
- app pública operativa
- estrategia clara de jobs periódicos

### Criterio de terminado
La app corre en un host público y los jobs tienen una estrategia clara de ejecución periódica.

## Feature 12 - Hardening mínimo antes de escalar
### Objetivo
Corregir sólo lo que se rompa o se vea riesgoso después del primer uso real.

### Entradas necesarias
- smoke test real ya ejecutado

### Tareas
- Validar si AgentMail reintenta webhooks
- Si reintenta, definir idempotencia antes de subir volumen
- Verificar riesgo de doble envío si hay dos workers corriendo `send_queue`
- Mejorar logging estructurado sólo después del primer smoke test
- Revisar si hacen falta retries y timeouts más finos contra APIs reales
- Evaluar si el fallback silencioso del bootstrap sigue siendo aceptable para prod

### Salidas esperadas
- lista corta de fixes basados en fallas reales

### Criterio de terminado
Existe una lista concreta de mejoras priorizadas por evidencia real, no por hipótesis.

## Feature 13 - QA operativa final
### Objetivo
Confirmar que otra persona puede operar el MVP sin depender del autor original.

### Entradas necesarias
- runbook, `.env.example`, `todos.md` y features anteriores cerradas al nivel mínimo

### Tareas
- Correr smoke test de punta a punta con `1` keyword, `1` zona y `1-3` leads aprobados
- Validar inserción en Sheets
- Validar generación de copy
- Validar envío real
- Validar webhook real
- Validar al menos un reply o bounce
- Confirmar que un operador puede correr el flujo sin tocar código
- Ajustar documentación si aparecen dudas recurrentes

### Salidas esperadas
- evidencia de que el flujo es repetible
- puntos ciegos documentados para siguiente iteración

### Criterio de terminado
El equipo puede repetir el ciclo completo con `runbook.md`, `.env.example` y `todos.md` sin depender del autor original.

## Test Plan Consolidado
- Infra: credenciales válidas, APIs habilitadas, secrets cargados
- Sheets: lectura/escritura real, tabs creadas, columnas correctas
- AgentMail: inbox válido, dominio verificado, webhook configurado
- Discovery: inserta leads con website y sin duplicados obvios
- Enrichment: detecta email visible y señales de agenda en sitios reales
- Send: persiste `thread_id`, `sent_at`, `followup_due_at`
- Webhooks: procesan `received`, `bounced`, `complained`, `rejected`
- Follow-up: usa mismo thread y respeta estados terminales
- Operación: el flujo completo funciona con volumen bajo

## Supuestos y defaults
- No se agregan features nuevas antes del primer ciclo real
- `OpenAI` sigue siendo opcional; fallback local permitido
- Se prioriza `Railway` o `Render` para deploy por simplicidad
- El primer lote real debe ser chico y controlado
- Si aparece una falla real en wiring externo, se corrige antes de entrar a hardening más amplio

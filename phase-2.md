# Talora Outreach MVP - Phase 2 (Después del primer smoke test)

## Objetivo
Pasar de `primer ciclo real funcionando` a `operación mínima estable`, sin escalar prematuramente ni abrir features nuevas.

Esta fase empieza sólo si ya pasó esto:
- discovery real insertó leads
- generate_copy produjo copy usable
- se envió al menos `1` mail real
- AgentMail devolvió al menos `1` evento real
- Sheets reflejó correctamente al menos una actualización de estado

## Resultado esperado al terminar
- volumen bajo pero controlado
- scheduler básico funcionando
- deliverability monitoreada
- webhook/replies estables
- hardening mínimo aplicado sobre fallas reales
- operación diaria repetible por otra persona

## Regla de la fase
- No escalar volumen por ansiedad
- No abrir features nuevas de producto
- No tocar arquitectura por gusto
- Sólo endurecer lo que mostró fragilidad real en `Phase 1`

## Semana 1 - Estabilización operativa

### Bloque 1: Deliverability inicial
#### Objetivo
Proteger `outreach.talora.vip` mientras se obtiene señal real del funnel.

#### Tareas
- Mantener volumen en `5-10` emails/día si el dominio sigue nuevo
- Registrar manualmente por día:
  - cantidad enviada
  - bounce rate
  - complaint rate
  - reply rate
- Revisar si el copy genera señales de spam o rechazo temprano
- Definir umbrales de pausa operativa. Default:
  - si aparecen `complaints`, pausar inmediatamente
  - si bounce rate sube fuerte, pausar antes de subir volumen
- Confirmar que no se envíe follow-up a leads con estados terminales

#### Deliverables
- mini tablero manual de métricas de la primera semana
- decisión explícita de `seguir igual`, `ajustar copy` o `pausar`

#### Done cuando
- Hay al menos varios días de envíos pequeños con métricas observadas y sin señales rojas graves

### Bloque 2: Scheduler mínimo
#### Objetivo
Dejar de correr todo a mano y pasar a una operación repetible básica.

#### Tareas
- Elegir mecanismo de scheduling. Default: `cron` o scheduler del host
- Configurar:
  - `discovery`: 1 vez por día
  - `generate_copy`: cada `2-4` horas
  - `send_queue`: cada `15 min`
  - `followups`: cada `15 min`
- Confirmar timezone del host: `America/Argentina/Buenos_Aires`
- Documentar cómo pausar rápido:
  - `send_queue`
  - `followups`
- Mantener `discovery` y `generate_copy` pausables por separado

#### Deliverables
- jobs periódicos definidos
- mecanismo claro de pausa y reanudación

#### Done cuando
- Los jobs se ejecutan automáticamente con una frecuencia controlada y el equipo sabe frenarlos

### Bloque 3: Deploy más sólido
#### Objetivo
Asegurar que la app pública no dependa de una sesión manual o un túnel temporal.

#### Tareas
- Confirmar el host definitivo. Default: `Railway` o `Render`
- Verificar variables reales en producción
- Confirmar que `/health` responde en público
- Confirmar que el endpoint `POST /webhooks/agentmail` está estable
- Verificar logs básicos del runtime en producción
- Revisar que el deploy sobreviva reinicios simples

#### Deliverables
- app pública estable
- entorno productivo mínimo consistente

#### Done cuando
- El webhook sigue funcionando sin intervención manual y el servicio se recupera de reinicios simples

## Semana 2 - Hardening mínimo guiado por evidencia

### Bloque 4: Webhooks estables e idempotencia
#### Objetivo
Evitar inconsistencias cuando AgentMail reintenta o cuando llegan eventos duplicados.

#### Tareas
- Confirmar con tráfico real si AgentMail reintenta webhooks
- Detectar si se repiten eventos iguales en logs o Sheets
- Si hay repetición, definir idempotencia por evento antes de escalar volumen
- Confirmar si todos los eventos traen `thread_id`
- Si algún evento no lo trae, definir lookup alternativo por `message_id`
- Verificar tratamiento real de:
  - `message.sent`
  - `message.delivered`
  - `message.received`
  - `message.bounced`
  - `message.complained`
  - `message.rejected`

#### Deliverables
- matriz real de payloads AgentMail
- decisión concreta sobre idempotencia

#### Done cuando
- El procesamiento de webhooks deja de ser frágil frente a reintentos o payloads inconsistentes

### Bloque 5: Riesgo de doble envío
#### Objetivo
Evitar que dos corridas de `send_queue` manden dos veces el mismo lead.

#### Tareas
- Revisar si existe superposición entre jobs programados
- Ver si el host puede correr dos workers o dos instancias sin querer
- Validar si el estado actual alcanza como lock o si hace falta un lock más explícito
- Probar mentalmente y con logs el caso:
  - dos ejecuciones del job al mismo tiempo
  - mismo lead con `approve_send=YES`
- Si hay riesgo real, definir `locking simple` antes de subir volumen

#### Deliverables
- decisión explícita sobre locking
- evidencia de si hoy hay o no riesgo de doble envío

#### Done cuando
- El equipo sabe si puede haber doble envío y cómo evitarlo

### Bloque 6: Retries, timeouts y observabilidad mínima
#### Objetivo
Hacer que el sistema falle de forma más entendible sin sobrediseñarlo.

#### Tareas
- Revisar errores reales vistos en `Phase 1`
- Ajustar timeouts si alguna API tardó más de lo esperado
- Definir cuándo reintentar y cuándo fallar rápido:
  - Places
  - Sheets
  - AgentMail
  - OpenAI
- Mejorar logs estructurados sólo donde faltó contexto real
- Asegurar que los errores importantes queden visibles en `Logs` o en logs del host

#### Deliverables
- lista corta de retries/timeouts ajustados
- mejor visibilidad de errores operativos

#### Done cuando
- Las fallas reales tienen suficiente contexto como para resolverse sin adivinar

## Operación diaria mínima

### Bloque 7: Rutina operativa
#### Objetivo
Tener un proceso simple y repetible para operar el MVP sin depender del autor original.

#### Tareas
- Definir rutina diaria mínima:
  - revisar nuevos leads
  - revisar copy generado
  - aprobar pocos leads
  - controlar envíos
  - revisar replies/bounces
- Documentar quién hace qué, aunque sea una sola persona
- Confirmar que el `owner` y la sheet tengan sentido operativo
- Ajustar `Templates` si el equipo corrige copy manualmente seguido

#### Deliverables
- rutina diaria explícita
- operador capaz de correr el flujo sin tocar código

#### Done cuando
- Otra persona puede operar el MVP con `runbook.md`, `todos.md` y la sheet real

### Bloque 8: Criterio para pasar a la siguiente fase
#### Objetivo
No escalar antes de tiempo.

#### Tareas
- Definir si ya hay base para subir volumen o ampliar zonas
- Revisar si ya hay suficientes señales para ajustar:
  - keywords
  - copy
  - filtros de calidad
- Confirmar que no haya problemas abiertos en:
  - deliverability
  - webhook
  - doble envío
  - parsing de emails
- Si todavía hay fragilidad, seguir estabilizando antes de crecer

#### Deliverables
- decisión explícita: `estabilizar más` o `pasar a crecimiento controlado`

#### Done cuando
- Existe una decisión clara y defendible sobre el próximo paso del MVP

## Checklist final de la fase
- [ ] volumen bajo monitoreado por al menos varios días
- [ ] scheduler funcionando
- [ ] app pública estable
- [ ] webhook estable
- [ ] riesgo de doble envío evaluado
- [ ] idempotencia evaluada según tráfico real
- [ ] retries/timeouts revisados sobre evidencia real
- [ ] rutina diaria documentada
- [ ] operador no autor puede correr el flujo

## Bloqueadores típicos
- volumen subido demasiado pronto
- webhook inestable o intermitente
- dominio con mala reputación inicial
- dos corridas simultáneas de `send_queue`
- demasiados falsos positivos en discovery
- parser que falla en sitios reales importantes

## Si algo falla
- bajar volumen primero
- pausar `send_queue` antes de cambiar el copy
- no culpar a OpenAI si el problema es deliverability o infraestructura
- arreglar por prioridad:
  1. webhook
  2. doble envío
  3. deliverability
  4. parsing
  5. copy fino

## Qué NO hacer en esta fase
- No sumar nuevos canales
- No sumar Instagram
- No sumar segundo follow-up
- No automatizar research pre-call
- No expandir geografía fuerte antes de estabilizar CABA + GBA
- No tocar el producto Talora dentro de este repo por mezclar frentes

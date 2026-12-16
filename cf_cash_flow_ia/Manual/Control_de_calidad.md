# Control de calidad — Cash Flow IA

**Módulo:** `cf_cash_flow_ia`  
**Versión a validar:** `17.0.1.2.4`  
**Base requerida:** `cf_cash_flow` `17.0.1.6.14`  
**Dependencias:** `cf_cash_flow`, `bo_ai_base`  
**Odoo:** 17.0  
**Alcance:** revisión de tesorería semanal con IA, prioridades de egreso, día de pago configurable, fecha programada de pago, acciones en pagos y cartera (incluye factoring) y cron diario opcional (desactivado por defecto)

Este documento es el instructivo para **Control de calidad**. El checklist para marcar en campo está en `Manual/QA_miniforme_procesos.html`.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u cf_cash_flow,cf_cash_flow_ia,bo_ai_base --stop-after-init
```

Tras actualizar:

1. Iniciar sesión con un usuario **Manager Flujo de Caja** (hereda grupo **AI Base User**).
2. Ir a **Ajustes → AI Base** y verificar **Gemini API Key** y **Default model**.
3. Ir a **Flujo de Caja → Configuración → Ajustes** y confirmar **Día de pago** (por defecto Viernes).
4. Abrir **Flujo de Caja → Planeación semanal** y confirmar que la semana de prueba tiene saldos bancarios, pagos y cartera.

> Si `bo_ai_base` no está instalado o la API key está vacía, el botón de revisión IA fallará con error de configuración.

---

## 2. Configuración inicial del módulo

### 2.1 Permisos

**Ajustes → Usuarios → [usuario]**

| Grupo | Para quién | Qué debe ver |
|-------|------------|--------------|
| **Flujo de Caja / Manager** | Tesorero / QA | Menú flujo de caja, ajustes de día de pago, botones IA y pestaña **AI Treasury** |
| **AI Base / User** | Heredado por Manager CF | Botones IA en semana y columnas sugeridas en Pagos y Cartera |
| **AI Base / Manager** | Admin IA | JSON crudo de respuesta + menú **AI Base → API Logs** |

Sin **AI Base User** no aparecen los botones IA en la planeación semanal.

### 2.2 Ajustes AI Base

**Ruta:** Ajustes → **AI Base**

| Campo | Valor recomendado para QA | Notas |
|-------|---------------------------|--------|
| **Gemini API Key** | Clave de pruebas con cuota | Obligatoria para la revisión de tesorería |
| **Default Gemini model** | `Google Gemini 2.5 Flash` | El agente puede tener override propio |
| **Gemini timeout (seconds)** | `120` | Aumentar si la semana tiene muchas líneas |

### 2.3 Día de pago (por compañía)

**Ruta:** Flujo de Caja → Configuración → **Ajustes** → **Día de pago**

| Campo | Valor por defecto | Efecto |
|-------|-------------------|--------|
| **Payment day / Día de pago** | Viernes | Fecha programada cuando la IA sugiere `execute`. También define el día en que el cron (si está activo) revisa esa compañía |

### 2.4 Datos previos en `cf_cash_flow`

Antes de probar IA debe existir:

1. **Plan de pagos** activo con rango de fechas que cubra la semana de prueba.
2. **Semana** en estado `Draft` o `In Progress` (no `Complete`).
3. **Saldos bancarios** en la pestaña **Bank balances**.
4. **Líneas de pago** (`fixed`, `invoice`) en estado `draft` o `pending`.
5. **Líneas de cartera** (`receivable`) para validar cobro y factoring.
6. **Semanas futuras** en el mismo plan (para probar `postpone`).
7. Tipos de gasto con **Prioridad de pago IA** (licencias, créditos, préstamos, nóminas).

### 2.5 Agente registrado

**AI Base → Agents** (filtro módulo `cf_cash_flow_ia`)

| Código | Nombre |
|--------|--------|
| `cf_cash_flow.week_treasury_advisor` | Asesor de tesorería semanal |

Debe estar **activo** y con `response_format = JSON`.

### 2.6 Cron opcional

**Ajustes → Técnico → Acciones planificadas**

| Nombre | Frecuencia | Estado inicial |
|--------|------------|----------------|
| Cash Flow IA: payment-day treasury review (Gemini) | Diaria | **Inactiva** |

Si se activa, solo revisa semanas abiertas de compañías cuyo día de pago sea hoy.

---

## 3. Indicaciones especiales para QA

1. **Treasury review** guarda sugerencias y, en `execute`, marca pre-plan y **fecha programada de pago** = día de pago de esa semana.
2. **Apply line actions** aplica de verdad `postpone`, `cancel` y `paid_previously`. `execute` no registra el pago: deja pre-plan y fecha programada; el tesorero confirma con el wizard de bancos. **Factoring** es solo sugerencia.
3. **Otras acciones distintas de execute** limpian la fecha programada.
4. **Semana completa** oculta los botones IA.
5. Revisar pestaña **AI Treasury** (`ai_treasury_plan`) y el JSON (`payment_policy.week_payment_date`).
6. Los logs quedan en **AI Base → API Logs** con `call_type = week_treasury_advisor`.
7. El cron no es obligatorio: la revisión se lanza a mano con **AI: Treasury review**.

---

## 4. Dónde revisar cada cosa

### 4.1 Menú

```
Flujo de Caja
├── Plan de pagos / Planeación semanal   → formulario de semana (QA principal)
├── Configuración → Ajustes              → Día de pago
└── AI Agents (cf_cash_flow_ia)          → agente tesorería

AI Base
├── Agents                               → cf_cash_flow.week_treasury_advisor
└── API Logs                             → trazabilidad Gemini

Técnico → Acciones planificadas          → cron diario inactivo por defecto
```

### 4.2 Formulario de semana

| Qué validar | Dónde |
|-------------|--------|
| Botón revisión IA | Header → **AI: Treasury review** |
| Aplicar sugerencias | Header → **AI: Apply line actions** (visible tras una revisión) |
| Resumen y plan | Pestaña **AI Treasury** |
| JSON crudo | Pestaña **AI Treasury** (solo AI Manager) |
| Acción IA pagos | Pestaña Pagos → Acción sugerida IA / motivo |
| Acción IA cartera | Pestaña Cartera → Acción sugerida IA / motivo |
| Fecha programada | Pagos y Cartera → **Fecha programada de pago** |
| Saldos | Pestaña **Bank balances** |

### 4.3 Log de API

| Campo | Qué revisar |
|-------|-------------|
| `Call type` | `week_treasury_advisor` |
| `HTTP status` | 200 |
| `Related model` | `cf.payment.plan.week` |
| Response | JSON con `summary`, `treasury_plan`, `line_actions`, `receivable_line_actions`, `payment_policy` |

---

## 5. Plan de pruebas

El checklist marcable está en `QA_miniforme_procesos.html`. Resumen de bloques:

### Bloque A — Arranque

| ID | Prueba | Resultado esperado |
|----|--------|--------------------|
| A1 | `-u cf_cash_flow,cf_cash_flow_ia,bo_ai_base` | Sin error |
| A2 | CF User vs Manager + AI Base | User sin AI Base no ve botones IA |
| A3 | Semana complete | Botones IA ocultos |
| A4 | Sin API key | UserError de configuración |
| A5 | Sin líneas pendientes | Review responde; acciones pueden ir vacías |

### Bloque B — Revisión IA

| ID | Prueba | Resultado esperado |
|----|--------|--------------------|
| B1 | **AI: Treasury review** | Summary + plan en pestaña AI Treasury |
| B2 | Pagos | Acción sugerida y motivo; execute con Pre-plan |
| B3 | Prioridad | Licencias → créditos → préstamos → nóminas si hay liquidez |
| B4 | `payment_policy` | Día de pago configurado y `week_payment_date` |
| B5 | **AI: Apply line actions** | Execute: pre-plan + fecha programada. Postpone/cancel/paid_previously cambian estado. Factoring no |

### Bloque C — Cartera

| ID | Prueba | Resultado esperado |
|----|--------|--------------------|
| C1 | Pestaña Cartera | Columnas Acción sugerida IA y motivo |
| C2 | Cobro esperable | Execute + fecha programada |
| C3 | Cobro dudoso | Factoring (advisory) |
| C4 | Apply con factoring | No registra cobro |

### Bloque D — Día de pago y cron

| ID | Prueba | Resultado esperado |
|----|--------|--------------------|
| D1 | Ajustes → Día de pago | Se puede cambiar (p. ej. jueves) |
| D2 | Review con execute | Fecha programada = ese día dentro de la semana |
| D3 | Acciones planificadas | Cron existe e inicia **inactivo** |
| D4 | Activar y correr el día de pago | Revisa semanas abiertas de esa compañía |
| D5 | Día distinto al de pago | No procesa (log skipped) |

### Bloque E — Base `cf_cash_flow` (regresión)

| ID | Prueba | Resultado esperado |
|----|--------|--------------------|
| E1 | Procesado manualmente | Estado final; no se regenera la obligación |
| E2 | Wizard bancos | Ejecutar pago / registrar cobro sigue OK |
| E3 | Posponer | Copia en semana siguiente |
| E4 | Omitir / restaurar | Sigue OK |
| E5 | Ya pagado previamente | Quita proyecciones futuras |

---

## 6. Checklist de salida

Marcar antes de dar visto bueno a `cf_cash_flow_ia` `17.0.1.2.4`:

- [ ] `cf_cash_flow` 17.0.1.6.14 y `cf_cash_flow_ia` 17.0.1.2.4 actualizados sin error
- [ ] API Key Gemini configurada
- [ ] Día de pago visible en Flujo de Caja → Configuración → Ajustes
- [ ] Agente `cf_cash_flow.week_treasury_advisor` activo
- [ ] Revisión feliz llena summary, plan, acciones y fecha programada en execute
- [ ] Cartera muestra acción IA, incluido factoring
- [ ] Apply no cierra execute (queda wizard de bancos) y no cambia estado en factoring
- [ ] Cron diario existe e inicia desactivado
- [ ] Semana complete no permite nueva revisión
- [ ] Log en API Logs con HTTP 200

**Fallo bloqueante:** review sin API key deja campos vacíos sin error; `line_id` inexistente se escribe; semana complete permite IA; execute no pone fecha programada; cron llega activo tras una instalación nueva.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| No aparece botón IA | Grupo AI Base User / Manager CF |
| Error API key | Ajustes → AI Base → Gemini API Key |
| Fecha programada vacía en execute | Upgrade de ambos módulos; volver a correr Treasury review |
| Fecha no cae en el día esperado | Día de pago de la compañía y lunes de la semana |
| Apply sin efecto | Ejecutar primero **AI: Treasury review** |
| Factoring cambió el estado | Defecto: factoring debe quedar advisory |
| Cron corre todos los días | Debe filtrar por día de pago de la compañía; si está inactivo, no corre |
| Sin acciones en líneas | ¿Hay payables/receivables draft o pending? ¿Saldo bancario? |

---

## 8. Campos técnicos de referencia

### Semana (`cf.payment.plan.week`)

| Campo | Uso |
|-------|-----|
| `ai_treasury_summary` | Resumen |
| `ai_treasury_plan` | Explicación del plan |
| `ai_treasury_last_run` | Fecha de la revisión |
| `ai_treasury_response` | JSON crudo (AI Manager) |

### Línea (`cf.payment.plan.line`)

| Campo | Valores / uso |
|-------|----------------|
| `ai_suggested_action` | execute, postpone, cancel, paid_previously, keep_pending, factoring |
| `ai_suggested_action_reason` | Motivo |
| `scheduled_payment_date` | Fecha programada; la IA la llena en execute con el día de pago de la semana |
| `preplan` | True en execute |

### Compañía

| Campo | Uso |
|-------|-----|
| `cf_payment_weekday` | 0 lunes … 6 domingo; default `4` (viernes) |

### Agente y cron

| Código / xmlid | Destino |
|----------------|---------|
| `cf_cash_flow.week_treasury_advisor` | `cf.payment.plan.week` |
| `cf_cash_flow_ia.ir_cron_cf_friday_ai_treasury_review` | Cron diario, `active=False` |

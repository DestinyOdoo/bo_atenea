# QA – Cash Flow / Cash Flow IA (estados, prioridades, día de pago, cartera)

**Módulos:** `cf_cash_flow` (≥ 17.0.1.6.14), `cf_cash_flow_ia` (≥ 17.0.1.2.4)  
**Ambiente:** _______________  **Fecha:** _______________  **Tester:** _______________

---

## Precondiciones
- [ ] Upgrade de `cf_cash_flow` y `cf_cash_flow_ia` sin error
- [ ] Usuario con permisos Cash Flow + grupo AI Base (user)
- [ ] Plan con al menos 1 semana abierta (no complete), líneas de pago y cartera en draft/pending
- [ ] API Gemini configurada (Settings → AI Base)

---

## 1. Estado “Procesado manualmente” (`cf_cash_flow`)

| # | Paso | Resultado esperado | OK |
|---|------|--------------------|----|
| 1.1 | En semana → pestaña Pagos, línea draft/pending → **Processed manually** | Estado = Procesado manualmente; deja de ser editable como draft/pending | ☐ |
| 1.2 | Misma prueba en pestaña **Cartera** | Igual comportamiento | ☐ |
| 1.3 | Regenerar / generar plan que incluiría esa factura u obligación | **No** vuelve a crear línea draft de la misma obligación | ☐ |
| 1.4 | Completar semana con solo líneas en estados finales (incl. processed_manually) | Semana puede pasar a Complete (sin draft/pending) | ☐ |
| 1.5 | Con permiso “revert line”, Reset to draft sobre processed_manually | Vuelve a draft | ☐ |

**Notas:** _______________________________________________

---

## 2. Tipos de gasto y prioridad IA (configurable)

| # | Paso | Resultado esperado | OK |
|---|------|--------------------|----|
| 2.1 | Menú Cash Flow → Tipos de gasto | Existen Licencia, Crédito, Préstamo, Nómina (y demás); campo **Prioridad de pago IA** visible | ☐ |
| 2.2 | Editar prioridades (ej. Licencia=10, Crédito=20, Préstamo=30, Nómina=40) | Se guardan | ☐ |
| 2.3 | Crear tipo nuevo con prioridad 15 | Aparece en reglas de pago; ordenable por prioridad | ☐ |
| 2.4 | En regla de pago, asignar tipo Licencia / Crédito | Regla guarda `expense_type_id` | ☐ |

**Notas:** _______________________________________________

---

## 3. Revisión IA – prioridades y día de pago (`cf_cash_flow_ia`)

| # | Paso | Resultado esperado | OK |
|---|------|--------------------|----|
| 3.1 | Semana abierta → **IA: Treasury review** | Resumen + explicación en pestaña Tesorería IA; sin error Gemini | ☐ |
| 3.2 | Revisar pestaña **Pagos**: columnas Acción sugerida IA / motivo | Se llenan; líneas execute quedan con Pre-plan | ☐ |
| 3.3 | Con liquidez limitada y mezcla licencia/crédito/préstamo/nómina | Prioriza execute en orden: licencias → créditos → préstamos → nóminas (según `ai_priority`) | ☐ |
| 3.4 | En explicación / raw JSON, revisar `payment_policy` | Indica el **día de pago** configurado y `week_payment_date` | ☐ |
| 3.5 | **IA: Apply line actions** | Execute: Pre-plan y fecha programada = día de pago de la semana. Postpone/cancel/paid_previously cambian estado. Execute no cierra solo (sigue wizard banco). Factoring no cambia estado. | ☐ |

**Notas:** _______________________________________________

---

## 4. Cartera – Acción sugerida IA

| # | Paso | Resultado esperado | OK |
|---|------|--------------------|----|
| 4.1 | Tras Treasury review, pestaña **Cartera** | Columnas Acción sugerida IA y Motivo visibles (como en Pagos) | ☐ |
| 4.2 | Línea con cobro esperable | Acción ≈ Execute + Pre-plan opcional | ☐ |
| 4.3 | Línea con cobro dudoso / necesidad de liquidez | Acción ≈ **Factoring** (no cambia estado al aplicar; solo advisory) | ☐ |
| 4.4 | Apply line actions con factoring | Factoring no ejecuta cobro; postpone/cancel sí cambian estado si aplica | ☐ |

**Notas:** _______________________________________________

---

## 5. Día de pago y fecha programada

| # | Paso | Resultado esperado | OK |
|---|------|--------------------|----|
| 5.1 | Configuración → Ajustes → Día de pago | Se puede cambiar (p. ej. Viernes / Jueves) | ☐ |
| 5.2 | IA: Treasury review con acción execute | `scheduled_payment_date` = día configurado de esa semana | ☐ |
| 5.3 | Técnico → Acciones planificadas | Existe “Cash Flow IA: payment-day treasury review (Gemini)” **inactiva** por defecto | ☐ |
| 5.4 | Activar cron y ejecutar el día de pago de la compañía | Corre review en semanas abiertas de esa compañía | ☐ |
| 5.5 | Cron activo un día que **no** es el día de pago | No procesa semanas (log: skipped) | ☐ |

**Notas:** _______________________________________________

---

## 6. Regresión rápida

| # | Caso | OK |
|---|------|----|
| 6.1 | Ejecutar pago / registrar cobro (wizard bancos) sigue OK | ☐ |
| 6.2 | Posponer crea copia semana siguiente | ☐ |
| 6.3 | Omitir / restaurar omitidas | ☐ |
| 6.4 | Ya pagado previamente sigue quitando proyecciones futuras | ☐ |
| 6.5 | Cancel (si se habilita) vs Procesado manualmente: ambos bloquean regeneración | ☐ |

---

## Resultado
- [ ] **Aprobado**
- [ ] **Aprobado con observaciones**
- [ ] **Rechazado**

**Firma QA:** _______________  **Fecha:** _______________

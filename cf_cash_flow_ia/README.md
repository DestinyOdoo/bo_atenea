# Manual de operación — Cash Flow IA

**Módulo:** `cf_cash_flow_ia`  
**Versión:** `17.0.1.0.1`  
**Autor:** Destiny — [https://destiny.co/](https://destiny.co/)  
**Odoo:** 17.0  
**Dependencias:** `cf_cash_flow`, `bo_ai_base`

---

## Documentación

| Documento | Descripción |
|-----------|-------------|
| [Manual/Control_de_calidad.md](Manual/Control_de_calidad.md) | Instructivo QA (Markdown) |
| [Manual/Control_de_calidad.html](Manual/Control_de_calidad.html) | Instructivo QA interactivo (navegador) |

---

## 1. Descripción general

Extensión inteligente de **Flujo de Caja** que usa la plataforma **AI Base** (`bo_ai_base`) para revisar la planeación semanal de pagos:

- Analiza **saldos bancarios** de la semana.
- Evalúa **líneas de pago** pendientes y **cartera** por cobrar.
- Consulta **semanas futuras** del plan para decidir qué posponer.
- Sugiere acciones por línea: ejecutar, posponer, cancelar, ya pagado, mantener pendiente.
- Guarda en la semana la **explicación del plan de pagos** generada por la IA.

> La IA **no ejecuta pagos ni pospone automáticamente**. El tesorero revisa las sugerencias y confirma con los botones nativos de `cf_cash_flow`.

---

## 2. Prerrequisitos

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Módulos** | `cf_cash_flow`, `bo_ai_base` instalados |
| **Python** | Paquete `requests` (dependencia de `bo_ai_base`) |
| **Gemini** | API Key configurada en **Ajustes → AI Base** |
| **Permisos** | Usuario **Manager Flujo de Caja** (hereda **AI Base User**) |

**Instalación / actualización:**

```bash
odoo-bin -d NOMBRE_BD -u bo_ai_base,cf_cash_flow_ia
```

---

## 3. Configuración

### 3.1 Ajustes AI Base

**Ajustes → AI Base**

| Campo | Descripción |
|-------|-------------|
| Gemini API Key | Clave de Google Generative Language API |
| Default Gemini model | Modelo por defecto (ej. Gemini 2.5 Flash) |
| Gemini timeout | Segundos de espera por llamada |

### 3.2 Agente registrado

**AI Base → Agents** (módulo `cf_cash_flow_ia`)

| Código | Nombre |
|--------|--------|
| `cf_cash_flow.week_treasury_advisor` | Asesor de tesorería semanal |

---

## 4. Uso operativo

### 4.1 Revisión de tesorería semanal

1. Ir a **Flujo de Caja → Planeación semanal**.
2. Abrir una semana en estado **Draft** o **In Progress**.
3. Verificar saldos en la pestaña **Bank balances**.
4. Pulsar **AI: Treasury review**.
5. Revisar la pestaña **AI Treasury**:
   - **AI treasury summary** — resumen ejecutivo.
   - **Payment plan explanation** — plan detallado y motivos.
6. En **Payment lines**, revisar columnas **AI suggested action** y **AI action reason**.
7. Aplicar manualmente las acciones con los botones del módulo base (Executed, Postpone, etc.).

### 4.2 Acciones sugeridas por la IA

| Valor | Significado | Acción nativa en cf_cash_flow |
|-------|-------------|-------------------------------|
| `execute` | Pagar/cobrar ahora | **Executed** (abre wizard de bancos) |
| `postpone` | Posponer una semana | **Postpone** |
| `cancel` | Cancelar obligación | **Cancel** |
| `paid_previously` | Ya pagado | **Already paid previously** |
| `keep_pending` | Sin cambio | Mantener pendiente |

---

## 5. Trazabilidad

- **Chatter de la semana:** nota al generar la revisión IA.
- **AI Base → API Logs:** llamadas Gemini con agente, tokens y respuesta.

---

## 6. Solución de problemas

| Síntoma | Acción |
|---------|--------|
| No aparece botón IA | Verificar grupo Manager Flujo de Caja / AI Base User |
| Error API key | Configurar en Ajustes → AI Base |
| Semana complete | No permite nueva revisión IA |
| Sin sugerencias en líneas | Verificar líneas draft/pending y saldos bancarios |

---

## 7. Control de calidad

Para pruebas formales de QA, usar el instructivo dedicado:

- [Manual/Control_de_calidad.md](Manual/Control_de_calidad.md)
- [Manual/Control_de_calidad.html](Manual/Control_de_calidad.html) — incluye checklist interactivo y plan de pruebas A–D.

---

## 8. Licencia

OPL-1

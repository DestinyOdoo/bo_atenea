# Manual de operación — BackOffice AI Base

**Módulo:** `bo_ai_base`  
**Versión:** `17.0.1.0.0`  
**Autor:** BackOffice SAS — [https://boffice.cloud](https://boffice.cloud)  
**Odoo:** 17.0

---

## Documentación

| Documento | Descripción |
|-----------|-------------|
| [Manual/Control_de_calidad.md](Manual/Control_de_calidad.md) | Instructivo QA (Markdown) |
| [Manual/Control_de_calidad.html](Manual/Control_de_calidad.html) | Instructivo QA interactivo (navegador) |

---

## 1. Descripción general

**BackOffice AI Base** es la plataforma reutilizable para integrar agentes de IA en Odoo 17. Centraliza:

- **Conexión a Google Gemini** (API key, modelo, timeout).
- **Registro de agentes** extensible por módulo (XML o interfaz).
- **Cliente HTTP unificado** (`bo.ai.service`).
- **Logs de llamadas** con tokens, duración y registro relacionado.

Los módulos de dominio (ej. `cf_cash_flow_ia`, futuros conectores) **no implementan Gemini directamente**: registran agentes y llaman al servicio base.

```
bo_ai_base              → conexión, agentes, logs, settings
    ↓
cf_cash_flow_ia         → agentes de tesorería
otro_modulo_ia          → nuevos agentes vía XML
```

---

## 2. Prerrequisitos

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Python** | Paquete `requests` |
| **Red** | Salida HTTPS a `generativelanguage.googleapis.com` |
| **Gemini** | API Key de Google AI Studio / Google Cloud |

**Instalación:**

```bash
odoo-bin -d NOMBRE_BD -i bo_ai_base
```

**Actualización:**

```bash
odoo-bin -d NOMBRE_BD -u bo_ai_base
```

---

## 3. Menús y pantallas

```
AI Base
├── Agents          → catálogo de agentes IA (User: lectura; Manager: edición)
├── API Logs        → trazabilidad de llamadas (Manager)
└── Providers       → proveedores de conexión (Manager)
```

**Ajustes → AI Base**

| Campo | Parámetro |
|-------|-----------|
| Gemini API Key | `bo_ai_base.gemini_api_key` |
| Default Gemini model | `bo_ai_base.gemini_model` |
| Gemini timeout | `bo_ai_base.gemini_timeout` |

---

## 4. Modelos principales

| Modelo | Rol |
|--------|-----|
| `bo.ai.provider` | Proveedor (Gemini por defecto): parámetros de key y modelo |
| `bo.ai.agent` | Agente registrado: código, prompts, temperatura, formato respuesta |
| `bo.ai.api.log` | Log de cada llamada HTTP a Gemini |
| `bo.ai.service` | Servicio abstracto: `generate_content()` / `generate_json()` |

---

## 5. Permisos

| Grupo | Acceso |
|-------|--------|
| **AI Base / User** | Ver agentes y menú raíz |
| **AI Base / Manager** | Editar agentes/proveedores, ver API Logs |

Los módulos hijo suelen otorgar **AI Base User** a sus managers (ej. Manager Flujo de Caja en `cf_cash_flow_ia`).

---

## 6. Registrar un agente desde otro módulo

### 6.1 Dependencia en manifest

```python
"depends": ["bo_ai_base"],
"data": ["data/mi_modulo_agents.xml"],
```

### 6.2 XML del agente

```xml
<record id="agent_mi_feature" model="bo.ai.agent">
    <field name="name">Mi agente</field>
    <field name="code">mi_modulo.mi_agente</field>
    <field name="module_name">mi_modulo_ia</field>
    <field name="provider_id" ref="bo_ai_base.provider_gemini"/>
    <field name="response_format">json</field>
    <field name="temperature">0.2</field>
    <field name="system_instruction">Eres un experto… Responde JSON válido.</field>
    <field name="prompt_template">Analiza el contexto siguiente.</field>
</record>
```

**Formato del código:** `modulo.feature_name` (minúsculas, puntos).

### 6.3 Invocar desde Python

```python
result = self.env["bo.ai.service"].generate_json(
    "mi_modulo.mi_agente",
    context_data={"datos": "..."},
    user_prompt="Instrucción adicional opcional",
    res_model=self._name,
    res_id=self.id,
    call_type="mi_feature",
)
```

**Texto plano:**

```python
text = self.env["bo.ai.service"].generate_content(
    "mi_modulo.mi_agente",
    context_data=payload,
)
```

---

## 7. Resolución de modelo y API key

1. Si el agente tiene **Model override** → usa ese modelo (migrando deprecated vía `resolve_gemini_model`).
2. Si no → lee el parámetro del proveedor (`bo_ai_base.gemini_model`).
3. API key → parámetro del proveedor (`bo_ai_base.gemini_api_key` para Gemini).

Modelos soportados:

- `gemini-2.5-flash` (default)
- `gemini-2.5-flash-lite`
- `gemini-3.5-flash`

---

## 8. Logs y auditoría

Cada llamada crea un registro en `bo.ai.api.log` con:

- Agente, `call_type`, modelo usado
- HTTP status, tokens, costo estimado, duración (ms)
- `res_model` / `res_id` del registro Odoo relacionado
- Request/response sanitizados (API key enmascarada)

**Ruta:** AI Base → API Logs

---

## 9. Manejo de errores

| Situación | Comportamiento |
|-----------|----------------|
| Sin API key | `UserError`: ir a Settings → AI Base |
| Agente inexistente/inactivo | `UserError`: agent not registered |
| HTTP 429 | Cuota Gemini excedida |
| HTTP 402 | Pago/billing requerido |
| JSON inválido (agente json) | `UserError` con detalle del parseo |

---

## 10. Solución de problemas

| Síntoma | Acción |
|---------|--------|
| Menú AI Base no aparece | Asignar grupo AI Base User |
| Error API key | Ajustes → AI Base → Gemini API Key |
| Agente no encontrado | Verificar XML instalado y `active=True` |
| Logs vacíos | Verificar permiso Manager; llamada debe completarse |
| Timeout | Aumentar timeout en settings o reducir contexto |

---

## 11. Control de calidad

- [Manual/Control_de_calidad.md](Manual/Control_de_calidad.md)
- [Manual/Control_de_calidad.html](Manual/Control_de_calidad.html)

---

## 12. Licencia

OPL-1

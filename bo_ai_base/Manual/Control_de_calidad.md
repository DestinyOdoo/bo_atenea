# Control de calidad — BackOffice AI Base

**Módulo:** `bo_ai_base`  
**Versión a validar:** `17.0.1.0.0`  
**Odoo:** 17.0  
**Alcance:** plataforma base de agentes IA — Gemini, registro de agentes, servicio `bo.ai.service`, logs y settings

Este documento es el instructivo para **Control de calidad**. Complementa el [README.md](../README.md); se centra en **cómo dejar el ambiente**, **qué probar** y **dónde revisar** cada resultado.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u bo_ai_base --stop-after-init
```

Tras actualizar:

1. Iniciar sesión con usuario **AI Base / Manager**.
2. Ir a **Ajustes → AI Base** y configurar **Gemini API Key**.
3. Verificar **AI Base → Providers** → proveedor **Google Gemini** activo.
4. Verificar **AI Base → Agents** (agentes de módulos dependientes, ej. `cf_cash_flow_ia`).

> Para prueba end-to-end con un agente real, instalar también `cf_cash_flow_ia` o el módulo de dominio que consuma la base.

---

## 2. Configuración inicial del módulo

### 2.1 Permisos

**Ajustes → Usuarios → [usuario] → categoría AI Base**

| Grupo | Para quién | Qué debe ver |
|-------|------------|--------------|
| **AI Base / User** | Operador / consumidor IA | Menú **AI Base**, **Agents** (lectura) |
| **AI Base / Manager** | Admin / integrador | Lo anterior + **API Logs**, **Providers**, edición de agentes |

Sin **AI Base / User** **no aparece** el menú **AI Base**.

### 2.2 Ajustes (bloque AI Base)

**Ruta:** Ajustes → **AI Base**

| Campo | Valor recomendado QA | Notas |
|-------|----------------------|--------|
| **Gemini API Key** | Clave de pruebas con cuota | Obligatoria para cualquier llamada |
| **Default Gemini model** | `Google Gemini 2.5 Flash` | Modelos 1.5/2.0 se migran automáticamente |
| **Gemini timeout (seconds)** | `120` | Subir si el contexto es muy grande |

Guardar siempre después de cambiar.

### 2.3 Proveedor por defecto

**AI Base → Providers**

| Campo | Valor esperado |
|-------|----------------|
| Code | `gemini` |
| API key parameter | `bo_ai_base.gemini_api_key` |
| Default model parameter | `bo_ai_base.gemini_model` |

### 2.4 Conectividad

- Salida HTTPS a `generativelanguage.googleapis.com`
- Paquete Python `requests` instalado en el entorno Odoo

---

## 3. Indicaciones especiales para QA

1. **Este módulo no tiene UI de negocio propia** más allá de agentes, proveedores y logs. La prueba funcional completa suele hacerse vía un módulo hijo (ej. `cf_cash_flow_ia`).
2. **El código del agente es único** y debe seguir el patrón `modulo.feature` (minúsculas).
3. **Los logs enmascaran la API key** — no debe aparecer la clave completa en `request_summary`.
4. **Agente inactivo** → `get_agent_by_code` lanza error; no debe llamarse a Gemini.
5. **`response_format=json`** activa `responseMimeType: application/json` en Gemini.
6. **Temperature** válida entre 0 y 2; fuera de rango → ValidationError al guardar agente.
7. **Solo Gemini** está implementado como proveedor; otros códigos → UserError "not supported yet".
8. **Cada llamada exitosa o fallida HTTP** debe generar fila en API Logs (salvo fallo previo a la petición, ej. sin API key).

---

## 4. Dónde revisar cada cosa

### 4.1 Menú del módulo

```
AI Base
├── Agents       → catálogo de agentes (filtro por module_name)
├── API Logs     → trazabilidad (Manager)
└── Providers    → Google Gemini (Manager)
```

### 4.2 Agente (formulario)

**AI Base → Agents → [agente]**

| Qué validar | Campo / elemento |
|-------------|------------------|
| Código técnico | `code` (único) |
| Módulo origen | `module_name` |
| Proveedor | `provider_id` = Google Gemini |
| Prompts | `system_instruction`, `prompt_template` |
| Formato | `response_format` json/text |
| Smart button logs | **Logs** → API Logs filtrados |

### 4.3 API Log

**AI Base → API Logs**

| Campo | Qué revisar |
|-------|-------------|
| Agent | Agente invocado |
| Call type | Código o alias del módulo hijo |
| Model used | ej. `gemini-2.5-flash` |
| HTTP status | 200 en caso feliz |
| Tokens used | > 0 en respuesta OK |
| Duration ms | Tiempo de respuesta |
| res_model / res_id | Registro Odoo vinculado |
| Request summary | API key enmascarada |
| Response summary | Texto/JSON de Gemini |

### 4.4 Settings

**Ajustes → AI Base** — bloque visible solo para **AI Base Manager**.

---

## 5. Plan de pruebas

### Bloque A — Arranque (sin llamadas IA)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| A1 | Instalación | `-i bo_ai_base` | Módulo carga, menú visible | Apps + log servidor |
| A2 | Grupos | User vs Manager | User no edita providers; Manager sí | Menús + formularios |
| A3 | Provider Gemini | Abrir Providers | Registro `gemini` activo | Providers |
| A4 | Settings sin key | Dejar API key vacía | Settings guardan; llamada fallará después | Ajustes → AI Base |
| A5 | Agente hijo | Instalar `cf_cash_flow_ia` | Aparece agente tesorería | Agents |

### Bloque B — Servicio y agentes

**Precondición:** API Key configurada.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| B1 | Llamada JSON | Ejecutar revisión IA desde `cf_cash_flow_ia` **o** shell Odoo con `generate_json` | JSON parseado; log creado | API Logs |
| B2 | Agente inactivo | Archivar agente e invocar | UserError agent not registered | UI / shell |
| B3 | Código inválido | Crear agente con code `INVALID` | ValidationError al guardar | Form agente |
| B4 | Model override | Agente con modelo lite | Log usa `gemini-2.5-flash-lite` | API Logs → model_used |
| B5 | Texto plano | Agente con `response_format=text` | `generate_content` retorna texto | Shell / módulo hijo |
| B6 | Contexto vacío | Llamar sin prompt ni context | UserError no prompt content | Shell |

**Ejemplo shell (Odoo shell):**

```python
env["bo.ai.service"].generate_json(
    "cf_cash_flow.week_treasury_advisor",
    context_data={"test": True},
    call_type="qa_shell_test",
)
```

### Bloque C — Errores y logs

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C1 | Sin API key | Quitar key, invocar agente | UserError Settings → AI Base | Notificación |
| C2 | JSON inválido | Agente json + prompt que force texto no JSON | UserError invalid JSON | API Logs + error |
| C3 | HTTP 429/402 | Si ocurre en ambiente | UserError quota/payment | API Logs status |
| C4 | Sanitización | Revisar log tras llamada | API key parcialmente oculta | request_summary |
| C5 | res_model/res_id | Llamada desde semana CF | Log vinculado a semana | API Logs |

### Bloque D — Extensibilidad

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| D1 | Nuevo agente XML | Módulo test con record `bo.ai.agent` | Aparece en Agents tras `-u` | Agents |
| D2 | module_name filter | Filtrar por módulo origen | Solo agentes del módulo | Search |
| D3 | Smart button logs | Desde form agente | Abre API Logs filtrados | Agent form |
| D4 | Dependiente hereda User | Manager CF con cf_cash_flow_ia | Puede usar IA sin ser AI Manager | cf_cash_flow_ia UI |

---

## 6. Checklist de salida de QA

Marcar antes de dar visto bueno a `17.0.1.0.0`:

- [ ] Módulo instalado/actualizado sin error
- [ ] Menú AI Base visible para User y Manager
- [ ] Settings → AI Base configurables (Manager)
- [ ] Provider Gemini activo con parámetros correctos
- [ ] Llamada feliz vía módulo hijo o shell con HTTP 200 en logs
- [ ] API key enmascarada en logs
- [ ] Agente inactivo rechaza invocación
- [ ] Código de agente inválido rechazado al guardar
- [ ] Sin API key → error claro antes/después de llamada
- [ ] Documentación README y Manual accesibles

**Criterio de fallo bloqueante:** API key completa visible en logs, agente duplicado con mismo code, o llamada exitosa sin registro en API Logs.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| Menú no aparece | Grupo AI Base User |
| Error provider not supported | `provider_id.code` debe ser `gemini` |
| Agente no registrado | Módulo hijo instalado; agente active; code exacto |
| JSON parse error | Prompt del agente debe exigir JSON válido |
| requests not found | Dependencia Python en entorno |
| Timeout | Param `bo_ai_base.gemini_timeout` |

---

## 8. Parámetros técnicos (referencia)

| Clave `ir.config_parameter` | Uso |
|-----------------------------|-----|
| `bo_ai_base.gemini_api_key` | API Key global Gemini |
| `bo_ai_base.gemini_model` | Modelo default (`gemini-2.5-flash`) |
| `bo_ai_base.gemini_timeout` | Timeout HTTP en segundos |

### Modelos Odoo

| Modelo | Descripción |
|--------|-------------|
| `bo.ai.provider` | Proveedor IA |
| `bo.ai.agent` | Agente registrado |
| `bo.ai.api.log` | Log de llamadas |
| `bo.ai.service` | Servicio abstracto (generate_json / generate_content) |

### Métodos públicos del servicio

```python
env["bo.ai.service"].generate_content(agent_code, user_prompt=..., context_data=..., ...)
env["bo.ai.service"].generate_json(agent_code, user_prompt=..., context_data=..., ...)
```

Consulta: **Ajustes → Técnico → Parámetros → Parámetros del sistema** (filtrar `bo_ai_base`).

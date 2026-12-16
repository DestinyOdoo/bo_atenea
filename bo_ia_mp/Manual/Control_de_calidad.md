# Control de calidad — BackOffice IA Memory Point

**Módulo:** `bo_ia_mp`  
**Versión a validar:** `17.0.1.7.0`  
**Odoo:** 17.0  
**Alcance:** catálogo de modelos para IA, consultas guardadas, ejecuciones programadas, API REST y logs de auditoría

Este documento es el instructivo para **Control de calidad**. Complementa `README.md` y `REPORTE_BO_IA_MP.md`; se centra en **cómo dejar el ambiente**, **qué probar** y **dónde revisar** cada resultado.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u bo_ia_mp --stop-after-init
```

Tras actualizar:

1. Iniciar sesión con usuario **Data IA / Manager**.
2. Ir a **Ajustes → Técnico → Parámetros → Parámetros del sistema**.
3. Configurar **`bo_ia_mp.api_access_key`** con un secreto fuerte (si se probará API externa).
4. Abrir **BO IA Memory Point → Applications** y ejecutar **Load Models** en un módulo de prueba si el catálogo está vacío.

> La instalación inicial ejecuta `post_init_hook` y puede tardar varios minutos en bases con muchos módulos.

---

## 2. Configuración inicial del módulo

### 2.1 Permisos

**Ajustes → Usuarios → [usuario] → categoría Data IA**

| Grupo | Para quién | Qué debe ver |
|-------|------------|--------------|
| **Data IA / User** | Consumidor IA / QA lectura | Menú raíz, **Applications** |
| **Data IA / Manager** | Admin / integrador | Lo anterior + **Saved Queries**, **API request logs**, **Query Executions** |

Sin **Data IA / User** **no aparece** el menú **BO IA Memory Point**.

### 2.2 Parámetros del sistema

**Ajustes → Técnico → Parámetros → Parámetros del sistema**

| Clave | Valor QA recomendado | Descripción |
|-------|----------------------|-------------|
| `bo_ia_mp.sample_record_limit` | `100` (default) | Máximo de registros en `sample_data_json` por modelo |
| `bo_ia_mp.api_access_key` | Secreto aleatorio largo | Bearer / header para API sin sesión Odoo |
| `token.ia.bo` | (vacío al inicio) | Token de integración; se guarda vía `POST /api/bo_ia_mp/token` |

### 2.3 Cron

**Ajustes → Técnico → Automatización → Acciones planificadas**

| Nombre | Intervalo | Código |
|--------|-----------|--------|
| `BO IA MP: Execute Saved Queries (hourly)` | 1 hora | `model.action_execute_queries()` |

Para pruebas puntuales puede ejecutarse manualmente desde **Saved Queries → Execute Queries** o vía API.

---

## 3. Indicaciones especiales para QA

1. **Solo SELECT.** Cualquier INSERT/UPDATE/DELETE en saved query o API debe rechazarse con error 400.
2. **API `/query/execute` requiere doble auth:** API access key (Bearer o `X-Bo-Ia-Mp-Api-Key`) **y** integration token (`token.ia.bo` vía `X-Bo-Ia-Mp-Token`).
3. **`/saved_query` (POST/GET/DELETE)** usa sesión Odoo (`auth=user`) + permisos Manager para crear.
4. **`/token` (POST)** acepta Manager en sesión **o** API access key sin sesión.
5. **Load Models** y **Load Sample Data** pueden ser pesados; probar primero en un módulo pequeño (ej. `cf_cash_flow`).
6. **Los logs HTTP** enmascaran secrets (`value`, `token`, `integration_token`, API keys).
7. **post_init_hook** carga todos los módulos instalados al instalar; validar en BD de QA con pocos módulos primero.
8. **Placeholders** en queries: `{{date_from}}`, `{{date_to}}`, `{{datetime_from}}`, `{{datetime_to}}`.

---

## 4. Dónde revisar cada cosa

### 4.1 Menú del módulo

```
BO IA Memory Point
├── Applications           → módulos + modelos + sample data (User)
├── Saved Queries          → SQL SELECT guardadas (Manager)
├── API request logs       → auditoría token + query execute (Manager)
└── Query Executions       → resultados históricos por período (Manager)
```

### 4.2 Applications (catálogo IA)

**BO IA Memory Point → Applications**

| Qué validar | Dónde |
|-------------|-------|
| Módulos listados | Tree / Kanban |
| Modelos por app | Form → pestaña **Models** |
| Nombre técnico / tabla | `model_name`, `table_name` |
| Campos | Lista separada por comas |
| Muestra JSON | `sample_data_json` tras **Load Sample Data** |
| Recarga | Botón **Load Models** |

### 4.3 Saved Queries

| Qué validar | Dónde |
|-------------|-------|
| Query SELECT válida | Campo **Query** |
| Rechazo write SQL | Crear query con UPDATE → ValidationError |
| Placeholders | Descripción / ayuda del campo |
| Ejecución manual | Botón execute / API |
| Desactivar | DELETE API o archivar (`active=False`) |

### 4.4 Query Executions

| Qué validar | Dónde |
|-------------|-------|
| Resultado JSON | `result_json` |
| Período | `period_type`, `period_start`, `period_end` |
| Query origen | `saved_query_id` |

### 4.5 API request logs

| Endpoint | Cuándo aparece |
|----------|----------------|
| `token` | POST `/api/bo_ia_mp/token` |
| `query_execute` | POST `/api/bo_ia_mp/query/execute` |

Revisar: HTTP status, request sanitizado, response, `error_message`.

---

## 5. Plan de pruebas

### Bloque A — Arranque (UI)

**Precondición:** Módulo instalado, usuario Manager.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| A1 | Instalación / update | `-u bo_ia_mp` | Menú visible, sin traceback | Menú + log servidor |
| A2 | Grupos | User vs Manager | User no ve Saved Queries | Menús |
| A3 | Applications | Abrir app instalada | Registros module.model.info | Form Applications |
| A4 | Load Models | Botón en módulo test | Crea/actualiza modelos | Pestaña Models |
| A5 | Load Sample Data | Botón en modelo | `sample_data_json` poblado | Campo JSON |
| A6 | Límite muestra | Param = 5, recargar sample | Máx. 5 registros | sample_data_json |

### Bloque B — Saved Queries (UI)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| B1 | SELECT válido | Crear query simple | Guarda OK | Saved Queries |
| B2 | SELECT prohibido | INSERT/UPDATE | ValidationError | Formulario |
| B3 | Placeholders | Query con `{{date_from}}` | Ejecuta con fechas sustituidas | Query Executions |
| B4 | Ejecución cron | Esperar cron o ejecutar manual | Nuevo execution record | Query Executions |
| B5 | Desactivar query | DELETE API o active=False | No ejecuta en cron | Saved Queries |

### Bloque C — API REST

**Precondición:** `bo_ia_mp.api_access_key` configurado; token guardado en `token.ia.bo`.

Base URL: `https://TU_DOMINIO/api/bo_ia_mp`

| ID | Prueba | Endpoint | Resultado esperado |
|----|--------|----------|-------------------|
| C1 | Guardar token | `POST /token` + Bearer API key | 200, `token.ia.bo` actualizado |
| C2 | Token sin key | `POST /token` sin auth | 401 |
| C3 | Execute SELECT | `POST /query/execute` + Bearer + X-Bo-Ia-Mp-Token | 200, `count` + `data` |
| C4 | Execute sin token integración | Solo API key | 401 |
| C5 | Execute write SQL | UPDATE en body | 400 Only SELECT |
| C6 | Crear saved query | `POST /saved_query` sesión Manager | 200, id retornado |
| C7 | Listar queries | `GET /saved_query` | Array `queries` |
| C8 | Desactivar query | `DELETE /saved_query/<id>` | message deactivated |

**Ejemplo execute (curl):**

```bash
curl -X POST "https://TU_DOMINIO/api/bo_ia_mp/query/execute" \
  -H "Authorization: Bearer TU_API_ACCESS_KEY" \
  -H "X-Bo-Ia-Mp-Token: TU_INTEGRATION_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "SELECT id, name FROM res_partner LIMIT 5"}'
```

### Bloque D — Auditoría y seguridad

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| D1 | Log token | C1 | Fila endpoint `token`, secrets enmascarados | API request logs |
| D2 | Log execute | C3 | Fila endpoint `query_execute` | API request logs |
| D3 | User sin Manager | API save_query con User | 403 o error acceso | Response |
| D4 | CORS | Llamada desde origen externo | Header `Access-Control-Allow-Origin: *` | Headers HTTP |

---

## 6. Checklist de salida de QA

Marcar antes de dar visto bueno a `17.0.1.7.0`:

- [ ] Módulo actualizado sin error de carga
- [ ] Menú visible para Data IA User y Manager
- [ ] Load Models + Load Sample Data funcionan en módulo de prueba
- [ ] Saved query SELECT guarda; UPDATE/INSERT rechazados
- [ ] Cron hourly activo (o ejecución manual OK)
- [ ] `bo_ia_mp.api_access_key` configurado para pruebas API
- [ ] POST `/token` y POST `/query/execute` felices con doble auth
- [ ] API request logs registran llamadas sin exponer secrets
- [ ] Query Executions almacena `result_json`

**Criterio de fallo bloqueante:** API execute permite SQL de escritura, secrets visibles en logs, o User puede crear saved queries sin permiso Manager.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| Menú no aparece | Grupo Data IA User |
| post_init_hook lento / timeout | Probar en BD reducida; commits en hook |
| sample_data_json vacío | Load Sample Data; límite param; permisos tabla |
| API 503 token not configured | Llamar POST `/token` primero |
| API 401 | API key y/o integration token incorrectos |
| Query execution falla | SQL válido PostgreSQL; placeholders |
| Cron no corre | Acción planificada activa; workers Odoo |

---

## 8. Endpoints API (referencia)

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| POST | `/api/bo_ia_mp/token` | Manager sesión o Bearer API key | Guarda `token.ia.bo` |
| POST | `/api/bo_ia_mp/query/execute` | Bearer + integration token | Ejecuta SELECT ad-hoc |
| POST | `/api/bo_ia_mp/saved_query` | Sesión Odoo User | Crea query guardada |
| GET | `/api/bo_ia_mp/saved_query` | Sesión Odoo User | Lista queries activas |
| DELETE | `/api/bo_ia_mp/saved_query/<id>` | Sesión Odoo User | Desactiva query |
| POST | `/api/bo_ia_mp/saved_query/execute` | Sesión Odoo User | Ejecuta todas las activas (como cron) |

### Parámetros técnicos

| Clave | Uso |
|-------|-----|
| `bo_ia_mp.sample_record_limit` | Límite registros muestra |
| `bo_ia_mp.api_access_key` | Auth HTTP externa |
| `token.ia.bo` | Token integración IA |

### Modelos principales

| Modelo | Descripción |
|--------|-------------|
| `bo.ia.mp.module.model.info` | Metadatos modelo/tabla/campos |
| `bo.ia.mp.saved.query` | Consultas SELECT guardadas |
| `bo.ia.mp.query.execution` | Resultados por período |
| `bo.ia.mp.api.log` | Auditoría HTTP API |

Consulta rápida: **Ajustes → Técnico → Parámetros → Parámetros del sistema** (filtrar `bo_ia_mp` o `token.ia.bo`).

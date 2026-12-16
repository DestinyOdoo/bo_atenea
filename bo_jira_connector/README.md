# Manual de operación — BackOffice Jira Connector

**Módulo:** `bo_jira_connector`  
**Versión:** `17.0.1.0.0`  
**Autor:** BackOffice SAS — [https://boffice.cloud](https://boffice.cloud)  
**Odoo:** 17.0

---

## 1. Descripción general

Integra **Odoo 17** con **Jira Cloud** mediante API token para:

- **Conectar** con Jira (URL, email, token API)
- **Sincronizar proyectos** Jira y enlazarlos con `project.project` (auto-match por nombre)
- **Sincronizar usuarios** Jira y enlazarlos con `hr.employee` (email o nombre)
- **Importar horas registradas** (worklogs) por **usuario, mes, año y proyecto**

### Modelos principales

| Modelo | Descripción |
|--------|-------------|
| `bo.jira.project` | Proyecto Jira + enlace a Odoo |
| `bo.jira.user` | Usuario Jira + enlace a empleado |
| `bo.jira.worklog.summary` | Resumen por usuario (contenedor One2many) |
| `bo.jira.worklog.line` | Línea: mes, año, proyecto, horas |
| `bo.jira.api.log` | Auditoría de llamadas REST |

---

## 2. Prerrequisitos

### 2.1 Entorno técnico

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Python** | Paquete `requests` instalado |
| **Jira** | Jira **Cloud** (Atlassian) |
| **Red** | Salida HTTPS hacia `*.atlassian.net` |

### 2.2 Módulos Odoo requeridos

```
base
mail
project
hr
```

### 2.3 Credenciales Atlassian

1. Cuenta Atlassian con acceso a los proyectos Jira
2. **API Token** creado en: [https://id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
3. URL base de la instancia: `https://tu-empresa.atlassian.net`

> **Autenticación:** Basic Auth con `email:api_token` (estándar Jira Cloud REST API v3).

### 2.4 Permisos en Jira

El usuario/token debe poder:

- Listar proyectos
- Buscar usuarios
- Consultar issues con worklogs en el rango de fechas

---

## 3. Instalación

```bash
pip install requests

odoo-bin -d NOMBRE_BD -i bo_jira_connector
```

**Actualizar:**

```bash
odoo-bin -d NOMBRE_BD -u bo_jira_connector
```

### Permisos Odoo

Asignar en **Ajustes → Usuarios**:

| Grupo | Uso |
|-------|-----|
| **Jira Connector / User** | Consultar proyectos, usuarios y horas |
| **Jira Connector / Manager** | Sincronizar, configurar, ver logs API |

---

## 4. Configuración

### 4.1 Conexión Jira

**Ruta:** Ajustes → Proyecto → bloque **Jira Connector**

| Campo | Descripción | Ejemplo |
|-------|-------------|---------|
| **Jira URL** | URL base sin barra final | `https://destiny.atlassian.net` |
| **Jira Account Email** | Email de la cuenta Atlassian | `admin@empresa.com` |
| **Jira API Token** | Token generado en Atlassian | `ATATT3x...` |
| **API Timeout** | Segundos de espera por request | `60` |

**Botones disponibles:**

| Botón | Acción |
|-------|--------|
| Test Connection | Valida credenciales (`GET /rest/api/3/myself`) |
| Sync Projects | Importa proyectos Jira |
| Sync Users | Importa usuarios Jira |
| Sync Worklogs (Current Month) | Importa horas del mes en curso |

### 4.2 Enlace automático de proyectos

Al sincronizar proyectos, el módulo busca un `project.project` en Odoo con el **mismo nombre** (primero exacto, luego parcial).

- Campo en Jira: `bo.jira.project.odoo_project_id`
- Campo inverso en Odoo: `project.project.jira_project_id`

**Recomendación:** Mantener nombres de proyectos alineados entre Jira y Odoo.

### 4.3 Enlace automático de empleados

Al sincronizar usuarios Jira, el módulo intenta enlazar con `hr.employee` por:

1. **Email** (`work_email` o `private_email`)
2. **Nombre** del empleado

- Campo en Jira: `bo.jira.user.employee_id`
- Campo inverso en empleado: `hr.employee.jira_user_id`

**Manual:** En **Usuarios Jira** → botón **Auto-link Employee** por registro.

### 4.4 Sincronización de horas por mes

**Opción A — Ajustes:** botón *Sync Worklogs (Current Month)*

**Opción B — Wizard:** Jira Connector → Sincronización → **Sincronizar Horas por Mes** (elige año y mes)

**Opción C — Cron (opcional):** Acción planificada *Jira: Sync Worklogs (Current Month)* — viene **inactiva** por defecto.

### 4.5 Estructura de horas importadas

```
bo.jira.worklog.summary (por usuario Jira)
└── bo.jira.worklog.line (One2many)
    ├── year          → 2026
    ├── month         → Mayo
    ├── jira_project_id
    ├── odoo_project_id (related)
    └── hours         → 12.50
```

---

## 5. Menús de la aplicación

```
Jira Connector
├── Proyectos Jira
├── Usuarios Jira
├── Horas por Usuario       → resumen + líneas One2many
├── Detalle de Horas        → pivot / gráfico
└── Sincronización (Manager)
    ├── Sincronizar Horas por Mes
    └── Logs API Jira
```

---

## 6. Flujo operativo recomendado

```mermaid
flowchart TD
    A[Configurar URL + Email + Token] --> B[Test Connection]
    B --> C[Sync Projects]
    C --> D[Sync Users]
    D --> E[Revisar enlaces proyecto/empleado]
    E --> F[Sync Worklogs por mes]
    F --> G[Consultar Horas por Usuario / Pivot]
```

**Orden sugerido la primera vez:**

1. Configurar conexión y probar
2. Sincronizar proyectos → verificar enlaces con Odoo
3. Sincronizar usuarios → verificar enlaces con empleados
4. Sincronizar worklogs del mes
5. Revisar en **Detalle de Horas** (pivot por empleado/proyecto/mes)

---

## 7. Guía de pruebas y validación

### 7.1 Checklist pre-go-live

| # | Verificación | ¿OK? |
|---|-------------|------|
| 1 | `requests` instalado en el entorno Python | ☐ |
| 2 | Módulo instalado sin errores | ☐ |
| 3 | Grupo Manager asignado | ☐ |
| 4 | URL, email y token configurados | ☐ |
| 5 | Test Connection exitoso | ☐ |
| 6 | Proyectos sincronizados | ☐ |
| 7 | Usuarios sincronizados | ☐ |
| 8 | Al menos un empleado enlazado | ☐ |
| 9 | Worklogs del mes importados | ☐ |
| 10 | Horas visibles en pivot/gráfico | ☐ |

---

### 7.2 Pruebas funcionales manuales

#### Prueba 1 — Conexión API

**Pasos:**
1. Ajustes → Proyecto → Jira Connector
2. Completar URL, email y token
3. Clic en **Test Connection**

**Resultado esperado:** Notificación verde con nombre del usuario Jira conectado.

**Prueba negativa:** Token inválido → error con código HTTP 401 en logs API.

---

#### Prueba 2 — Sincronización de proyectos

**Pasos:**
1. Clic en **Sync Projects**
2. Ir a Jira Connector → Proyectos Jira

**Resultado esperado:**
- Proyectos Jira listados con `jira_key`, nombre y descripción
- Proyectos con nombre coincidente en Odoo tienen `odoo_project_id` asignado

---

#### Prueba 3 — Sincronización de usuarios

**Pasos:**
1. Clic en **Sync Users**
2. Ir a Usuarios Jira

**Resultado esperado:**
- Usuarios con `account_id`, `display_name`, `email`
- Empleados con mismo email enlazados automáticamente

---

#### Prueba 4 — Enlace manual empleado

**Pasos:**
1. Abrir usuario Jira sin empleado
2. Asignar `employee_id` manualmente o usar **Auto-link Employee**

**Resultado esperado:** Campo `jira_user_id` actualizado en la ficha del empleado (pestaña Jira).

---

#### Prueba 5 — Importación de horas del mes

**Precondición:** Existen worklogs en Jira para el mes seleccionado.

**Pasos:**
1. Jira Connector → Sincronización → Sincronizar Horas por Mes
2. Seleccionar año y mes → **Sync**
3. Ir a **Horas por Usuario**

**Resultado esperado:**
- Un registro `bo.jira.worklog.summary` por usuario con worklogs
- Líneas con mes, año, proyecto y horas > 0

---

#### Prueba 6 — Pivot y totales

**Pasos:**
1. Jira Connector → Detalle de Horas
2. Cambiar a vista **Pivot**
3. Filas: Empleado | Columnas: Proyecto | Medida: Horas

**Resultado esperado:** Totales coherentes con Jira para el periodo sincronizado.

---

#### Prueba 7 — Re-sincronización idempotente

**Pasos:**
1. Ejecutar sync de worklogs dos veces para el mismo mes

**Resultado esperado:** Líneas actualizadas (no duplicadas). Constraint único por usuario/mes/proyecto.

---

#### Prueba 8 — Logs API

**Pasos:**
1. Tras sincronizar, ir a Logs API Jira

**Resultado esperado:** Registros con endpoint, HTTP status, request/response (auditoría).

---

### 7.3 Pruebas automatizadas (fase futura)

Casos sugeridos para `tests/`:

| Test | Validación |
|------|------------|
| `test_api_client_configured` | Error si faltan credenciales |
| `test_project_name_match` | Enlace por nombre Odoo |
| `test_user_email_match` | Enlace empleado por email |
| `test_worklog_aggregation` | Mock API → líneas correctas |

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags bo_jira_connector \
  --stop-after-init \
  -u bo_jira_connector
```

---

## 8. Solución de problemas

| Síntoma | Causa probable | Acción |
|---------|----------------|--------|
| Error 401 | Email o token incorrectos | Regenerar token en Atlassian |
| Error 403 | Sin permisos en Jira | Verificar acceso a proyectos |
| Sin proyectos | URL mal configurada | Debe ser `https://xxx.atlassian.net` |
| Usuarios sin email | Privacidad Atlassian | Enlazar empleados manualmente |
| 0 horas importadas | Sin worklogs en el mes | Verificar registros de tiempo en Jira |
| Proyectos no enlazan | Nombres distintos | Alinear nombres o asignar manualmente |
| Timeout | Muchos issues/worklogs | Aumentar API Timeout en ajustes |
| Cron no corre | Inactivo por defecto | Activar en Acciones planificadas |

---

## 9. Referencia de parámetros técnicos

| Parámetro (`ir.config_parameter`) | Default |
|-----------------------------------|---------|
| `bo_jira_connector.jira_url` | — |
| `bo_jira_connector.jira_email` | — |
| `bo_jira_connector.jira_api_token` | — |
| `bo_jira_connector.api_timeout` | `60` |

### Endpoints Jira utilizados

| Endpoint | Uso |
|----------|-----|
| `GET /rest/api/3/myself` | Test conexión |
| `GET /rest/api/3/project/search` | Proyectos |
| `GET /rest/api/3/user/search` | Usuarios |
| `POST /rest/api/3/search/jql` | Issues con worklogs en periodo |
| `GET /rest/api/3/issue/{key}/worklog` | Detalle de horas |

---

## 10. Limitaciones conocidas

- Diseñado para **Jira Cloud** con worklogs nativos (no Tempo Timesheets API).
- La búsqueda de usuarios itera queries alfabéticas; en instancias muy grandes puede tardar.
- El enlace proyecto/empleado por nombre/email es heurístico; revisar manualmente tras la primera sync.
- Worklogs en issues archivados o sin permiso de lectura pueden no importarse.

---

## 11. Soporte

**BackOffice SAS** — [https://boffice.cloud](https://boffice.cloud)

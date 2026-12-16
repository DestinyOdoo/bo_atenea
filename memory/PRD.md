# PRD - Destiny License Manager - API Log Feature

## Fecha: Enero 2026

## Problema Original
Agregar un nuevo smart button en el módulo `destiny_license_manager` para visualizar los logs de todas las llamadas API realizadas a cada licencia, junto con un submenú en el módulo para ver todos los logs.

## Arquitectura
- **Plataforma**: Odoo 17
- **Módulo**: destiny_license_manager
- **Rama**: stage (repositorio odoo_destiny)

## Requisitos Implementados

### 1. Nuevo Modelo `license.api.log`
- Almacena todas las llamadas a los endpoints de licencias
- Campos: endpoint, método HTTP, request/response payload, status, status_code, error_message, IP, user_agent, tiempo de respuesta

### 2. Smart Button en `license.client`
- Nuevo botón "Logs API" en la vista de formulario de clientes
- Muestra el conteo de logs asociados al cliente
- Al hacer clic, filtra los logs por ese cliente específico

### 3. Submenú "Logs de API"
- Ubicado en: Licencias → Monitoreo → Logs de API
- Vista de árbol con filtros por estado, fecha, endpoint
- Vista de formulario detallada con payloads formateados

### 4. Logging Automático
- Todos los endpoints (`/api/license/validate`, `/api/license/verify`, `/api/license/info`) registran logs automáticamente
- Se captura: payload de request/response, status, tiempo de respuesta, errores con traceback

## Archivos Modificados/Creados
- `models/license_api_log.py` (NUEVO)
- `models/__init__.py` (MODIFICADO)
- `models/license_client.py` (MODIFICADO)
- `views/license_api_log_views.xml` (NUEVO)
- `views/license_client_views.xml` (MODIFICADO)
- `views/menu_views.xml` (MODIFICADO)
- `security/ir.model.access.csv` (MODIFICADO)
- `__manifest__.py` (MODIFICADO)
- `controllers/license_controller.py` (MODIFICADO)

## Próximos Pasos / Backlog
- P1: Agregar cron job para limpiar logs antiguos (>90 días)
- P2: Dashboard con gráficos de estadísticas de llamadas API
- P2: Exportar logs a CSV/Excel
- P3: Alertas por email cuando hay muchos errores consecutivos

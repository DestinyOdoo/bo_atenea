# 🔐 BackOffice License Manager

## Sistema de Gestión de Licencias para Módulos Odoo

### Descripción

Módulo servidor que gestiona las licencias de clientes y proporciona validación remota mediante tokens JWT.

---

## ✨ Características

- 📄 **Gestión de Clientes con Licencias**
  - Registro de clientes y empresas
  - UUID de base de datos y dominio
  - Información del servidor

- 🔑 **Tipos de Licencia**
  - **Suscripción:** Renovación periódica (mensual, trimestral, semestral, anual)
  - **Perpetua:** Compra única sin fecha de expiración

- 🔐 **Generación de Tokens JWT**
  - Tokens con expiración configurable (15 días por defecto)
  - Clave secreta generada automáticamente
  - Validación de UUID y dominio

- 📊 **Monitoreo y Auditoría**
  - Historial de tokens generados
  - Log de todas las validaciones (exitosas y fallidas)
  - Estadísticas por cliente

- 🔄 **Automatización**
  - Renovación automática de suscripciones
  - Detección de licencias expiradas
  - Limpieza de tokens antiguos

- 🌐 **API REST**
  - `/api/license/validate` - Validar y obtener token
  - `/api/license/verify` - Verificar token existente
  - `/api/license/info` - Obtener información de licencia
  - `/api/license/admin/client` - Crear cliente (`license.client`) con API key en cabecera

---

## 📦 Instalación

1. Copiar el módulo a la carpeta de addons de Odoo:
   ```bash
   cp -r destiny_license_manager /path/to/odoo/addons/
   ```

2. Actualizar lista de módulos en Odoo:
   - Aplicaciones → Actualizar Lista de Aplicaciones

3. Instalar el módulo:
   - Buscar "BackOffice License Manager"
   - Hacer clic en "Instalar"

4. Configurar permisos:
   - Asignar el grupo "Gestor de Licencias" a los usuarios que gestionarán licencias

---

## 🚀 Uso

### Crear un Cliente con Licencia

1. Ir a **Licencias → Gestión → Clientes**
2. Hacer clic en **Crear**
3. Completar la información:
   - **Nombre del Cliente**
   - **Email y Teléfono**
   - **UUID de Base de Datos del cliente** (obtener con `select value from ir_config_parameter where key='database.uuid';`)
   - **Dominio** (ej: cliente.odoo.com)
   - **Tipo de Licencia:** Suscripción o Perpetua
   - **Fecha de Inicio y Expiración** (si es suscripción)
   - **Módulos Licenciados** (separados por coma)

4. Hacer clic en **Guardar**
5. Hacer clic en **Activar**

### Validar una Licencia (API)

El cliente se conectará automáticamente usando el módulo `bo_license_client`, pero también puedes probar manualmente:

```bash
curl -X POST https://tu-servidor.odoo.com/api/license/validate \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "call",
    "params": {
      "database_uuid": "abc123-def456-ghi789",
      "domain": "cliente.odoo.com"
    },
    "id": 1
  }'
```

**Respuesta exitosa:**
```json
{
  "success": true,
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "message": "Licencia válida. Token generado exitosamente.",
  "expiration": "2025-02-15T10:30:00",
  "license_type": "subscription",
  "client_name": "Empresa XYZ",
  "modules": "module_a,module_b"
}
```

### Ver Tokens Generados

1. Ir a **Licencias → Monitoreo → Tokens**
2. Filtrar por cliente o estado
3. Ver detalles del token (payload, fecha de expiración, usos)

### Ver Historial de Validaciones

1. Ir a **Licencias → Monitoreo → Validaciones**
2. Filtrar por cliente, fecha o estado
3. Ver detalles (IP, user agent, errores)

### Renovar una Suscripción

1. Abrir el cliente en **Licencias → Gestión → Clientes**
2. Hacer clic en **Renovar Suscripción**
3. La fecha de expiración se extenderá según el periodo configurado

---

## ⚙️ Configuración

### Cambiar la Clave Secreta JWT

La clave se genera automáticamente, pero puedes cambiarla:

1. Ir a **Configuración → Técnico → Parámetros → Parámetros del Sistema**
2. Buscar la clave `license.jwt_secret`
3. Modificar el valor
4. **IMPORTANTE:** Esto invalidará todos los tokens existentes

### Configurar Cron Jobs

El módulo incluye crons automáticos:

1. **Verificar Licencias Expiradas** (diario)
   - Marca licencias de suscripción expiradas como "Expiradas"

2. **Renovación Automática** (diario)
   - Renueva automáticamente licencias con `auto_renew=True` 7 días antes de expirar

3. **Limpiar Tokens Antiguos** (semanal)
   - Elimina tokens expirados con más de 30 días de antigüedad

Para configurarlos:
- Ir a **Configuración → Técnico → Automatización → Acciones Programadas**
- Buscar "License" y modificar la frecuencia si es necesario

---

## 📚 API REST - Documentación Completa

### 1. Validar Licencia y Obtener Token

**Endpoint:** `POST /api/license/validate`

**Parámetros:**
```json
{
  "database_uuid": "string (requerido)",
  "domain": "string (requerido)",
  "api_key": "string (opcional)",
  "server_info": "object (opcional)"
}
```

**Respuesta Exitosa:**
```json
{
  "success": true,
  "token": "JWT_TOKEN",
  "message": "Licencia válida. Token generado exitosamente.",
  "expiration": "2025-02-15T10:30:00",
  "license_type": "subscription",
  "client_name": "Empresa XYZ",
  "modules": "module_a,module_b"
}
```

**Respuesta de Error:**
```json
{
  "success": false,
  "token": null,
  "message": "Cliente no encontrado",
  "error": "Detalle del error"
}
```

### 2. Verificar Token

**Endpoint:** `POST /api/license/verify`

**Parámetros:**
```json
{
  "token": "string (requerido)"
}
```

**Respuesta:**
```json
{
  "valid": true,
  "message": "Token válido",
  "payload": {
    "iss": "backoffice-license-server",
    "sub": "123",
    "database_uuid": "abc123",
    "domain": "cliente.odoo.com",
    "license_type": "subscription"
  }
}
```

### 3. Obtener Información de Licencia

**Endpoint:** `POST /api/license/info`

**Parámetros:**
```json
{
  "database_uuid": "string (opcional)",
  "api_key": "string (opcional)"
}
```

**Respuesta:**
```json
{
  "success": true,
  "license_info": {
    "client_name": "Empresa XYZ",
    "license_type": "subscription",
    "state": "active",
    "start_date": "2025-01-01",
    "expiration_date": "2025-12-31",
    "domain": "cliente.odoo.com",
    "modules": "module_a,module_b",
    "last_validation": "2025-01-31T10:30:00"
  }
}
```

### 4. Crear cliente de licencia (API administrativa)

**Endpoint:** `POST /api/license/admin/client`  
**Tipo:** HTTP JSON (no JSON-RPC). **Autenticación:** cabecera `X-API-Key: <clave>` o `Authorization: Bearer <clave>`.

**Configuración obligatoria:** en **Configuración → Técnico → Parámetros del Sistema**, crear el parámetro `license.manager.admin_api_key` con un valor secreto largo (por ejemplo generado con `openssl rand -hex 32`). Sin este parámetro el endpoint responde 401.

**Cuerpo JSON (campos obligatorios):** `client_name`, `client_email`, `database_uuid`, `domain`.  
Opcionales: `company_name`, `client_phone`, `server_info`, `notes`, `license_type` (`subscription` / `perpetual`), `start_date`, `expiration_date`, `subscription_period`, `auto_renew`, `state` (`draft`, `active`, `suspended`, `expired`, `cancelled`).  
Módulos licenciados: `licensed_modules` (texto o lista), o `modules` (mismo uso), o `module` (un solo nombre técnico); si envías varios a la vez se fusionan y deduplican.  
Si envías `"activate": true` y no indicas `state: "active"`, tras crear se llama a la activación estándar. Con `state: "active"` y suscripción hace falta `expiration_date`.

**Ejemplo con curl:**

```bash
curl -X POST "https://tu-servidor.odoo.com/api/license/admin/client" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: TU_CLAVE_ADMIN" \
  -d '{
    "client_name": "Empresa Demo",
    "client_email": "contacto@empresa.com",
    "database_uuid": "abc123-def456",
    "domain": "cliente.odoo.com",
    "license_type": "subscription",
    "expiration_date": "2026-12-31",
    "state": "active",
    "modules": ["bo_license_client", "sale"],
    "activate": false
  }'
```

**Respuesta 201:** incluye `id`, `client_api_key` (clave del cliente para validaciones), `state`, etc. Las peticiones quedan registradas en **Licencias → Monitoreo → Logs API**.

---

## 🔒 Seguridad

- Los tokens JWT están firmados con HS256
- La clave secreta se genera aleatoriamente con 48 bytes
- Los tokens incluyen validación de UUID y dominio
- Las validaciones fallidas se registran con IP y detalles
- Los tokens se pueden revocar manualmente

---

## 🛠️ Desarrollo

### Estructura del Código

```
destiny_license_manager/
├── models/
│   ├── license_client.py      # Modelo de clientes
│   ├── license_token.py       # Modelo de tokens JWT
│   └── license_validation.py  # Modelo de validaciones
├── controllers/
│   └── license_controller.py  # API REST
├── security/
│   ├── license_security.xml   # Grupos y reglas
│   └── ir.model.access.csv    # Permisos de acceso
└── views/
    ├── license_client_views.xml
    ├── license_token_views.xml
    ├── license_validation_views.xml
    └── menu_views.xml
```

### Dependencias Python

```txt
PyJWT>=2.8.0
requests>=2.31.0
```

Instalar:
```bash
pip install PyJWT requests
```

---

## 🐛 Solución de Problemas

### Error: "No module named 'jwt'"

**Solución:**
```bash
pip install PyJWT
```

### Error: "Clave secreta JWT no encontrada"

**Solución:** Se generará automáticamente en la primera validación, pero puedes forzarla:
```python
# En Odoo shell
env['license.token']._get_jwt_secret()
```

### Los tokens no se validan

**Verificar:**
1. Que el UUID del cliente coincida exactamente
2. Que el dominio coincida exactamente
3. Que la licencia esté en estado "Activa"
4. Que no haya expirado (para suscripciones)

---

## 📝 Changelog

### Version 1.0.0 (2025-01-31)

- ✨ Lanzamiento inicial
- ✅ Gestión de clientes con licencias
- ✅ Generación de tokens JWT
- ✅ API REST para validación
- ✅ Historial de validaciones
- ✅ Renovación automática de suscripciones

---

## 📞 Soporte

Para soporte técnico, contactar a:
- **Email:** soporte@boffice.clout
- **Web:** https://www.boffice.cloud/

---

## ©️ Licencia

LGPL-3

© 2025 BackOffice. Todos los derechos reservados.

# Control de calidad — BackOffice Google Workspace

**Módulo:** `bo_ws_google`  
**Versión a validar:** `17.0.1.0.0`  
**Odoo:** 17.0  
**Alcance:** configuración Google Admin SDK, creación/suspensión de usuarios Gmail, cambio de contraseña, catálogo de grupos y sincronización de membresías

Este documento es el instructivo para **Control de calidad**. Se centra en **cómo dejar el ambiente**, **qué probar** y **dónde revisar** cada resultado.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u bo_ws_google --stop-after-init
```

Dependencias Python (en el entorno del servidor Odoo):

```bash
pip install google-api-python-client google-auth
```

Tras actualizar:

1. Iniciar sesión con un usuario **Administrador** del módulo.
2. Ir a **Google Workspace → Configuración**.
3. Completar JSON de cuenta de servicio + correo administrador delegado.
4. Pulsar **Probar conexión**.
5. Guardar.

> Sin JSON válido y admin delegado, **todas** las acciones de API fallan. QA debe validar primero la conexión antes del resto de bloques.

---

## 2. Configuración inicial del módulo

### 2.1 Permisos

**Ajustes → Usuarios → [usuario] → grupo Google Workspace**

| Grupo | Para quién | Qué debe ver |
|-------|------------|--------------|
| **Google Workspace / Usuario** | Operador / QA operativo | Empleados Workspace, Grupos de Gmail, botones de acción |
| **Google Workspace / Administrador** | Líder QA / Admin | Lo anterior + **Registros de Operación** + **Configuración** |

Sin estos grupos **no aparece** el menú **Google Workspace**.

> Los grupos del módulo **no implican** `hr.group_hr_user`. Un operador puede gestionar Gmail sin abrir la app Empleados nativa.

### 2.2 Ajustes (bloque Google Workspace)

**Ruta:** Google Workspace → Configuración (o Ajustes → app Google Workspace)

| Campo | Valor recomendado para QA | Notas |
|-------|---------------------------|--------|
| **JSON Cuenta de Servicio** | JSON completo de la SA de prueba | Debe tener Domain-Wide Delegation |
| **Correo Administrador Delegado** | Admin de Workspace de QA | Subject de la delegación |
| **Dominio Workspace** | `dominio-qa.com` (opcional) | Solo referencia; no bloquea operaciones |

Guardar siempre después de cambiar estos valores.

### 2.3 Requisitos en Google Cloud / Admin Console

Antes de probar API debe existir:

1. **Proyecto Google Cloud** con Admin SDK API habilitada.
2. **Cuenta de servicio** con clave JSON descargada.
3. **Domain-Wide Delegation** activa en la SA.
4. En **Admin Console → Seguridad → Controles de API → Delegación a nivel de dominio**, scopes autorizados:
   - `https://www.googleapis.com/auth/admin.directory.user`
   - `https://www.googleapis.com/auth/admin.directory.group`
   - `https://www.googleapis.com/auth/admin.directory.group.member`
5. Un **administrador de Workspace** (correo) usado como subject.

### 2.4 Datos maestros en Odoo

1. Al menos **un empleado** con `work_email` en el dominio de Workspace de QA.
2. El correo **no debe existir** ya en Google si se va a probar creación (o usar un alias de prueba libre).
3. Grupos de Gmail: crear manualmente o sincronizar catálogo desde Configuración.

---

## 3. Indicaciones especiales para QA

1. **Probar conexión primero.** Si falla, no seguir con crear/suspender/grupos.
2. **El correo de trabajo es la clave.** Sin `work_email` no se crea usuario.
3. **La contraseña al crear es aleatoria.** No se muestra en pantalla; en QA validar solo que el usuario quedó `Activo` con `gmail_user_id`.
4. **Cambiar contraseña** usa el wizard; exigir cambio en próximo inicio debe quedar activo por defecto.
5. **Suspender ≠ eliminar.** El usuario queda `Inactivo/Suspendido` y se puede **Reactivar**.
6. **Sincronizar grupos** solo agrega membresías (insert). Si ya pertenece (HTTP 409), el log lo registra como éxito/aviso, no como fallo bloqueante.
7. **Sincronizar catálogo** (Configuración) trae grupos desde Google al modelo `bo.ws.google.group`.
8. **Logs son la pieza central.** Toda operación deja fila en Registros de Operación.
9. **No confundir con HR nativo.** Las vistas de Empleados Workspace son propias del módulo.
10. **Permisos limpios.** Usuario ve menú operativo; solo Administrador ve logs y ajustes.

---

## 4. Dónde revisar cada cosa

### 4.1 Menú del módulo

```
Google Workspace
├── Empleados Workspace     → pieza central de QA operativa
├── Grupos de Gmail         → catálogo local / sincronizado
├── Registros de Operación  → auditoría API (solo Admin)
└── Configuración           → JSON, admin, prueba conexión (solo Admin)
```

### 4.2 Empleado Workspace

**Google Workspace → Empleados Workspace**

| Qué validar | Dónde |
|-------------|--------|
| Datos base | Nombre, Correo de Trabajo, Departamento, Cargo |
| Estado Gmail | Statusbar: Sin Cuenta / Activo / Inactivo |
| ID Google | `gmail_user_id` tras crear |
| Cuenta creada | check `gmail_account_created` |
| Grupos asignados | pestaña Grupos de Gmail |
| Acciones | botones header + Sincronizar Grupos |

### 4.3 Registros de Operación

**Google Workspace → Registros de Operación**

| `action_type` | Cuándo aparece |
|---------------|----------------|
| `test_connection` | Probar conexión |
| `create` | Crear en Gmail |
| `inactivate` | Suspender |
| `reactivate` | Reactivar |
| `password` | Wizard contraseña |
| `groups` | Sync membresía a un grupo |
| `sync_groups` | Sync catálogo desde Configuración |

Revisar: `success`, `http_status`, `detail`, `error_message`, `employee_id`.

### 4.4 Grupos de Gmail

**Google Workspace → Grupos de Gmail**

| Qué validar | Dónde |
|-------------|--------|
| Catálogo sincronizado | Árbol: name, email, google_group_id |
| Alta manual | Formulario con email único |
| Asignación a empleado | M2M en ficha Empleado Workspace |

---

## 5. Plan de pruebas

Orden sugerido. Completar bloque A (conexión) antes de B–D.

### Bloque A — Arranque y conexión

**Precondición:** módulo instalado, dependencias Python ok, SA + admin configurados.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| A1 | Instalación / update | `-u bo_ws_google` | Módulo carga, menú visible | Apps + menú raíz |
| A2 | Grupos seguridad | Sin grupo vs Usuario vs Admin | Sin grupo no ve menú; Admin ve Logs/Config | Usuarios / menús |
| A3 | Independencia HR | Usuario solo Workspace | No ve app Empleados nativa | Menú Apps |
| A4 | Config incompleta | Vaciar JSON y probar conexión | UserError de configuración | Notificación / log |
| A5 | Probar conexión OK | JSON + admin correctos | Notificación éxito + log `test_connection` success | Config + Logs |
| A6 | Sync catálogo grupos | Botón en Configuración | Grupos creados/actualizados | Grupos + log `sync_groups` |

### Bloque B — Usuarios Gmail

**Precondición:** A5 OK. Empleado con `work_email` libre en el dominio QA.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| B1 | Sin correo de trabajo | Empleado sin `work_email` → Crear | UserError | Empleado |
| B2 | Crear usuario | Crear en Gmail | `gmail_status=active`, ID Google, log create 200 | Empleado + Logs |
| B3 | Crear duplicado | Reintentar Crear | UserError (ya vinculada) o error Google 409 | Empleado / Logs |
| B4 | Suspender | Inactivar en Gmail | `gmail_status=suspended`, log inactivate | Empleado + Logs |
| B5 | Reactivar | Reactivar en Gmail | `gmail_status=active`, log reactivate | Empleado + Logs |
| B6 | Cambiar contraseña | Wizard con nueva clave | Log `password` success | Wizard + Logs |
| B7 | Password sin cuenta | Wizard sobre empleado sin Gmail | UserError | Wizard |

### Bloque C — Grupos

**Precondición:** hay grupos en catálogo (manual o A6). Usuario creado (B2).

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C1 | Sync sin grupos | Empleado sin M2M → Sync | UserError “asigne al menos un grupo” | Empleado |
| C2 | Agregar a grupo | Asignar 1+ grupos → Sync | Log `groups` success; miembro en Admin Console | Logs + Google Admin |
| C3 | Ya es miembro | Sync de nuevo | Log 409 / “ya pertenece”; no rompe flujo | Logs |
| C4 | Email de grupo inválido | Grupo con email inexistente | Error en log + UserError | Logs |

### Bloque D — Seguridad y UX

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| D1 | Usuario no ve Config | Login con grupo Usuario | No menú Configuración ni Logs | Menú |
| D2 | Admin ve todo | Login Administrador | Ve Logs + Config | Menú |
| D3 | Vistas propias | Abrir Empleados Workspace | Form/tree dedicados (no form HR nativo) | Acción |
| D4 | Filtros búsqueda | Con/Sin cuenta Gmail | Filtra correctamente | Search |

---

## 6. Checklist de salida

- [ ] A1–A6 OK (instalación, permisos, conexión, catálogo)
- [ ] B2 crear usuario + B4 suspender + B5 reactivar
- [ ] B6 cambio de contraseña
- [ ] C2 sincronización de membresía verificada en Admin Console
- [ ] Logs coherentes (success/error) por cada acción
- [ ] Usuario sin grupo Admin no ve Config/Logs
- [ ] Dependencias Python documentadas en el entorno

**Fallo bloqueante:** conexión que “parece OK” pero crea usuarios en dominio incorrecto; suspensión que no cambia estado en Google; sync de grupos que reporta éxito sin membresía real; filtración de permisos hacia app HR nativa no deseada.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| No aparece el menú | Grupo Usuario/Administrador en el usuario |
| Error de configuración | JSON + admin delegado guardados |
| 401 / unauthorized_client | Domain-Wide Delegation / scopes en Admin Console |
| 403 | Admin delegado sin privilegios o scopes incompletos |
| 404 al crear | Dominio del `work_email` no pertenece al Workspace |
| 409 al crear | El correo ya existe en Google |
| 409 al agregar grupo | Ya es miembro (esperado, no bloqueante) |
| No hay `google_group_id` | Ejecutar sync catálogo desde Configuración |
| ImportError google | `pip install google-api-python-client google-auth` |

---

## 8. Parámetros técnicos

Ajustes → Técnico → Parámetros del sistema (filtrar `bo_ws_google`).

| Clave | Uso |
|-------|-----|
| `bo_ws_google.service_account_json` | JSON cuenta de servicio |
| `bo_ws_google.delegated_admin_email` | Subject / admin delegado |
| `bo_ws_google.default_domain` | Dominio de referencia (opcional) |

### Modelos principales

| Modelo | Uso |
|--------|-----|
| `hr.employee` (extendido) | Campos Gmail + acciones |
| `bo.ws.google.group` | Catálogo de grupos |
| `bo.ws.google.log` | Auditoría de operaciones |
| `bo.ws.google.service` | AbstractModel puente API |
| `bo.ws.google.change.password.wizard` | Cambio de contraseña |

---

## 9. Flujo operativo resumido

1. Configurar conexión y **Probar conexión**.
2. (Opcional) **Sincronizar catálogo de grupos**.
3. Abrir **Empleados Workspace** → seleccionar/crear empleado con correo.
4. **Crear en Gmail**.
5. Asignar grupos en la pestaña → **Sincronizar Grupos con Gmail**.
6. Gestionar ciclo de vida: contraseña / suspender / reactivar.
7. Auditar en **Registros de Operación**.

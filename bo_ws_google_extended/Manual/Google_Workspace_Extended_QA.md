# Control de calidad — BackOffice Google Workspace Extended

**Módulo:** `bo_ws_google_extended`  
**Versión a validar:** `17.0.1.0.1`  
**Depende de:** `bo_ws_google` `17.0.1.0.0`  
**Odoo:** 17.0  
**Alcance:** correos configurables (alta Gmail, grupos, baja), flujo de solicitud/aprobación de baja, backup, eliminación y trazabilidad

Este documento es el instructivo para **Control de calidad** del módulo extendido. Complementa el manual de `bo_ws_google`. Validar primero la conexión Google del módulo base antes de ejecutar estos bloques.

---

## 1. Cómo actualizar el módulo en QA

```bash
odoo-bin -d NOMBRE_BD -u bo_ws_google,bo_ws_google_extended --stop-after-init
```

Tras actualizar:

1. Verificar que **bo_ws_google** sigue con conexión OK (Probar conexión).
2. Ir a **Google Workspace → Configuración → Correos y baja de cuentas**.
3. Revisar las **5 plantillas** y el **aprobador predeterminado**.
4. Guardar.

> Si las plantillas están vacías, el módulo usa las predeterminadas instaladas con el módulo. QA puede personalizarlas desde **Administrar plantillas de correo**.

---

## 2. Configuración inicial

### 2.1 Prerrequisitos

| Requisito | Dónde |
|-----------|--------|
| `bo_ws_google` instalado y conectado | Configuración → Probar conexión |
| Servidor de correo saliente operativo | Ajustes → Técnico → Correo |
| Empleado con `work_email` en dominio Workspace | Empleados Workspace |
| Empleado con **Dirección privada (partner)** y email personal | Campo `address_home_id` |
| Aprobador predeterminado (usuario interno) | Configuración extended |

### 2.2 Plantillas configurables

**Ruta:** Google Workspace → Configuración → bloque **Correos y baja de cuentas**

| Plantilla | Cuándo se envía | Destinatario |
|-----------|-----------------|--------------|
| Cuenta Gmail creada | Tras **Crear en Gmail** | Correo personal del empleado |
| Asociación a grupo | Tras sync de un grupo **nuevo** | Correo personal |
| Solicitud de baja | Al enviar solicitud | Aprobador |
| Baja aprobada | Tras aprobar y ejecutar | Correo personal |
| Baja rechazada | Tras rechazar con wizard | Correo personal |

Variables útiles en plantillas de empleado (`hr.employee`):

- `object.work_email` — correo corporativo Gmail
- `object.ws_google_personal_email` — correo personal calculado
- `ctx['temp_password']` — contraseña temporal (solo plantilla de alta)
- `ctx['group_name']`, `ctx['group_email']` — solo plantilla de grupos

### 2.3 Opciones de baja

| Campo | Uso QA |
|-------|--------|
| **Aprobador predeterminado** | Se precarga en wizard de solicitud |
| **Bloquear contraseña al enviar** | Si activo, cambia password en Google al enviar solicitud |

### 2.4 Acciones al aprobar (wizard solicitud)

| Valor | Comportamiento |
|-------|----------------|
| Suspender cuenta | Suspende en Google; `gmail_status = suspended` |
| Suspender y respaldar | Backup JSON adjunto + suspende |
| Respaldar y eliminar | Backup JSON + elimina usuario en Google; limpia campos Gmail en Odoo |

---

## 3. Indicaciones especiales para QA

1. **Correo personal obligatorio** para notificaciones. Sin `address_home_id.email` falla el envío al crear Gmail o notificar grupos.
2. **La contraseña temporal solo viaja por correo** (plantilla de alta). No se guarda en Odoo.
3. **Grupos notificados una sola vez.** Campo `gmail_notified_group_ids` evita correos duplicados al re-sincronizar.
4. **Inactivar directo está oculto.** Solo flujo **Solicitar baja Gmail** → aprobación.
5. **Rechazo usa wizard obligatorio.** Botón Rechazar abre asistente; motivo es requerido.
6. **Backup es JSON** con perfil Google + membresías de grupos. Se adjunta a la solicitud.
7. **Trazabilidad triple:** chatter de solicitud, pestaña Trazabilidad, logs en `bo.ws.google.log`.
8. **Usuario puede crear solicitudes; solo Admin aprueba/rechaza.**
9. **Una solicitud pendiente por empleado.** No permitir duplicados en draft/submitted.
10. **Probar correo real** en ambiente QA con buzón de prueba del empleado y del aprobador.

---

## 4. Dónde revisar cada cosa

### 4.1 Menú extendido

```
Google Workspace
├── Empleados Workspace        → Solicitar baja / correo personal / grupos notificados
├── Solicitudes de baja Gmail  → pieza central del flujo de baja
├── Grupos de Gmail
├── Registros de Operación     → backup / delete / password
└── Configuración              → plantillas + aprobador + bloqueo contraseña
```

### 4.2 Empleado Workspace (campos nuevos)

| Campo / botón | Uso |
|---------------|-----|
| Dirección privada (partner) | Fuente del correo personal |
| Correo personal (notificaciones) | Calculado; debe tener valor |
| Solicitar baja Gmail | Abre wizard (solo cuenta activa) |
| Grupos Gmail notificados | Tags de grupos ya notificados |
| Smart button Solicitudes baja | Historial de solicitudes |

### 4.3 Solicitud de baja

| Qué validar | Dónde |
|-------------|--------|
| Estado del flujo | Statusbar: Borrador → Pendiente → Ejecutada / Rechazada |
| Acción elegida | `deactivation_action` |
| Contraseña bloqueada | `password_locked` |
| Backup | `backup_done` + adjunto JSON |
| Cuenta eliminada | `account_deleted` |
| Motivo rechazo | Visible solo si rechazada |
| Trazas | Pestaña Trazabilidad |
| Chatter | Mensajes de envío/aprobación/rechazo |

---

## 5. Plan de pruebas

Completar bloque **A del manual base** (`bo_ws_google`) antes de iniciar.

### Bloque G — Correos de alta y grupos

**Precondición:** empleado QA con partner privado con email válido; plantillas configuradas.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| G1 | Sin correo personal | Empleado sin partner/email → Crear Gmail | UserError | Formulario empleado |
| G2 | Correo alta Gmail | Crear en Gmail | Correo personal recibido con work_email + temp_password | Buzón + logs |
| G3 | Plantilla personalizada | Cambiar plantilla en Config → crear otro usuario | Usa plantilla nueva | Correo recibido |
| G4 | Sync grupo nuevo | Asignar grupo + Sync | Correo con group_name/email | Buzón + gmail_notified_group_ids |
| G5 | Re-sync mismo grupo | Sync otra vez | **No** reenvía correo | gmail_notified_group_ids sin cambio |
| G6 | Segundo grupo | Agregar otro grupo + Sync | Solo correo del grupo nuevo | Buzón |

### Bloque H — Solicitud y aprobación de baja

**Precondición:** cuenta Gmail activa; aprobador configurado.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| H1 | Solicitud suspend | Wizard → Suspender → Enviar | Estado Pendiente; correo al aprobador | Solicitud + buzón |
| H2 | Bloqueo contraseña | Con check activo al enviar | password_locked=True; traza password_locked | Solicitud + Logs |
| H3 | Aprobar suspend | Admin → Aprobar y ejecutar | done; gmail_status=suspended | Empleado + trazas |
| H4 | Aprobar backup | Acción suspend_backup | Adjunto JSON + suspended | backup_attachment_id |
| H5 | Aprobar delete | Acción suspend_backup_delete | Cuenta eliminada en Google; campos Gmail limpios | Admin Console + empleado |
| H6 | Rechazar sin motivo | Rechazar → wizard vacío | No permite confirmar | Wizard |
| H7 | Rechazar con motivo | Wizard con texto → Confirmar | rejected; correo empleado con motivo | Solicitud + buzón |
| H8 | Solicitud duplicada | Segunda solicitud mismo empleado | UserError | Wizard |
| H9 | Usuario no admin aprueba | Usuario sin grupo Admin | UserError | Solicitud |
| H10 | Botón inactivar oculto | Abrir empleado activo | No aparece Inactivar directo | Formulario |

### Bloque I — Seguridad y plantillas

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| I1 | Admin plantillas | Botón Administrar plantillas | Lista filtrada hr.employee + deactivation.request | Acción |
| I2 | Aprobador default | Wizard sin elegir aprobador | Usa aprobador de Config | Solicitud |
| I3 | Trazas completas | Flujo H1 completo | Filas created/submitted/approved/suspended/email | Trazabilidad |

---

## 6. Checklist de salida

- [ ] G2 correo alta con contraseña temporal
- [ ] G4/G5 notificación grupal sin duplicados
- [ ] H1–H3 flujo solicitud → aprobación suspend
- [ ] H4 backup JSON descargable
- [ ] H5 eliminación verificada en Admin Console
- [ ] H7 rechazo con wizard y correo al empleado
- [ ] H10 sin inactivación directa
- [ ] Plantillas editables desde Configuración

**Fallo bloqueante:** contraseña temporal visible en logs Odoo; baja ejecutada sin aprobación; backup vacío o corrupto; eliminación sin traza; correo de grupo en cada sync.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| No llega correo de alta | Partner privado + servidor saliente Odoo |
| Correo sin contraseña | Plantilla debe usar `ctx['temp_password']` |
| Grupo notifica siempre | gmail_notified_group_ids; solo grupos nuevos en sync |
| No puede solicitar baja | gmail_status debe ser active |
| No puede aprobar | Grupo Administrador Workspace |
| Rechazo no pide motivo | Debe abrir wizard (v17.0.1.0.1+) |
| Backup no generado | Acción debe incluir `_backup` |
| Usuario sigue en Google tras delete | Revisar log action_type=delete |

---

## 8. Parámetros técnicos

| Clave | Uso |
|-------|-----|
| `bo_ws_google_extended.mail_template_account_created_id` | ID plantilla alta |
| `bo_ws_google_extended.mail_template_group_assigned_id` | ID plantilla grupos |
| `bo_ws_google_extended.mail_template_deactivation_request_id` | ID plantilla solicitud |
| `bo_ws_google_extended.mail_template_deactivation_approved_id` | ID plantilla aprobada |
| `bo_ws_google_extended.mail_template_deactivation_rejected_id` | ID plantilla rechazada |
| `bo_ws_google_extended.default_approver_user_id` | Aprobador default |
| `bo_ws_google_extended.lock_password_on_submit` | True/False |

### Modelos nuevos

| Modelo | Uso |
|--------|-----|
| `bo.ws.google.deactivation.request` | Solicitud de baja |
| `bo.ws.google.deactivation.trace` | Líneas de trazabilidad |
| `bo.ws.google.deactivation.request.wizard` | Alta de solicitud |
| `bo.ws.google.deactivation.reject.wizard` | Rechazo con motivo |

---

## 9. Flujo resumido

1. Configurar plantillas + aprobador en **Configuración**.
2. Empleado con partner privado y correo personal.
3. **Crear en Gmail** → correo personal con credenciales.
4. **Sync grupos** → correo por grupo nuevo.
5. **Solicitar baja** → wizard → aprobador notificado.
6. Admin **Aprueba** (suspend/backup/delete) o **Rechaza** (wizard motivo).
7. Auditar en solicitud (trazas + chatter) y **Registros de Operación**.

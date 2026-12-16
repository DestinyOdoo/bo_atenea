# Manual de operación — BackOffice Supplier Portal Documents

**Módulo:** `supplier_portal_document`  
**Versión:** `17.0.1.0.0`  
**Autor:** BackOffice SAS — [https://boffice.cloud](https://boffice.cloud)  
**Odoo:** 17.0

---

## 1. Descripción general

El módulo gestiona la **documentación obligatoria de proveedores** desde BackOffice y permite que cada proveedor cargue sus archivos a través del **portal web de Odoo**.

Funcionalidades principales:

- Configuración de tipos de documento requeridos (RUT, certificación bancaria, cédula, etc.)
- Generación automática de líneas de documento al registrar un proveedor
- Carga de archivos vía portal (`/my/supplier/documents`)
- Bloqueo de envío si faltan documentos obligatorios
- Revisión y validación por el equipo BackOffice
- Aislamiento de datos: cada proveedor portal solo ve sus propios documentos

---

## 2. Prerrequisitos

### 2.1 Entorno técnico

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Website** | Módulo `website` recomendado si se usa portal público con dominio propio |
| **Correo** | Para invitar usuarios portal y notificaciones |

### 2.2 Módulos Odoo requeridos

```
base
portal
purchase
mail
```

**Comando de instalación:**

```bash
odoo-bin -d NOMBRE_BD -i supplier_portal_document
```

**Comando de actualización:**

```bash
odoo-bin -d NOMBRE_BD -u supplier_portal_document
```

### 2.3 Configuración previa en Odoo

Antes de usar el módulo, debe existir:

1. Al menos un **tipo de documento** activo en `supplier.document.type`
2. Un **contacto marcado como proveedor** (`supplier_rank > 0`)
3. Un **usuario portal** vinculado al contacto del proveedor
4. Usuarios internos con el grupo **Supplier Portal Documents / Manager**

### 2.4 Tipos de documento precargados

Al instalar el módulo se crean (noupdate):

| Documento | Obligatorio |
|-----------|-------------|
| RUT | Sí |
| Certificación Bancaria | Sí |
| Documento de Identidad | Sí |
| Cámara de Comercio | No |

---

## 3. Instalación y permisos

### 3.1 Grupos de seguridad

| Grupo | Permisos |
|-------|----------|
| **Supplier Portal Documents / Manager** | CRUD completo en tipos y líneas, menús de configuración y revisión. Incluye permisos de compras (`purchase.group_purchase_user`) |
| **Portal** (`base.group_portal`) | Lectura de tipos activos; lectura/escritura solo de sus propias líneas de documento |

Asignar el grupo Manager en: **Ajustes → Usuarios → [Usuario] → Supplier Portal Documents**.

### 3.2 Reglas de registro (aislamiento)

| Modelo | Regla portal |
|--------|----------------|
| `supplier.document.line` | `[('partner_id', '=', user.partner_id.id)]` — solo sus documentos |
| `supplier.document.type` | Solo tipos activos, lectura |

### 3.3 Menús disponibles

```
Documentación Proveedores
├── Tipos de Documento
├── Documentos de Proveedores
└── Proveedores en Revisión
```

---

## 4. Configuraciones adicionales

### 4.1 Tipos de documento

**Ruta:** Documentación Proveedores → Tipos de Documento

| Campo | Descripción |
|-------|-------------|
| **Nombre** | Ej. RUT, Certificación Bancaria |
| **Obligatorio** | Si debe tener archivo antes de enviar a validación |
| **Instrucciones** | Texto visible al proveedor en el portal |
| **Activo** | Solo los tipos activos generan líneas automáticas |

### 4.2 Crear proveedor y líneas automáticas

Al crear un contacto con **proveedor** activo (`supplier_rank > 0`), el sistema genera automáticamente una línea vacía (`draft`) por cada tipo de documento activo.

Si un contacto existente se marca como proveedor después, también se generan las líneas faltantes.

### 4.3 Usuario portal del proveedor

**Ruta:** Contactos → [Proveedor] → botón **Conceder acceso portal**

1. Crear o vincular usuario con tipo **Portal**
2. El `partner_id` del usuario debe ser el contacto del proveedor
3. El proveedor debe tener `supplier_rank > 0`

### 4.4 Pestaña Documentación (BackOffice)

En la ficha del proveedor aparece la pestaña **Documentation** con:

- Estado general: `Pending` / `In Review` / `Validated`
- Lista de líneas con archivo, estado y motivo de rechazo
- Botones por línea: Validar / Rechazar
- Botón principal: **Validate Supplier**

---

## 5. Flujo operativo

```mermaid
flowchart TD
    A[Admin configura tipos de documento] --> B[Se crea proveedor]
    B --> C[Líneas vacías auto-generadas]
    C --> D[Proveedor entra al portal]
    D --> E[Sube archivos por tipo]
    E --> F{¿Todos los obligatorios tienen archivo?}
    F -->|No| G[Alerta + botón bloqueado]
    F -->|Sí| H[Enviar para Validación]
    H --> I[Estado: In Review]
    I --> J[BackOffice revisa líneas]
    J --> K{¿Todas las obligatorias validadas?}
    K -->|No| L[Rechazar o solicitar corrección]
    K -->|Sí| M[Validate Supplier]
    M --> N[Estado: Validated]
```

### 5.1 Estados de la línea de documento

| Estado | Significado |
|--------|-------------|
| `Pending Upload` (draft) | Sin archivo o pendiente de carga |
| `Uploaded` | Archivo cargado, esperando revisión |
| `Validated` | Aprobado por BackOffice |
| `Rejected` | Rechazado; el proveedor puede volver a subir |

### 5.2 Estado del proveedor (`documentation_status`)

| Estado | Cuándo ocurre |
|--------|---------------|
| `Pending` | Proveedor creado, sin envío desde portal |
| `In Review` | Proveedor envió documentación desde portal |
| `Validated` | BackOffice validó todas las líneas obligatorias y aprobó al proveedor |

### 5.3 Rutas del portal

| Ruta | Función |
|------|---------|
| `/my/supplier/documents` | Vista principal de documentos |
| `/my/supplier/documents/upload` | Subida de archivo (POST) |
| `/my/supplier/documents/submit` | Envío para validación (POST) |

---

## 6. Guía de pruebas y validación

### 6.1 Checklist pre-go-live

| # | Verificación | ¿OK? |
|---|-------------|------|
| 1 | Módulo instalado sin errores | ☐ |
| 2 | Tipos de documento configurados | ☐ |
| 3 | Grupo Manager asignado a usuarios internos | ☐ |
| 4 | Proveedor de prueba con `supplier_rank > 0` | ☐ |
| 5 | Líneas de documento auto-generadas en el proveedor | ☐ |
| 6 | Usuario portal creado y vinculado al proveedor | ☐ |
| 7 | Portal accesible en `/my/supplier/documents` | ☐ |
| 8 | Subida de archivos funciona | ☐ |
| 9 | Bloqueo de envío sin obligatorios | ☐ |
| 10 | Validación BackOffice completa el flujo | ☐ |

---

### 6.2 Pruebas funcionales manuales

#### Prueba 1 — Generación automática de líneas

**Objetivo:** Verificar que al crear un proveedor se generan las líneas.

**Pasos:**

1. Ir a **Contactos → Crear**.
2. Nombre: `Proveedor Prueba SA`, marcar como **Proveedor**.
3. Guardar y abrir pestaña **Documentation**.

**Resultado esperado:** Una línea por cada tipo de documento activo (mínimo 4 con data precargada), todas en estado `Pending Upload`.

---

#### Prueba 2 — Proveedor existente marcado como proveedor

**Objetivo:** Líneas se crean al activar proveedor en contacto existente.

**Pasos:**

1. Crear contacto sin marcar como proveedor.
2. Editar y activar **Proveedor**.
3. Revisar pestaña **Documentation**.

**Resultado esperado:** Líneas generadas tras guardar con `supplier_rank > 0`.

---

#### Prueba 3 — Acceso portal y menú

**Objetivo:** Solo proveedores ven la sección de documentos.

**Pasos:**

1. Crear usuario portal vinculado al proveedor de prueba.
2. Iniciar sesión como ese usuario.
3. Ir a `/my` y verificar tarjeta **Documentación de Proveedor**.
4. Acceder a `/my/supplier/documents`.

**Resultado esperado:** Vista con tabla de documentos, instrucciones y formularios de subida.

**Prueba negativa:** Usuario portal de un contacto que no es proveedor → redirección a `/my`.

---

#### Prueba 4 — Subida de archivo

**Objetivo:** Cargar un PDF en una línea.

**Pasos:**

1. En portal, seleccionar archivo en la fila **RUT**.
2. Clic en **Subir**.
3. Verificar mensaje de éxito verde.

**Resultado esperado:** Estado de la línea = `Uploaded`, enlace de descarga visible, archivo en `ir.attachment`.

---

#### Prueba 5 — Bloqueo de envío (documentos faltantes)

**Objetivo:** No permitir envío sin todos los obligatorios.

**Pasos:**

1. Subir solo 1 de 3 documentos obligatorios.
2. Intentar clic en **Enviar para Validación**.

**Resultado esperado:**

- Alerta amarilla listando documentos faltantes
- Botón deshabilitado o bloqueado con texto *Complete los documentos obligatorios*

---

#### Prueba 6 — Envío para validación exitoso

**Objetivo:** Flujo completo desde portal.

**Pasos:**

1. Subir archivos en **RUT**, **Certificación Bancaria** y **Documento de Identidad**.
2. Clic en **Enviar para Validación**.
3. Verificar estado del proveedor.

**Resultado esperado:**

- Mensaje: *Documentation submitted for review*
- `documentation_status` = `In Review`
- Líneas con archivo pasan a `Uploaded`
- Mensaje en chatter del proveedor

---

#### Prueba 7 — Revisión BackOffice

**Objetivo:** Validar líneas individualmente.

**Pasos:**

1. Iniciar sesión como usuario Manager.
2. Ir a **Documentación Proveedores → Proveedores en Revisión**.
3. Abrir proveedor → pestaña **Documentation**.
4. Validar cada línea obligatoria (botón **Validate**).

**Resultado esperado:** Líneas en estado `Validated`.

---

#### Prueba 8 — Validar proveedor

**Objetivo:** Aprobar al proveedor cuando todo está validado.

**Pasos:**

1. Con todas las líneas obligatorias en `Validated`, clic en **Validate Supplier**.

**Resultado esperado:**

- `documentation_status` = `Validated`
- Mensaje en chatter: *Supplier documentation has been fully validated*

**Prueba negativa:** Intentar validar con líneas obligatorias pendientes → error de Odoo con lista de documentos faltantes.

---

#### Prueba 9 — Rechazo de documento

**Objetivo:** Rechazar una línea y permitir nueva carga.

**Pasos:**

1. En BackOffice, rechazar una línea (`Reject`) y escribir motivo.
2. Iniciar sesión como proveedor en portal.
3. Ver motivo de rechazo y volver a subir archivo.

**Resultado esperado:** Línea en `Rejected` con motivo visible; nueva subida cambia estado a `Uploaded`.

---

#### Prueba 10 — Aislamiento de datos (seguridad)

**Objetivo:** Un proveedor no accede a documentos de otro.

**Pasos:**

1. Crear dos proveedores con usuarios portal distintos.
2. Iniciar sesión como Proveedor A.
3. Intentar acceder por URL a una línea de documento del Proveedor B (si se conoce el ID).

**Resultado esperado:** Error de acceso o registro no visible (regla de registro portal).

---

#### Prueba 11 — Nuevo tipo de documento activo

**Objetivo:** Nuevos tipos se agregan a proveedores existentes.

**Pasos:**

1. Crear nuevo tipo de documento activo.
2. Abrir un proveedor existente.
3. Ejecutar manualmente o re-guardar proveedor (según lógica: solo al write con supplier_rank; para tipos nuevos, re-guardar proveedor o usar botón si se agrega en futuro).

**Nota:** La generación actual ocurre en `create` y al marcar `supplier_rank`. Para proveedores ya existentes al agregar un tipo nuevo, re-guardar el proveedor (toggle supplier) o ampliar con un cron/botón en versión futura.

**Workaround de prueba:** Desmarcar y volver a marcar proveedor, o crear proveedor nuevo tras agregar el tipo.

**Resultado esperado:** Nueva línea `draft` para el tipo agregado.

---

### 6.3 Pruebas automatizadas (recomendadas para CI)

El módulo aún no incluye tests en `tests/`. Para agregar en una fase siguiente:

| Caso | Qué validar |
|------|-------------|
| `test_partner_auto_lines` | Líneas al crear proveedor |
| `test_submit_missing_required` | `UserError` si faltan obligatorios |
| `test_validate_supplier` | Estado `validated` solo con líneas OK |
| `test_portal_access_rule` | Portal no lee líneas de otro partner |

**Comando sugerido (cuando existan tests):**

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags supplier_portal_document \
  --stop-after-init \
  -u supplier_portal_document
```

---

### 6.4 Monitoreo en producción

**Menú Proveedores en Revisión:** filtro rápido de proveedores con `documentation_status = in_review`.

**Documentos de Proveedores:** vista con filtro por estado `Uploaded` para cola de revisión.

**Indicadores en ficha del proveedor:** contador de documentos validados en el botón stat.

---

## 7. Solución de problemas frecuentes

| Síntoma | Causa probable | Acción |
|---------|----------------|--------|
| No aparece pestaña Documentation | Contacto no es proveedor | Marcar `supplier_rank > 0` |
| Sin líneas de documento | No hay tipos activos | Crear/activar tipos en configuración |
| Portal redirige a `/my` | Usuario no vinculado a proveedor | Verificar `partner_id` y `supplier_rank` |
| No puede enviar a validación | Faltan obligatorios sin archivo | Subir todos los requeridos |
| No puede validar proveedor | Líneas obligatorias sin validar | Validar cada línea en BackOffice |
| Proveedor ve documentos ajenos | Reglas de seguridad | Verificar `ir.rule` portal instalada |
| Archivo no se sube | Tamaño o permisos | Revisar límite de adjuntos Odoo y permisos portal |

---

## 8. Referencia de modelos

| Modelo | Descripción |
|--------|-------------|
| `supplier.document.type` | Catálogo de documentos requeridos |
| `supplier.document.line` | Instancia por proveedor + archivo + estado |
| `res.partner` | `supplier_document_ids`, `documentation_status` |

### Campos clave en `supplier.document.line`

| Campo | Tipo |
|-------|------|
| `partner_id` | Proveedor |
| `document_type_id` | Tipo de documento |
| `attachment_id` | Archivo (`ir.attachment`) |
| `state` | draft / uploaded / validated / rejected |
| `rejection_reason` | Motivo si fue rechazado |

---

## 9. Soporte

**BackOffice SAS** — [https://boffice.cloud](https://boffice.cloud)

# Manual de operación — BackOffice Supplier Automation Portal

**Módulo:** `bo_supplier_automation_extended`  
**Versión:** `17.0.1.0.1`  
**Autor:** BackOffice SAS — [https://boffice.cloud](https://boffice.cloud)  
**Odoo:** 17.0  
**Depende de:** `bo_supplier_automation` `17.0.1.6.0` o superior, `purchase`, `portal`

Este documento es el **manual de operación**. El instructivo de Control de calidad está en `Manual/Control_de_calidad.md` (también hay versión HTML).

No reemplaza el manual de `bo_supplier_automation` (`README.md` de ese módulo). Aquí se describe solo la carga desde el portal, ligada a la orden de compra.

---

## 1. Descripción general

El módulo permite que el **proveedor**, con el mismo acceso que `/my/purchase`, cargue **una factura o cuenta de cobro (documento soporte)** por cada orden de compra confirmada.

- Página de portal: `/my/tus_facturas` (etiqueta: **Your Invoices** / **Tus facturas**).
- Una sola factura o documento soporte **por orden**. Si falla, puede reintentar.
- El archivo entra al **mismo pipeline** de Supplier Automation (Gemini, impuestos, auditor, DIAN).
- El proveedor ve el estado: **Recibido**, **Procesado** o **Error**.
- En backoffice el log queda con origen **Supplier Portal** y la orden de compra vinculada.

El ingreso por **correo** sigue funcionando sin orden de compra. Este módulo no reemplaza la documentación KYC de `supplier_portal_document`.

---

## 2. Prerrequisitos

### 2.1 Entorno técnico

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Módulo base** | `bo_supplier_automation` instalado y configurado (diarios, producto, Gemini si hay PDF) |
| **Portal de compras** | El proveedor debe poder ver `/my/purchase` |
| **Website / Portal** | Usuario tipo Portal ligado al contacto comercial del proveedor |

### 2.2 Módulos Odoo requeridos

```
bo_supplier_automation
purchase
portal
```

**Comando de instalación:**

```bash
odoo-bin -d NOMBRE_BD -i bo_supplier_automation,bo_supplier_automation_extended --stop-after-init
```

**Comando de actualización:**

```bash
odoo-bin -d NOMBRE_BD -u bo_supplier_automation,bo_supplier_automation_extended --stop-after-init
```

### 2.3 Configuración previa

Antes de usar el portal debe existir:

1. **Supplier Automation** operativo (NIT de compañía, diarios de compra, producto fallback). Ver el README de `bo_supplier_automation`.
2. **Proveedor** con NIT (`vat`) igual al emisor del XML/PDF.
3. **Usuario Portal** del proveedor (contacto comercial = partner de las OC).
4. Al menos una **orden de compra confirmada** (`Purchase Order` / `Locked`) a nombre de ese proveedor.
5. El partner del portal debe ser **seguidor / message partner** de la OC (el mismo criterio que `/my/purchase`).

No hace falta asignar el grupo **Supplier Automation** al usuario portal. La carga usa `sudo` en el controlador.

---

## 3. Acceso y permisos

| Quién | Qué ve |
|-------|--------|
| Usuario Portal del proveedor | Las mismas OC que en `/my/purchase`, más **Tus facturas** |
| Usuario interno **Purchase** | En la OC: estado del documento del portal |
| **Supplier Automation / User o Manager** | Lo anterior + el log (origen Portal, orden de compra) |

Si el proveedor **no** ve `/my/purchase`, **tampoco** verá `/my/tus_facturas`.

---

## 4. Flujo operativo (portal)

```mermaid
flowchart TD
    A[Proveedor abre /my/tus_facturas] --> B{OC confirmada?}
    B -->|No aparece| Z[Sin documento]
    B -->|Sí| C[Abre la orden]
    C --> D{¿Ya hay factura procesada?}
    D -->|Sí| E[Estado: Procesado — no admite otro archivo]
    D -->|En cola / procesando| F[Estado: Recibido]
    D -->|Error previo| G[Puede volver a cargar]
    D -->|Sin documento| G
    G --> H[Adjunta XML / PDF / ZIP]
    H --> I[Log origen Portal + OC]
    I --> J[Mismo processor que el correo]
    J -->|OK| K[Factura o DS creada — Procesado]
    J -->|Fallo| L[Error + motivo — puede reintentar]
```

### 4.1 Rutas

| Ruta | Uso |
|------|-----|
| `/my/tus_facturas` | Listado de OC confirmadas y estado |
| `/my/tus_facturas/<id>` | Detalle, líneas y carga |
| `/my/tus_facturas/<id>/upload` | POST del archivo (máx. 20 MB) |

Archivos aceptados: `.xml`, `.pdf`, `.zip`.

### 4.2 Estados que ve el proveedor

| Estado en portal | Cuándo |
|------------------|--------|
| **Sin documento** | OC confirmada, todavía no hay carga |
| **Recibido** | Log en `queued`, `processing` o `draft` (cola async) |
| **Procesado** | Hay un log `processed` (ya existe factura o documento soporte) |
| **Error** | El último envío falló; puede corregir el archivo y reenviar |

### 4.3 Reglas de negocio

1. Solo OC en estado `purchase` o `done`.
2. **Un** documento procesado por OC. Un segundo envío se rechaza.
3. Si el último log está en **Error**, se permite un nuevo archivo.
4. El NIT del emisor del XML/PDF debe coincidir con el VAT del proveedor de la OC.
5. La compañía receptora del documento debe ser la compañía de la OC.
6. La factura se crea con el **partner de la OC**, origen = nombre de la OC, y las líneas se intentan ligar a `purchase.order.line`.

---

## 5. Qué revisar en backoffice

### 5.1 Log de correo

**Supplier Automation → Mail Logs** (filtro **Portal**)

| Campo | Valor esperado |
|-------|----------------|
| **Source** | Supplier Portal |
| **Purchase Order** | La OC desde la que se cargó |
| **Portal Supplier** | Contacto comercial del usuario portal |
| **Status** | Processed / Not Processed / Queued… |
| **Vendor Bill** | Factura o documento soporte creado |

### 5.2 Orden de compra

En el formulario de la OC:

- **Portal Bill Status**: Received / Processed / Error
- **Portal Bill Log**: enlace al log (visible si el usuario tiene grupo Supplier Automation)

### 5.3 Factura

- `invoice_origin` = nombre de la OC
- Líneas con `purchase_line_id` cuando hay match de producto
- Chatter de la OC indica que se creó el documento desde el portal

---

## 6. Guía de pruebas (resumen)

El plan detallado está en `Manual/Control_de_calidad.md`. Casos mínimos de operación:

1. Usuario portal ve las mismas OC que en `/my/purchase`.
2. Carga XML válido → Procesado + factura ligada a la OC.
3. Segunda carga en la misma OC → rechazada.
4. NIT emisor distinto al proveedor de la OC → Error; puede reintentar.
5. RFQ (no confirmada) no aparece o no admite carga.
6. Con cola async: estado Recibido hasta que corre el cron.

**Tests automatizados:**

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags bo_supplier_automation_extended \
  --stop-after-init \
  -u bo_supplier_automation_extended
```

---

## 7. Solución de problemas frecuentes

| Síntoma | Causa probable | Acción |
|---------|----------------|--------|
| No aparece **Tus facturas** | Módulo no instalado o caché de assets | Actualizar módulo; recargar portal |
| Lista vacía | No hay OC confirmadas o el partner no es seguidor | Confirmar OC; mismo criterio que `/my/purchase` |
| No puede cargar | Ya hay un log procesado o en cola | Revisar estado; si es Error, reintentar |
| Error de NIT | VAT del proveedor ≠ emisor del XML | Corregir VAT o el archivo |
| PDF falla | Sin API Key / prompts viejos | Misma config que el módulo base |
| Usuario portal no ve el log | Normal | El log es interno; el portal solo muestra el estado |

---

## 8. Referencia rápida

| Elemento | Valor |
|----------|--------|
| URL | `/my/tus_facturas` |
| Modelo de log | `bo.supplier.automation.mail.log` |
| Origen | `source = portal` |
| Tamaño máximo | 20 MB |
| Extensiones | `.xml` `.pdf` `.zip` |
| Config Gemini / diarios / DIAN | Parámetros de `bo_supplier_automation` (no se duplican) |

---

## 9. Soporte

**BackOffice SAS** — [https://boffice.cloud](https://boffice.cloud)

# Control de calidad — BackOffice Supplier Automation Portal

**Módulo:** `bo_supplier_automation_extended`  
**Versión a validar:** `17.0.1.2.0`  
**Odoo:** 17.0  
**Depende de:** `bo_supplier_automation` `17.0.1.7.0+`  
**Alcance:** acceso portal `/my/tus_facturas`, una factura o documento soporte por OC, estados Recibido / Procesado / Error, vínculo al processor existente, **validaciones de documento contra la OC** (proveedor, monto, fecha, concepto, empresa). El check **Require Purchase Order for Email** del módulo base **no** aplica aquí: el portal siempre exige OC confirmada.

Este documento es el instructivo para **Control de calidad**. No reemplaza el manual de operación (`README.md`); se centra en **cómo dejar el ambiente**, **qué probar** y **dónde revisar** cada resultado.

Tampoco reemplaza el QA de `bo_supplier_automation` (impuestos, auditor, DIAN). Aquí se valida **solo la puerta del portal**. Un XML/PDF cargado desde `/my/tus_facturas` debe seguir las mismas reglas fiscales que un correo.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u bo_supplier_automation,bo_supplier_automation_extended --stop-after-init
```

Tras actualizar:

1. Confirmar que `bo_supplier_automation` está en `17.0.1.7.0` o superior (campos Source / Purchase Order y check Require Purchase Order for Email).
2. Iniciar sesión con un usuario **Manager** de Supplier Automation.
3. Ir a **Ajustes → Contabilidad → bloque Supplier Automation**.
4. Pulsar **Restore Default Prompts** y **Restore Auditor Prompts** (si se van a probar PDF/auditor).
5. Guardar.
6. Recargar el portal (Ctrl+F5) para ver la tarjeta **Tus facturas**.

---

## 2. Configuración inicial

### 2.1 Permisos (no mezclar)

| Actor | Grupo / tipo | Qué debe ver |
|-------|--------------|--------------|
| Proveedor | Usuario **Portal** del contacto comercial | `/my/purchase` y `/my/tus_facturas` |
| Comprador / QA interno | Purchase User | OC + **Portal Bill Status** |
| Contable QA | Supplier Automation / User | Logs filtro Portal + factura |
| Admin QA | Supplier Automation / Manager | Lo anterior + Configuración |

El usuario portal **no** debe tener grupo Supplier Automation. Si no ve `/my/purchase`, no es un caso de este módulo.

### 2.2 Ajustes de Supplier Automation

Misma tabla que el QA del módulo base. Para el primer ciclo de portal:

| Campo | Valor QA portal | Notas |
|-------|-----------------|--------|
| Async Mail Processing | `False` en pruebas puntuales | Con `True` el portal muestra **Recibido** hasta el cron |
| Automatic DIAN Acknowledgment | `False` al inicio | Igual que el QA de correo |
| Auditor AI Review | `False` primer ciclo | El portal usa el mismo check |
| **Require Purchase Order for Email** | Indiferente para este QA | **Solo correo.** El portal exige OC confirmada con el check en on o off. No desactivar pensando que el portal dejará de pedir OC. |
| Gemini API Key | Solo si se prueba PDF | XML UBL no la necesita para parseo |
| Invoice / Support Document Journal | Dos diarios distintos | El processor clasifica igual que por mail |
| Default Expense Product | Producto `purchase_ok` | Fallback de líneas |

### 2.3 Datos maestros del caso portal

1. Compañía con NIT `vat` (el mismo del XML receptor).
2. Proveedor con VAT = NIT emisor del XML/PDF.
3. Usuario portal: **Ajustes → Usuarios → Nuevo → Portal**, ligado a ese partner (o a un contacto hijo del comercial).
4. Producto en la OC (servicio o almacenable).
5. **Orden de compra confirmada** a ese proveedor, en la misma compañía.
6. El usuario portal debe ser el **proveedor de la OC** (o un contacto hijo del comercial). La regla de portal de `purchase` filtra por `partner_id` o `message_partner_ids`.

### 2.4 Qué no configurar

- No hay alias de correo para este flujo.
- El parámetro `bo_supplier_automation.require_purchase_order` existe en el módulo base y **no cambia** el portal.
- No mezclar con `/my/supplier/documents` (eso es KYC: RUT, certificación bancaria).

---

## 3. Indicaciones especiales para QA

1. **Actualizar ambos módulos.** Sin `17.0.1.7.0` del base no hay `source`, `purchase_order_id` ni el check de OC en correo.
2. **Mismo acceso que `/my/purchase`.** Si la OC no sale ahí, no debe salir en Tus facturas.
3. **Una factura o DS por OC.** Procesado bloquea un segundo archivo. Error **sí** permite reintento.
4. **NIT emisor = proveedor de la OC.** Si no coincide → Not Processed / *Document supplier NIT does not match…*.
5. **Compañía del XML = compañía de la OC.**
6. **RFQ no admite carga.** Estado `draft`/`sent`/`to approve` → Sin documento y sin formulario.
7. **Recibido ≠ Procesado.** Con async on, no exigir factura al segundo. Recargar tras el cron.
8. **El processor es el mismo.** Impuestos inventados, PDF que copia NIT receptor, auditor off, etc. siguen siendo fallos bloqueantes del módulo base.
9. **Origen Portal en el log.** Un correo no debe marcar `source = portal`.
10. **La factura usa el partner de la OC**, no un partner inventado por el NIT si ya hay OC.
11. **Límite 20 MB** y solo `.xml` / `.pdf` / `.zip`.
12. **Idioma.** El origen de la UI es inglés; con idioma `es` / `es_419` debe verse **Tus facturas**, Recibido, Procesado, Error.
13. **El check de OC del correo no aplica.** Require Purchase Order for Email on/off no debe cambiar si el portal pide OC.

---

## 4. Dónde revisar cada cosa

Abrir siempre el **log** (filtro Portal) o la **OC**. El proveedor solo ve el portal.

### 4.1 Portal del proveedor

```
Inicio portal
└── Tus facturas                  → /my/tus_facturas
    └── Orden P000xx              → /my/tus_facturas/<id>
        ├── Líneas de la OC
        ├── Badge de estado
        └── Formulario de carga (si aplica)
```

| Qué validar | Dónde |
|-------------|--------|
| ¿Ve las OC correctas? | Listado vs `/my/purchase` |
| Estado | Badge: Sin documento / Recibido / Procesado / Error |
| Motivo de error | Alerta amarilla + texto del log |
| Formulario | Visible solo si puede cargar |
| Factura interna | El portal **no** muestra el formulario de `account.move`; solo el estado |

### 4.2 Log (pieza central backoffice)

**Supplier Automation → Mail Logs → filtro Portal**

| Qué validar | Campo |
|-------------|--------|
| Origen | `Source` = Supplier Portal |
| OC | `Purchase Order` |
| Quién cargó | `Portal Supplier` + `Sender` |
| Estado | Queued / Processing / Processed / Not Processed |
| Factura | smart button Vendor Bill |
| Motivo | Fail Reason + Fail Details |
| Adjunto | pestaña Attachments |

### 4.3 Orden de compra

Formulario de compras: **Portal Bill Status** y **Portal Bill Log**. Chatter: mensaje de factura creada desde el portal.

### 4.4 Factura

`invoice_origin` = nombre OC. Líneas con `purchase_line_id` si hubo match. Impuestos / auditor / DIAN: igual que QA del módulo base.

---

## 5. Plan de pruebas

Orden sugerido. Completar A (portal) antes de reusar B–F del módulo base con un archivo subido por portal.

### Bloque A — Acceso y arranque

**Precondición:** módulos actualizados, usuario portal = proveedor de una OC confirmada, async **off**.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| A1 | Instalación | `-u bo_supplier_automation,bo_supplier_automation_extended` | Carga sin error; tarjeta en home portal | Apps + `/my` |
| A2 | Paridad con purchase | Comparar `/my/purchase` y `/my/tus_facturas` | Mismas OC confirmadas | Portal |
| A3 | RFQ | OC en borrador / RFQ | No aparece **o** no hay botón de carga | Portal + OC |
| A4 | Otro proveedor | Usuario portal de partner B abre URL de OC de A | Redirección / sin acceso | `/my/tus_facturas/<id>` |
| A5 | Extensión inválida | Subir `.png` | Mensaje de solo xml/pdf/zip | Detalle OC |
| A6 | Sin archivo | Enviar formulario vacío | Pide adjunto | Detalle OC |
| A7 | Check OC correo | Encender y apagar **Require Purchase Order for Email** | El formulario de carga **sigue** visible en OC confirmada | Detalle OC + Ajustes Contabilidad |

### Bloque B — Carga feliz y vínculo a la OC

**Precondición:** XML UBL con NIT receptor = compañía, NIT emisor = VAT del proveedor de la OC. Async off. Auditor off. DIAN ack off.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| B1 | XML doméstico | Cargar XML válido | Portal **Procesado**; log Processed; factura draft | Portal + log + Vendor Bill |
| B2 | Origen | Abrir el log | `Source` = Portal, OC informada | Mail Logs |
| B3 | Partner de la factura | Ver `partner_id` | Es el proveedor de la OC | Factura |
| B4 | Origen de factura | Ver `invoice_origin` | Nombre de la OC (`P000xx`) | Factura |
| B5 | Líneas vs OC | Mismo producto si hay match | `purchase_line_id` informado | Líneas factura |
| B6 | Chatter OC | Abrir OC | Nota de factura creada desde portal | Chatter OC |
| B7 | Diario factura | XML electrónico | Document Kind = Invoice, diario factura | Log + move |

### Bloque C — Una por OC y reintento

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C1 | Segundo archivo | Tras B1, cargar otro XML (otro número/CUFE) | No admite carga; sin segundo processed | Portal + logs |
| C2 | NIT emisor distinto | OC de proveedor A, XML de emisor B | Error / Not Processed, motivo VAT mismatch | Portal + Fail Reason |
| C3 | Reintento | Corregir (XML del proveedor A) en la misma OC de C2 | Processed; un solo log ok | Portal pasa a Procesado |
| C4 | Compañía distinta | XML receptor de otra compañía | Error company mismatch | Log |
| C5 | OC no confirmada (API) | Llamar create_from_portal_purchase en RFQ | UserError; no log processed | Tests / shell |

### Bloque C2 — Validaciones de documento contra la OC (v17.0.1.2.0)

**Precondición:** OC confirmada, async **off**, auditor **off**. Para cada caso crear un XML o PDF que manipule el dato correspondiente.

#### C2-1 Validación de Proveedor (supplier mismatch)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-1a | NIT emisor ≠ proveedor OC | OC a proveedor A (VAT 900123456). Cargar XML con `<CompanyID>800999888</CompanyID>` en el emisor | Estado **Error**. Fail Reason = `fail_reason_po_vat_mismatch`. Mensaje indica NIT del documento vs proveedor de la OC | Portal badge + Log Fail Reason |
| C2-1b | Usuario portal ≠ proveedor OC | Iniciar sesión con usuario portal de proveedor B. Subir documento en OC de proveedor A | Estado **Error**. Fail Reason = `fail_reason_po_supplier_mismatch`. Mensaje indica usuario portal vs vendor de la OC | Portal badge + Log Fail Reason |
| C2-1c | Nombre emisor similar | XML con NIT vacío pero nombre del emisor coincidente con el proveedor de la OC (fuzzy match ≥ 45%) | Estado **Procesado**. El name match flexible lo acepta | Portal + Log |
| C2-1d | Proveedor correcto | XML con NIT emisor = VAT del proveedor de la OC | Estado **Procesado**. Sin error de proveedor | Portal + Log + Factura |

#### C2-2 Validación de Monto (amount mismatch)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-2a | Subtotal ≠ monto OC | OC con 2 uds × $75,000 (subtotal $150,000). Cargar XML con `<LineExtensionAmount>50000.00</LineExtensionAmount>` y `<PayableAmount>50000.00</PayableAmount>` | Estado **Error**. Fail Reason = `fail_reason_po_amount_mismatch`. Mensaje muestra monto documento vs subtotal/total OC | Portal badge + Log Fail Details |
| C2-2b | Subtotal = untaxed OC | OC $150,000 subtotal. XML con subtotal $150,000 | Estado **Procesado** | Portal + Factura |
| C2-2c | Total documento = total OC | OC con impuestos, total $178,500. XML con total $178,500 | Estado **Procesado**. Acepta match contra `amount_total` | Portal + Factura |
| C2-2d | Sin monto en documento | XML sin `<LineExtensionAmount>` ni `<PayableAmount>` | Estado **Error**. Fail Reason = `fail_reason_po_amount_mismatch`. Mensaje "no amount to compare" | Log Fail Details |

#### C2-3 Validación de Fecha del Mes en Curso (date not current month)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-3a | Fecha documento mes anterior | Cargar XML con `<IssueDate>2026-08-15</IssueDate>` (mes anterior al actual sept 2026) | Estado **Error**. Fail Reason = `fail_reason_po_date_not_current_month`. Mensaje indica fecha doc vs mes actual | Portal badge + Log Fail Details |
| C2-3b | Fecha documento mes futuro | XML con `<IssueDate>2026-10-01</IssueDate>` | Estado **Error**. Misma razón | Log |
| C2-3c | Fecha documento mes actual | XML con `<IssueDate>2026-09-03</IssueDate>` (hoy o cualquier día de sept 2026) | Pasa esta validación (puede fallar otra) | Log |
| C2-3d | Fecha de carga automática | La fecha de carga (`date_received`) se toma del sistema. Si se fuerza un `date_received` de otro mes → Error | Log (solo reproducible por test/shell) |

#### C2-4 Validación de Concepto/Producto (product mismatch)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-4a | Concepto ≠ producto OC | OC con producto "Hosting Odoo". Cargar XML con `<Description>Licencias Adobe Creative</Description>` | Estado **Error**. Fail Reason = `fail_reason_po_product_mismatch`. Mensaje muestra concepto doc vs productos OC | Portal badge + Log Fail Details |
| C2-4b | Concepto similar al producto | OC con "Hosting Odoo". XML con `<Description>Servicio de hosting cloud</Description>` | Estado **Procesado**. Token overlap ≥ 30% (keyword "hosting" compartido ≥ 5 chars) | Portal + Factura |
| C2-4c | Código de producto coincide | OC con producto `default_code = HOST-01`. XML con `<SellersItemIdentification><ID>HOST-01</ID></SellersItemIdentification>` | Estado **Procesado**. Match por código exacto | Portal + Factura |
| C2-4d | Sin concepto en documento | XML sin `<Description>` ni `<SellersItemIdentification>` en las líneas | Estado **Error**. Fail Reason = `fail_reason_po_product_mismatch`. "no concept/product to compare" | Log Fail Details |
| C2-4e | OC sin producto (solo descripción) | OC con línea sin `product_id` (sección o nota) | Pasa validación (se ignoran líneas sin producto) | Log |

#### C2-5 Validación de Empresa (company mismatch)

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-5a | NIT receptor ≠ compañía OC | OC en compañía con VAT 901000111. XML con `<CompanyID>888777666</CompanyID>` en receptor | Estado **Error**. El processor base rechaza por company mismatch antes de las validaciones portal | Portal badge + Log Fail Reason |
| C2-5b | Nombre empresa ≠ compañía OC | XML con nombre de receptor "Otra Empresa SAS" que no coincide con la compañía de la OC ni sus sinónimos | Estado **Error**. Fail Reason = `fail_reason_po_company_mismatch`. Muestra nombre doc vs compañía OC | Log Fail Details |
| C2-5c | Nombre empresa con sinónimo | Crear sinónimo en `bo.supplier.automation.company.synonym` para la compañía. XML con ese sinónimo como nombre de receptor | Estado **Procesado**. Match por sinónimo | Portal + Log |
| C2-5d | Empresa correcta | XML con NIT receptor = VAT compañía de la OC | Pasa validación | Portal + Factura |

#### C2-6 Combinación de validaciones

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C2-6a | Proveedor y monto incorrectos | XML con NIT emisor incorrecto + monto distinto | Estado **Error**. Falla en la **primera** validación (proveedor). El monto no se evalúa | Log — solo un fail reason |
| C2-6b | Todo correcto | XML con NIT emisor correcto, monto correcto, fecha del mes, concepto relacionado, empresa correcta | Estado **Procesado**. Factura creada con origen = OC | Portal + Log + Factura |
| C2-6c | Reintento tras corregir | Tras C2-6a, cargar XML corregido con todos los datos válidos | Estado **Procesado**. El error anterior permite reintento | Portal pasa de Error a Procesado |

#### Orden de ejecución de las validaciones

Las validaciones se ejecutan en este orden secuencial (falla en la primera que no pase):

1. **Proveedor** — `_portal_supplier_matches_po` (usuario portal + NIT/nombre)
2. **Empresa (company_id)** — `company_id` de OC vs `target_company`
3. **Empresa (nombre)** — `_portal_company_name_matches` (nombre receptor vs compañía)
4. **Fecha mes actual** — `_portal_dates_are_current_month`
5. **Monto** — `_portal_amount_matches_po`
6. **Concepto/Producto** — `_portal_concept_matches_po`

### Bloque D — Cola, PDF y pipeline existente

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| D1 | Recibido (async) | Async **on**, cargar XML | Badge **Recibido**; log Queued; sin segundo upload | Portal + cron |
| D2 | Tras cron | Esperar 1–2 min | Pasa a Procesado | Portal + log |
| D3 | PDF factura | API key + prompts; PDF CO | Extraction 200; misma validación de emisor | Gemini + factura |
| D4 | Cuenta de cobro PDF | PDF “cuenta de cobro” | Support Document + diario DS | Log Document Kind |
| D5 | Impuesto faltante | Caso del QA base C2, subido por portal | No hay factura; Error; Reprocess interno o nuevo archivo tras crear impuesto | Fail Details |
| D6 | ZIP xml+pdf | Un ZIP | Datos del XML | Chatter log |

### Bloque E — Tests automatizados

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags bo_supplier_automation_extended \
  --stop-after-init \
  -u bo_supplier_automation_extended
```

| Archivo | Qué cubre |
|---------|-----------|
| `tests/test_portal_purchase.py` | RFQ no carga; XML crea factura ligada a OC; un processed bloquea el segundo; VAT mismatch; reintento tras error; queued bloquea otra carga; **amount mismatch; date not current month; product mismatch; company mismatch** |

Los tests **no** llaman a Gemini ni abren el navegador. No sustituyen A2, B7, D3 ni D4.

También conviene dejar verdes los tests del módulo base:

```bash
odoo-bin -d NOMBRE_BD --test-enable --test-tags bo_supplier_automation --stop-after-init -u bo_supplier_automation
```

---

## 6. Checklist de salida de QA

Marcar antes de dar visto bueno a `17.0.1.2.0`:

- [ ] Ambos módulos actualizan sin error de carga
- [ ] Home portal muestra **Tus facturas** (idioma es) o **Your Invoices** (en)
- [ ] El listado coincide con `/my/purchase`
- [ ] XML feliz: Procesado + factura con origen = OC + partner de la OC
- [ ] Log `Source` = Portal y Purchase Order informado
- [ ] Segunda carga bloqueada si ya está Procesado
- [ ] Error de NIT permite reintento
- [ ] RFQ no admite documento
- [ ] Async: Recibido hasta el cron
- [ ] **NIT emisor ≠ proveedor OC → Error con `fail_reason_po_supplier_mismatch` o `fail_reason_po_vat_mismatch`**
- [ ] **Subtotal documento ≠ monto OC → Error con `fail_reason_po_amount_mismatch`**
- [ ] **Fecha documento fuera del mes actual → Error con `fail_reason_po_date_not_current_month`**
- [ ] **Concepto documento ≠ producto OC → Error con `fail_reason_po_product_mismatch`**
- [ ] **Empresa documento ≠ compañía OC → Error con `fail_reason_po_company_mismatch`**
- [ ] **Reintento con datos corregidos → Procesado**
- [ ] (Opcional) PDF / documento soporte / impuestos: mismos criterios que el QA del módulo base
- [ ] Tests `bo_supplier_automation_extended` en verde
- [ ] Require Purchase Order for Email on/off no quita la OC del portal

**Fallo bloqueante:** un proveedor carga factura sobre la OC de otro; se aceptan dos documentos processed en la misma OC; el portal muestra Procesado sin factura; se crea factura con NIT de emisor distinto al proveedor de la OC; **se acepta un documento con monto, fecha, concepto o empresa que no coincide con la OC**.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| No sale la tarjeta | Módulo extended, assets frontend, usuario portal |
| Lista vacía | Usuario portal = proveedor de la OC; estado `purchase`/`done`; actualizar el módulo (el dominio ya no usa `state=sale` de Ventas) |
| 403 / sin acceso al detalle | `_document_check_access`; no usar usuario interno en esa URL |
| Recibido eterno | Async + cron `Process Mail Queue` |
| Error de NIT | `partner.vat` vs CompanyID emisor del XML |
| Procesado pero sin factura | No debería ocurrir; ver log Fail vs state |
| No ve el log desde portal | Esperado; es interno |
| Confunde KYC | `/my/supplier/documents` es otro módulo |
| Cree que el check de OC apaga el portal | Require Purchase Order for Email es **solo correo**; el portal siempre pide OC |

---

## 8. Parámetros técnicos (referencia)

Este módulo **no** agrega claves nuevas. Se usan las de `bo_supplier_automation` (Gemini, diarios, async, auditor, DIAN).

`bo_supplier_automation.require_purchase_order` **no** gobierna el portal: `create_from_portal_purchase` siempre exige una OC confirmada.

Campos nuevos en el log (módulo base 17.0.1.7.0):

| Campo | Uso |
|-------|-----|
| `source` | `email` / `portal` |
| `purchase_order_id` | OC de la carga |
| `portal_partner_id` | Proveedor portal |

Campos computados en `purchase.order`:

| Campo | Uso |
|-------|-----|
| `portal_bill_status` | none / received / processed / error |
| `portal_bill_log_id` | Último log relevante |
| `portal_bill_can_upload` | Si el portal muestra el formulario |
| `portal_bill_fail_description` | Texto de error para el proveedor |

### Fail Reasons de portal (v17.0.1.2.0)

Definidos en `data/fail_reason_data.xml`:

| XML ID | Motivo | Cuándo aplica |
|--------|--------|---------------|
| `fail_reason_po_supplier_mismatch` | Document supplier does not match the purchase order vendor | NIT o nombre del emisor no coincide con el proveedor de la OC, o el usuario portal no es el vendor |
| `fail_reason_po_amount_mismatch` | Document subtotal does not match the purchase order amount | El subtotal o total del documento no coincide con `amount_untaxed` ni `amount_total` de la OC |
| `fail_reason_po_date_not_current_month` | Document or upload date is not in the current month | La fecha del documento o la fecha de carga no están en el mes/año actual |
| `fail_reason_po_product_mismatch` | Document concept does not match the purchase order product | Los conceptos/descripciones de las líneas del documento no se relacionan con los productos de la OC |
| `fail_reason_po_company_mismatch` | *(del módulo base)* | La empresa del documento no coincide con la compañía de la OC (validación por `company_id` y por nombre/sinónimos) |

### Processor portal

Clase: `BoSupplierAutomationPortalProcessor` (hereda de `BoSupplierAutomationProcessor`).  
Solo aplica cuando `source == 'portal'`. El flujo por correo sigue usando el processor base sin estas validaciones.

# Control de calidad — BackOffice Supplier Automation

**Módulo:** `bo_supplier_automation`  
**Versión a validar:** `17.0.1.22.0`  
**Odoo:** 17.0  
**Alcance:** configuración inicial, fase 1 (ingreso por correo), fase 2 (impuestos expertos, bitácora del contable, auditor IA), check **Require Purchase Order for Email**, y fase **cuentas PUC + centros de costo** (PR PIOD-350 / #918). El portal `/my/tus_facturas` se valida en `bo_supplier_automation_extended`.

Este documento es el instructivo para **Control de calidad**. No reemplaza el manual de operación (`README.md`); se centra en **cómo dejar el ambiente**, **qué probar** y **dónde revisar** cada resultado.

---

## 1. Cómo actualizar el módulo en el ambiente de QA

```bash
odoo-bin -d NOMBRE_BD -u bo_supplier_automation --stop-after-init
```

Tras actualizar:

1. Iniciar sesión con un usuario **Manager** del módulo.
2. Ir a **Ajustes → Contabilidad → bloque Supplier Automation**.
3. Pulsar **Restore Default Prompts**.
4. Pulsar **Restore Auditor Prompts**.
5. Guardar.

> Los prompts de extracción y de auditor se guardan en parámetros del sistema. Si no se restauran, QA puede estar validando un texto viejo (sin perfil contable ni impuestos).

---

## 2. Configuración inicial del módulo

### 2.1 Permisos

**Ajustes → Usuarios → [usuario] → pestaña / grupo Supplier Automation**

| Grupo | Para quién | Qué debe ver |
|-------|------------|--------------|
| **Supplier Automation / User** | Contable / QA operativo | Dashboard, Analytics, Mail Logs, Pending Review, Accountant Changes |
| **Supplier Automation / Manager** | Líder QA / Admin | Lo anterior + menú **Configuration** |

Sin estos grupos **no aparece** el menú **Supplier Automation**. Con idioma `es` / `es_419` los menús se ven en español (Tablero, Logs de Correos, Configuración, etc.). El origen de la UI es inglés.

El menú **Configuration** no son los ajustes del módulo: ahí van Fail Reasons, Company NIT Synonyms y Gemini API Logs. Los checks viven en **Ajustes → Contabilidad → Supplier Automation**.

### 2.2 Ajustes (bloque Supplier Automation)

**Ruta:** Ajustes → Contabilidad → **Supplier Automation**

| Campo | Valor recomendado para QA | Notas |
|-------|---------------------------|--------|
| **Gemini API Key** | Clave de pruebas con cuota | Obligatoria para PDF y para el auditor. XML UBL se parsea sin IA, pero la revisión fiscal XML sí llama a Gemini si hay key. |
| **Gemini Model** | `Google Gemini 2.5 Flash` | Modelos 1.5 se migran solos al 2.5. |
| **Gemini System Instruction / Extraction Prompt** | Restaurar default | Primer llamado: contador experto + catálogo de impuestos. |
| **Invoice Journal** | Diario de compras “Facturas proveedor” | Se usa cuando el documento es **factura**. |
| **Support Document Journal** | Diario de compras “Documento soporte / cuentas de cobro” | Distinto al de factura. Si es el mismo, no se podrá validar el enrutamiento. |
| **Default Expense Product** | Producto de gasto/servicio genérico, `purchase_ok` | Fallback si no hay match en tarifa de proveedor. Debe tener **impuestos de compra** si se quiere probar el fallback. |
| **Async Mail Processing** | `False` en pruebas puntuales / `True` en prueba de cola | Con `False` el correo se procesa al llegar. Con `True` espera el cron (1 min). |
| **Require Purchase Order for Email** | `False` en el primer ciclo de correo; `True` en el bloque H | **Solo correo.** Off = se procesa sin OC. On = hace falta una OC confirmada identificable (`cac:OrderReference/cbc:ID` del XML o número en el asunto). El portal **siempre** exige OC, con el check en on o off. |
| **Queue Batch Size** | `5` | Solo aplica con async activo. |
| **Automatic DIAN Acknowledgment** | `False` al inicio de QA funcional; `True` en ciclo Jorels | Evita ruido de RADIAN mientras se valida extracción e impuestos. |
| **Auditor AI Review** | `False` en el primer ciclo; `True` en el ciclo de fase 2.3 | Segundo llamado, prompt independiente. |
| **Auditor System Instruction / Prompt** | Restaurar default | No mezclar con el prompt de extracción. |

Guardar siempre después de cambiar estos valores.

### 2.3 Compañías, impuestos y productos (datos maestros)

Antes de enviar correos de prueba debe existir:

1. **Compañía receptora** con NIT en `res.company` (mismo NIT que vendrá en el XML/PDF como receptor).
2. **Diario de compras** activo en esa compañía (los dos de la tabla anterior).
3. **Impuestos de compra** (`account.tax`, uso *purchase*) que se espera aplicar: IVA 19%, retenciones, ICA, etc. El agente **solo puede usar ids de este catálogo**.
4. Si se va a probar “impuesto faltante”: **no** crear todavía ese impuesto.
5. **Producto** con pestaña Compra → **Vendors**:
   - Proveedor = partner del XML/PDF
   - Vendor Product Name / Code = texto o código que trae el documento
   - Cuenta de gasto del producto (o de la categoría) apuntando a una cuenta **5xxxxx / 6xxxxx** de la compañía
6. **Proveedor** con VAT (NIT o Tax ID) coincidente con el emisor del documento.
7. **Cuentas contables (PUC)** de gasto/costo activas en la compañía receptora (`account.account`, tipos expense / expense_direct_cost). Tener al menos 2–3 con códigos distintos (ej. publicidad `5105xx`, servicios `5110xx`) para validar el match.
8. **Centros de costo / cuentas analíticas** (`account.analytic.account`) de la compañía, con nombres parecidos a los que vendrán en el correo (ej. `Marketing Digital`, `Nómina Operaciones`) y opcionalmente código (`MKT-01`).
9. Contabilidad analítica habilitada (módulo `analytic` / grupo Analytic Accounting) para ver `analytic_distribution` en las líneas.

### 2.4 Alias de correo (el módulo no lo crea)

**Ajustes → Técnico → Correo electrónico → Alias**

| Campo | Valor |
|-------|--------|
| Nombre del alias | ej. `facturas-proveedores` |
| Modelo | `bo.supplier.automation.mail.log` |
| Dominio | el del servidor de QA |

El Fetchmail / buzón OAuth debe apuntar a ese alias. Si el modelo del alias es otro, **el correo no entra al módulo**.

### 2.5 Cron de cola

**Ajustes → Técnico → Automatización → Acciones planificadas**

- Nombre: `Supplier Automation: Process Mail Queue`
- Intervalo: 1 minuto
- Activo: sí
- Código: `model._cron_process_mail_queue()`

Para pruebas de un solo correo: desactivar **Async Mail Processing** y no depender del cron.

### 2.6 Jorels (solo ciclo DIAN)

Por compañía:

- EDI habilitado (`ei_enable`)
- API Key Jorels y token Nimbus
- Usuario técnico con datos DIAN (tipo doc, VAT, nombre, cargo)
- Secuencia RADIAN evento 030 proveedor

### 2.7 Sinónimos de NIT (opcional)

**Supplier Automation → Configuration → Company NIT Synonyms**  
(en `es`: Automatización de Proveedores → Configuración → Sinónimos de Compañía)

Usar cuando el XML trae un NIT receptor distinto al de Odoo (filial, DV, puntos).

### 2.8 Idioma y módulo portal

- Origen de etiquetas: inglés (`i18n/es.po` y `i18n/es_419.po`).
- La carga desde portal (`/my/tus_facturas`) es el módulo **`bo_supplier_automation_extended`**. Este QA cubre el correo; el log de una carga portal debe verse con `Source` = Supplier Portal.

---

## 3. Indicaciones especiales para QA

1. **Actualizar y restaurar prompts** en cada despliegue de `17.0.1.8.0` o superior. Sin eso, el primer llamado no es el perfil contable.
2. **Dos diarios de compra distintos.** Si ambos campos apuntan al mismo diario, la clasificación factura vs. documento soporte no se puede evidenciar.
3. **El catálogo de impuestos se inyecta en tiempo de ejecución.** No hace falta pegarlo en el prompt. QA debe revisar que existan impuestos de *compra* en la compañía receptora.
4. **Si faltan impuestos, no se crea factura.** El log queda `Not Processed` con motivo *Missing purchase taxes…*. Hay que crear el impuesto en Odoo y pulsar **Reprocess**.
5. **El auditor está apagado por defecto.** Encenderlo solo cuando se vaya a validar el segundo llamado. Consume otra llamada Gemini.
6. **La creación automática no llena la bitácora.** `Cambios del Contable` solo registra ediciones **posteriores** de un usuario sobre facturas que vienen de este módulo (`mail_log_id` informado).
7. **Mismo cambio no se duplica.** Misma factura + campo + valor anterior + valor nuevo = una sola fila. Volver atrás y repetir el mismo par de valores no crea otra fila.
8. **En un ZIP, el PDF tiene prioridad.** Si el ZIP trae PDF (aunque también tenga XML AttachedDocument DIAN), se extrae el PDF y se lee con Gemini. El XML del ZIP **solo** se usa si no hay PDF dentro. Un `.xml` suelto (sin ZIP) sigue parseándose nativo.
9. **Emisor ≠ receptor.** En PDF, el NIT del cliente/receptor no debe copiarse al proveedor.
10. **Producto.** El match es por tarifa de proveedor (`product.supplierinfo`: vendor name/code), no por el nombre interno del producto en Odoo.
11. **Pruebas PDF vs XML.** PDF suelto o extraído de ZIP siempre requiere Gemini. Un `.xml` suelto se parsea nativo (con API key hay `Tax Review`). El XML **dentro de un ZIP** solo se usa si ese ZIP no trae PDF.
12. **Ambiente de correo.** Enviar al alias, no a un usuario. Adjuntar `.xml`, `.zip` o `.pdf` (no imágenes sueltas).
13. **OC en correo es opcional por defecto.** Con **Require Purchase Order for Email** en `False`, un XML sin `OrderReference` debe procesarse. No exigir OC en el ciclo A–C.
14. **Con el check en `True`**, el correo falla (`Not Processed` / *A confirmed purchase order is required…*) si no hay OC confirmada en el XML o en el asunto. Si hay match, el log debe llenar `Purchase Order`.
15. **El check no aplica al portal.** `/my/tus_facturas` siempre exige OC confirmada (módulo extended).

---

## 4. Dónde revisar cada cosa

Mapa de pantallas. Abrir siempre el **log de correo** primero; de ahí se llega al resto.

### 4.1 Menú del módulo

Origen EN (entre paréntesis, etiqueta `es`):

```
Supplier Automation (Automatización de Proveedores)
├── Dashboard (Tablero)                 → KPIs
├── Analytics (Analítica)               → gráficos / pivot
├── Mail Logs (Logs de Correos)         → pieza central de QA
├── Pending Review (Pendientes)         → facturas manual_review
├── Accountant Changes (Cambios…)       → bitácora fase 2
└── Configuration (Configuración, Manager)
    ├── Fail Reasons
    ├── Company NIT Synonyms
    └── Gemini API Logs                 → extraction / tax_review / auditor
```

### 4.2 Log de correo (punto de entrada)

**Supplier Automation → Mail Logs**

Filtros útiles: **Email** / **Portal**. Un correo debe quedar `Source` = Email.

| Qué validar | Dónde en el formulario |
|-------------|------------------------|
| ¿Entró el mail? | Árbol: asunto, remitente, fecha |
| Origen | `Source` = Email (o Supplier Portal si vino del módulo extended) |
| Orden de compra | `Purchase Order` (vacío en correo si el check está off y no hay match) |
| Proveedor portal | `Portal Supplier` (solo cargas portal) |
| Estado del proceso | `Queued` / `Processing` / `Processed` / `Not Processed` |
| Compañía enrutada | `Company` |
| Tipo de documento | `Document Kind` = Invoice o Support Document |
| Factura creada | smart button **Vendor Bill** |
| Motivo de rechazo | `Fail Reason` + bloque **Fail Details** |
| Análisis fiscal del experto | bloque **Tax Expert Analysis** |
| Auditor | `Auditor Review` + bloque **Auditor Verification** |
| Adjuntos usados | pestaña **Attachments** |
| Llamadas IA | pestaña **Gemini API Logs** (`Call Type`) |
| Tiempos | `Processing Started` / `Finished` |
| Acuse DIAN | `DIAN Acknowledgment` |
| Reintento | botón **Reprocess** (no usar si está `Processing`) |

Estados esperados:

| Estado | Significado QA |
|--------|----------------|
| `Queued` | Esperando cron (async). Si dura > 5 min → cron/workers. |
| `Processing` | En curso. No reprocesar. |
| `Processed` | Se creó factura (puede haber acuse fallido o auditor con observaciones). |
| `Not Processed` | No se creó factura. Leer motivo. |

### 4.3 Factura de proveedor

Desde el log → **Vendor Bill**, o **Contabilidad → Facturas de proveedor**.

| Qué validar | Dónde |
|-------------|--------|
| Vínculo al mail | campo `Supplier Mail Log` |
| Diario | según factura vs. documento soporte |
| Proveedor, referencia, fecha, líneas | encabezado y detalle |
| Impuestos de línea | columna impuestos / pestaña impuestos de la línea |
| Producto matcheado | `product_id` de la línea |
| Adjunto origen | chatter + adjuntos del move |
| Revisión manual | estado `Pending Manual Review` (fecha vieja, DIAN o auditor) |
| Acuse DIAN | campo + pestaña **DIAN Acknowledgment** |
| Auditor | pestaña **Auditor Verification** (`auditor_notes`) |
| Bitácora de esa factura | smart button **Accountant Changes** |

### 4.4 Log de API Gemini

**Configuration → Gemini API Logs** (o pestaña del mail log)

| `Call Type` | Cuándo aparece |
|-------------|----------------|
| `Extraction` | PDF enviado a Gemini (primer llamado, perfil contable) |
| `Tax Review` | XML (o confirmación fiscal) con API key |
| `Auditor` | Factura ya creada y check de auditor activo |

Revisar HTTP `200`, tokens, costo y `Response Summary` (JSON). Si hay `402`/`429`, el mail debe fallar con el motivo Gemini correspondiente.

### 4.5 Cambios del contable

**Supplier Automation → Accountant Changes**

Filtros útiles: Header / Lines / **Flagged by auditor**.

Columnas: fecha, usuario, factura, sección, campo, valor anterior, valor nuevo, `Auditor Flag`.

También: smart button en la factura.

### 4.6 Pendientes de revisión

**Supplier Automation → Pending Review**

Facturas `manual_review` (fecha de mes anterior, fallo acuse DIAN, observaciones del auditor).

### 4.7 Tablero

**Supplier Automation → Dashboard**

Usar al final de un lote: queued vs processed vs failed, costo Gemini, fallos DIAN, motivo de falla más frecuente.

---

## 5. Plan de pruebas

Orden sugerido. No activar auditor ni acuse DIAN hasta completar el bloque A–C.

### Bloque A — Arranque (sin IA / sin DIAN)

**Precondición:** Async **off**, Auditor **off**, DIAN ack **off**, **Require Purchase Order for Email** **off**, diarios y producto configurados, NIT de compañía ok.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| A1 | Instalación / update | `-u bo_supplier_automation` | Módulo carga, menús visibles | Menú raíz + Ajustes Contabilidad |
| A2 | Grupos | Usuario sin grupo vs. User vs. Manager | Sin grupo no ve menú; Manager ve Configuración | Usuarios / menús |
| A3 | Alias | Enviar correo de prueba al alias | Aparece log (aunque falle después) | Mail Logs |
| A4 | Sin adjuntos válidos | Mail con imagen `.png` | `Not Processed` / *No valid attachments* | Log → Fail Reason |
| A5 | XML válido doméstico | XML UBL con NIT receptor = compañía | `Processed`, factura draft, diario de **factura** | Log + Vendor Bill |
| A6 | Producto por tarifa | Vendor name/code = línea XML | Línea con el producto Odoo | Factura → líneas |
| A7 | Producto fallback | Línea que no está en tarifa | Producto default de ajustes | Factura → líneas |
| A8 | NIT receptor desconocido | XML con NIT que no existe | `Not Processed` / NIT receptor | Log |
| A9 | Sinónimo NIT | Crear sinónimo y reenviar | Enruta a la compañía del sinónimo | Config → Sinónimos + log `Company` |
| A10 | Duplicado | Reenviar mismo XML | Segundo log `Not Processed` / Duplicate | Logs (el primero sigue Processed) |
| A11 | Fecha mes anterior | `IssueDate` de un mes viejo | Factura `Pending Manual Review` | Pendientes de Revisión + chatter |
| A12 | ZIP con XML+PDF | Un ZIP DIAN (`ad.pdf` + `ad.xml`) | Extrae el PDF y lo evalúa con Gemini (`Extraction`). El XML del ZIP no se parsea | Chatter + Gemini `Extraction` |
| A13 | Cuenta de cobro PDF | Ver bloque B; diario soporte | `Document Kind` = Support Document | Log + diario de la factura |
| A14 | Correo sin OC (check off) | XML sin `OrderReference` y asunto sin P0 | `Processed`; `Purchase Order` vacío; `Source` = Email | Mail Logs |

### Bloque B — Gemini extracción (PDF)

**Precondición:** API Key, prompts restaurados, Auditor off.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| B1 | PDF factura CO | PDF con IVA, NIT emisor y receptor | Extraction `200`, factura, impuestos del catálogo | Gemini log `Extraction` + líneas |
| B2 | PDF extranjero (USD) | Invoice USA/SaaS | No copiar NIT receptor al proveedor; moneda/total; IVA 19 no inventado si no aplica | Factura proveedor + Tax Expert Analysis |
| B3 | Distinguir emisor/receptor | PDF donde el NIT del cliente está grande | `partner_id.vat` = emisor | Factura |
| B4 | Clasificación DS / cuenta de cobro | PDF “Cuenta de cobro” | Diario de **Support Document** | Log `Document Kind` + `journal_id` |
| B5 | Gemini sin key | Quitar key y mandar solo PDF | `Not Processed` / error Gemini | Log |
| B6 | JSON / HTTP error | (si ocurre en ambiente) | Motivo 402, 429 o Gemini error | Gemini log `status_code` |

### Bloque C — Impuestos expertos (fase 2.1)

**Precondición:** impuestos de compra cargados en la compañía. Auditor off.

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| C1 | IVA catálogo CO | Factura CO gravada; existe IVA 19 compra | Líneas con ese impuesto (id del catálogo) | Factura líneas + Tax Expert Analysis |
| C2 | Impuesto faltante | Caso que exija un impuesto **no** creado (ej. retención no residentes) | **No hay factura**. Fail *Missing purchase taxes*. Texto lista el impuesto | Log Fail Details. **Vendor Bill vacío** |
| C3 | Reprocess tras crear impuesto | Crear el impuesto de C2 → **Reprocess** | Pasa a `Processed` y aplica el impuesto | Log + factura |
| C4 | XML + Tax Review | XML con API key | Gemini `Call Type` = `tax_review` además del parseo | Log Gemini |
| C5 | Impuestos del producto | XML sin tributos en líneas + producto con `supplier_taxes_id` | Se heredan impuestos de compra del producto | Líneas de factura |
| C6 | Compra al exterior | Proveedor extranjero + compañía CO | Análisis fiscal habla de no residente / no inventar IVA; si falta retención, C2 | Tax Expert Analysis |

### Bloque D — Bitácora del contable (fase 2.2)

**Precondición:** factura ya creada por el módulo (`mail_log_id` presente).

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| D1 | Alta automática | Tras A5/B1 | **0** filas nuevas de esa factura en bitácora | Cambios del Contable (filtrar factura) |
| D2 | Cambio encabezado | Editar referencia o fecha | 1 fila Header, usuario, old/new | Menú + smart button factura |
| D3 | Cambio línea | Cantidad, precio, impuesto o producto | 1 fila Line | Igual |
| D4 | No duplicar | Guardar el mismo cambio otra vez (mismo old→new) | Sigue 1 fila | Árbol; no crece el contador |
| D5 | Ida y vuelta | A→B, luego B→A | 2 filas distintas (pares diferentes) | Bitácora |
| D6 | Factura ajena al módulo | Editar una factura de proveedor **sin** mail log | No se registra | Cambios del Contable |

### Bloque E — Auditor IA (fase 2.3)

**Precondición:** Auditor **on**, prompts de auditor restaurados, hay bitácora (hacer D2 antes).

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| E1 | Auditor OK | Documento coherente, sin cambios raros | `Auditor Review` = OK, notas en factura y log, Gemini `auditor` | Factura pestaña Auditor + Gemini log |
| E2 | Observaciones | Forzar inconsistencia (ej. total o impuesto claramente mal) y reprocesar **o** validar en un PDF dudoso | Estado `observaciones` o `error`; factura puede ir a `manual_review` | Pendientes de Revisión + `auditor_notes` |
| E3 | Aprende bitácora | Contable corrige un campo con sentido (D2) y se lanza auditor en un documento nuevo del mismo proveedor | Notas mencionan casuística; **no** marca el cambio bueno como error | Auditor notes + bitácora `auditor_flag` = no |
| E4 | Cambio errado | Poner un cambio absurdo (precio 1 vs millón del PDF) y correr auditor | Fila con `Auditor Flag`, comentario, y mención en notas del auditor | Cambios del Contable filtro *Flagged by auditor* |
| E5 | Auditor off | Desactivar check, procesar PDF | `Auditor Review` = Not Run; no hay llamado `auditor` | Log + Gemini (solo Extraction) |

> El auditor corre **al crear** la factura. Un cambio posterior del contable se usa como aprendizaje en **el siguiente** documento de ese proveedor, no re-audita solo al guardar. Para E3/E4: dejar el cambio, enviar **otro** correo del mismo proveedor (o Reprocess de un log que aún no tenga factura, no de uno ya processed duplicado).

### Bloque F — Cola, DIAN y tablero

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| F1 | Cola async | Async on, 3–5 correos seguidos | Pasan por Queued → Processed en 2–3 min | Tablero + Logs |
| F2 | Cron detenido | Desactivar cron con async on | Se quedan en Queued | Acciones planificadas + Logs |
| F3 | Acuse DIAN OK | XML con CUFE, Jorels ok, ack on | `dian_ack_state` Success, chatter | Factura pestaña DIAN + Jorels RADIAN 030 |
| F4 | Acuse DIAN fallo | Jorels mal / sin CUFE | Factura `manual_review`, ack Failed, log Processed | Pendientes + `dian_ack_error` |
| F5 | Tablero | Tras un lote mixto | Conteos coherentes con los logs del período | Dashboard |

### Bloque H — Orden de compra en correo (17.0.1.7.0)

**Precondición:** hay al menos una OC **confirmada** del proveedor del XML, misma compañía. Completar A5 antes. El check **Require Purchase Order for Email** se cambia solo en este bloque.

Cómo identificar la OC en correo:

1. XML UBL: `cac:OrderReference` → `cbc:ID` = nombre de la OC (`P000xx`).
2. Asunto del correo con el número de la OC (si no viene en el XML).

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| H1 | Check off, XML con OC | Check **off**, XML con `OrderReference` = OC confirmada | Puede procesar; si hace match, `Purchase Order` informado | Mail Logs |
| H2 | Check on, sin OC | Check **on**, XML **sin** OrderReference y asunto sin P0 | `Not Processed` / *A confirmed purchase order is required for email intake* | Fail Reason `fail_reason_po_required` |
| H3 | Check on, match XML | Check **on**, `OrderReference` = OC confirmada, NIT emisor = vendor | `Processed`; log con `Purchase Order`; factura con `invoice_origin` | Log + Vendor Bill |
| H4 | Check on, NIT distinto | OC de proveedor A, XML de emisor B | `Not Processed` / NIT no coincide con el vendor de la OC | `fail_reason_po_vat_mismatch` |
| H5 | Check on, otra compañía | XML receptor de compañía distinta a la OC | `Not Processed` / company mismatch | `fail_reason_po_company_mismatch` |
| H6 | Portal vs correo | (si hay módulo extended) carga por `/my/tus_facturas` | El check on/off **no** cambia que el portal exija OC; `Source` = Portal | QA del módulo extended |

Volver a dejar el check en **False** al terminar H, salvo que el ambiente de QA deba exigir OC en correo.

### Bloque I — Cuentas PUC y centros de costo (17.0.1.22.0 / PR #918)

**Precondición:** prompts restaurados (Ajustes → Restore Default Prompts), Async **off**, Auditor **off** al inicio, diarios y producto con cuenta de gasto, **al menos 2 centros analíticos** y **cuentas de gasto** de la company.

**Qué cambió:** al crear la factura el módulo intenta (1) asignar cuenta contable de gasto/costo del PUC y (2) asignar centro de costo desde el correo/documento. Si hay OC, **prioriza el analítico de la línea de la OC**.

#### I.0 Datos maestros a preparar (checklist QA)

| Dato | Ejemplo | Para qué |
|------|---------|----------|
| Cuenta gasto A | `510506 Gastos de publicidad` | Match por código / nombre |
| Cuenta gasto B | `511095 Otros servicios` | Control negativo (no debe confundirse) |
| Producto default | Con `property_account_expense_id` = cuenta A o B | Fallback si Gemini no sugiere cuenta |
| Analítica 1 | `Marketing Digital` / `MKT-01` | Match fuzzy del correo |
| Analítica 2 | `Nómina Operaciones` / `NOM-01` | Control: no debe elegirse si el correo habla de marketing |
| OC confirmada | Líneas con `analytic_distribution` = Analítica 1 (100%) | Probar que se **conserva** |
| OC confirmada sin analítica | Líneas sin distribución | Probar fallback al correo |

#### I.1 Casos funcionales

| ID | Prueba | Cómo | Resultado esperado | Dónde revisar |
|----|--------|------|--------------------|---------------|
| I1 | Centro exacto en asunto | Correo asunto: `Factura FV-1 - Centro de costos: Marketing Digital` + XML/PDF válido, **sin OC** | Líneas con `analytic_distribution` = Marketing Digital | Factura → líneas → Analítica; chatter *Accounting mapping* / cost center |
| I2 | Centro fuzzy en cuerpo | Cuerpo: `CECO: Mark Dig` o `Centro de costos: Mark. Dig.` (texto imperfecto) | Match a `Marketing Digital` (≥ umbral ~35%); **no** a Nómina | Chatter con % similitud; distribución analítica |
| I3 | Sin mención de centro | Correo sin “centro/ceco/cost center” y Gemini sin `centro_costos` | Factura se crea; analítica vacía o solo la del producto/default si aplica | Líneas sin distribución forzada |
| I4 | Cuenta por código PUC | PDF/Gemini o datos con `cuenta_codigo` = `510506` (o línea con ese código) | `account_id` de la línea = cuenta 510506 de **esa** company | Línea factura + chatter mapping |
| I5 | Cuenta por nombre | Documento sugiere “Gastos de publicidad” sin código | Match por similitud a la cuenta A | Chatter |
| I6 | Fallback cuenta producto | Sin hint de cuenta en documento; producto con cuenta B | Usa cuenta del producto | Línea `account_id` |
| I7 | Cuenta de otra company | (si hay multi-company) forzar hint a código que solo existe en otra company | No debe asignar esa cuenta; warning en *Accounting review* y/o `manual_review` | Pendientes + chatter |
| I8 | OC con centro | Check PO on/off según ambiente; OC confirmada **con** analítica en líneas; asunto puede decir otro centro | Factura **mantiene** analítica de la OC (no la del correo) | OC líneas vs factura líneas |
| I9 | OC sin centro + correo con centro | OC sin analítica; asunto `Centro de costos: Marketing Digital` | Tras link a OC, aplica match del correo | Chatter *PO had no cost center; used email match* |
| I10 | Portal + OC | `/my/tus_facturas` sobre OC con analítica | Misma regla I8 (conserva OC) | Portal + Vendor Bill |
| I11 | Auditor ve cuentas | Auditor **on**; factura con cuenta y centro | Notas del auditor mencionan/validan cuenta y/o analítica; Gemini `auditor` | Pestaña Auditor + payload en Gemini log |

#### I.2 Textos de correo recomendados para QA

Usar en **asunto** o **cuerpo** (uno por caso):

```text
Centro de costos: Marketing Digital
CECO: Mark Dig
Cost center: MKT-01
C.C.: Nómina Operaciones
```

Patrones que el código reconoce: `centro de costo(s)`, `ceco`, `c.c.`, `cost center`, `analytic`.

#### I.3 Qué mirar en el chatter / logs

1. Mail Log → chatter / factura chatter: bloques **Accounting mapping** y **Accounting review**.
2. Gemini API Log `Extraction`: JSON con `centro_costos`, `cuenta_codigo`, `cuenta_nombre` y por línea `cuenta_codigo` / `cuenta_nombre`.
3. Si los prompts custom no se restauraron, Gemini puede no devolver esas claves; el match por **correo** (I1/I2) igual debe funcionar.

#### I.4 Criterios de falla (bugs a reportar)

- Elige centro de otra company o uno claramente no relacionado (ej. correo “Marketing” → “Nómina”).
- Con OC que sí tiene analítica, la pisa con el del correo.
- Asigna cuenta de ingreso (4xxxx) o de otra company en línea de gasto.
- No deja rastro en chatter cuando sí hizo match (dificulta auditoría).
- `manual_review` injustificado sin warning contable, o al revés: cuenta inválida y queda en draft normal.

### Bloque G — Tests automatizados (desarrollo / CI)

Ejecutar en BD de pruebas con módulos contables instalados:

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags bo_supplier_automation \
  --stop-after-init \
  -u bo_supplier_automation
```

| Archivo | Clase / foco | Qué cubre |
|---------|--------------|-----------|
| `tests/test_processor.py` | `TestBoSupplierAutomationProcessor` | Parseo XML, producto por supplierinfo, alta de factura, duplicado, fecha vieja, NIT inválido, ZIP/PDF, **ZIP con PDF+XML prefiere PDF**, **ZIP sin PDF usa XML**, **impuesto XML desconocido bloquea alta**, **correo sin OC falla si el check está on**, **match por OrderReference**, **match fuzzy centro de costo** (`test_match_analytic_account_fuzzy_from_email_hint`) |
| `tests/test_mail_queue.py` | cola | Async, cron por lote, reprocess, timestamps |
| `tests/test_jorels_integration.py` | Jorels mock | Acuse on/off |
| `tests/test_gemini_utils.py` | parser | NIT encabezado vs cédula, tipo documento, líneas, **impuestos faltantes en JSON**, **`centro_costos` / `cuenta_codigo` en parse**, prompt/appendix contable |
| `tests/test_move_change.py` | bitácora | Log de encabezado, no duplicar mismo par, ignorar facturas sin mail log |

Un archivo puntual:

```bash
odoo-bin -d NOMBRE_BD --test-enable \
  --test-tags /bo_supplier_automation:TestBoSupplierAutomationMoveChange \
  --stop-after-init
```

Los tests **no** llaman a Gemini real. No sustituyen los bloques B, C (PDF), E, F3, H ni **I** (correo real con OC / centros / PUC en UI). Cubren H2/H3 a nivel unitario y el fuzzy de centro (`test_match_analytic_account_fuzzy_from_email_hint`).

Para solo el PR #918:

```bash
odoo-bin -d NOMBRE_BD --test-enable \
  --test-tags /bo_supplier_automation:TestGeminiUtils,/bo_supplier_automation:TestBoSupplierAutomationProcessor \
  --stop-after-init \
  -u bo_supplier_automation
```

---

## 6. Checklist de salida de QA

Marcar antes de dar visto bueno a `17.0.1.22.0`:

- [ ] Módulo actualizado sin error de carga (`analytic` instalado)
- [ ] Prompts de extracción y auditor restaurados y guardados
- [ ] Alias apunta a `bo.supplier.automation.mail.log`
- [ ] Dos diarios de compra distintos + producto default **con cuenta de gasto**
- [ ] Cuentas PUC gasto/costo y ≥2 centros analíticos de la company
- [ ] XML feliz: factura + producto + impuestos de catálogo
- [ ] PDF CO y PDF extranjero: emisor correcto, análisis fiscal visible
- [ ] Impuesto faltante: no crea factura; Reprocess sí, después de crearlo
- [ ] Bitácora: no registra el alta automática; sí el cambio del contable; no duplica
- [ ] Bloque I: centro desde correo (exacto + fuzzy), cuenta PUC, OC conserva analítica, OC sin analítica usa correo
- [ ] Auditor off: no hay llamado `auditor`
- [ ] Auditor on: notas en factura; flag si el cambio es absurdo
- [ ] Duplicado, NIT inválido, fecha vieja, ZIP XML+PDF
- [ ] Correo sin OC con check **off**: Processed y `Purchase Order` vacío
- [ ] Correo sin OC con check **on**: Not Processed / PO required
- [ ] Correo con OrderReference y check **on**: Processed y OC en el log
- [ ] (Opcional release) Cola async y acuse DIAN

**Criterio de fallo bloqueante:** se crea factura con impuestos inventados (no están en Odoo), se duplican filas de bitácora, el PDF copia el NIT del receptor al proveedor, o el auditor corre con el check desactivado.

---

## 7. Incidencias frecuentes

| Síntoma | Revisar |
|---------|---------|
| No llega el correo | Alias / modelo / Fetchmail |
| Se queda en Queued | Async + cron + workers |
| PDF falla | API Key, Restore Default Prompts, log Gemini |
| Diario incorrecto | Invoice Journal vs Support Document Journal + `Document Kind` |
| Producto genérico siempre | Tarifa de proveedor (nombre/código vendor) |
| Impuestos vacíos o inventados | Catálogo purchase de la compañía; Fail Details si faltan |
| Bitácora vacía al editar | ¿La factura tiene `Supplier Mail Log`? |
| Auditor no corre | Check **Auditor AI Review** + que la factura se **cree** después de activarlo |
| Error de usuario con dos tipos | El Manager **no** debe implicar Portal/Internal extra; grupos User y Manager son independientes |
| Correo Not Processed pidiendo OC | Check **Require Purchase Order for Email** activo y el XML/asunto no traen una OC confirmada |
| Correo procesó sin OC y no debía | El check está off (default). Encenderlo y repetir H2 |
| Log sin Source / Purchase Order | Módulo base no está en `17.0.1.7.0` (update `-u bo_supplier_automation`) |

---

## 8. Parámetros técnicos (referencia)

| Clave `ir.config_parameter` | Uso |
|-----------------------------|-----|
| `bo_supplier_automation.gemini_api_key` | API Gemini |
| `bo_supplier_automation.gemini_model` | Modelo (default `gemini-2.5-flash`) |
| `bo_supplier_automation.gemini_system_instruction` | Prompt sistema extracción |
| `bo_supplier_automation.gemini_extraction_prompt` | Prompt extracción |
| `bo_supplier_automation.invoice_journal_id` | Diario factura |
| `bo_supplier_automation.default_journal_id` | Diario documento soporte |
| `bo_supplier_automation.default_product_id` | Producto fallback |
| `bo_supplier_automation.async_enabled` | Cola |
| `bo_supplier_automation.require_purchase_order` | Exigir OC confirmada en **correo** (`True`/`False`, default `False`) |
| `bo_supplier_automation.queue_batch_size` | Lote cron |
| `bo_supplier_automation.auto_dian_ack` | Acuse RADIAN 030 |
| `bo_supplier_automation.auditor_enabled` | Segundo llamado auditor |
| `bo_supplier_automation.auditor_system_instruction` | Prompt sistema auditor |
| `bo_supplier_automation.auditor_extraction_prompt` | Prompt auditor |

Consulta rápida: **Ajustes → Técnico → Parámetros → Parámetros del sistema** (filtrar `bo_supplier_automation`).

Motivos de falla nuevos (XML data, visibles en **Configuration → Fail Reasons**):

| XML ID | Nombre (EN) |
|--------|-------------|
| `fail_reason_po_required` | A confirmed purchase order is required for email intake |
| `fail_reason_po_vat_mismatch` | Document supplier NIT does not match the purchase order vendor |
| `fail_reason_po_company_mismatch` | Document receiver company does not match the purchase order company |
| `fail_reason_po_already_processed` | This purchase order already has a processed vendor bill from the portal |

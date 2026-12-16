# Manual de operación — BackOffice Supplier Automation

**Módulo:** `bo_supplier_automation`  
**Versión:** `17.0.1.1.1`  
**Autor:** BackOffice SAS — [https://boffice.cloud](https://boffice.cloud)  
**Odoo:** 17.0

---

## 1. Descripción general

El módulo automatiza la recepción de documentos de proveedores por correo electrónico:

- **XML DIAN / UBL 2.1** (prioritario): parseo nativo, creación de factura de proveedor.
- **PDF** (fallback): extracción con **Google Gemini 1.5 Flash**.
- **ZIP** con XML interno: descomprime y procesa el XML.
- **Acuse DIAN automático** vía **Jorels** (evento RADIAN 030).
- **Cola asíncrona** para procesar múltiples correos en paralelo por lotes.
- **Auditoría completa** en logs de correo, Gemini y facturas.

---

## 2. Prerrequisitos

### 2.1 Entorno técnico

| Requisito | Detalle |
|-----------|---------|
| **Odoo** | 17.0 |
| **Python** | Paquetes `requests` y `lxml` instalados en el entorno |
| **Conectividad** | Salida HTTPS a `generativelanguage.googleapis.com` (Gemini) y APIs Jorels (`edipo.jorels.com`, `nimbus.jorels.com`) |
| **Cron activo** | El planificador de Odoo debe estar corriendo (procesamiento de cola cada 1 minuto) |

### 2.2 Módulos Odoo requeridos

El módulo instala automáticamente sus dependencias:

```
account
mail
purchase
l10n_co_edi_jorels   ← Facturación electrónica DIAN (Jorels)
```

**Comando de instalación:**

```bash
odoo-bin -d NOMBRE_BD -i l10n_co_edi_jorels,bo_supplier_automation
```

**Comando de actualización:**

```bash
odoo-bin -d NOMBRE_BD -u l10n_co_edi_jorels,bo_supplier_automation
```

### 2.3 Configuración previa en Odoo

Antes de usar el módulo, debe existir:

1. **Compañías** con NIT (`vat`) configurado en `res.company`.
2. **Diario de compras** activo por compañía.
3. **Servidor de correo entrante** configurado (Fetchmail / alias entrante).
4. **Jorels** configurado por compañía:
   - EDI habilitado (`ei_enable`)
   - API Key Jorels
   - Token Nimbus (para consulta de CUFE cuando aplique)
   - Ambiente de pruebas o producción según corresponda
5. **Usuario técnico** con datos DIAN completos (para eventos RADIAN):
   - Tipo de documento de identificación
   - Número de documento (VAT)
   - Nombre y apellido
   - Cargo (`function`)

### 2.4 Cuenta Google Gemini (solo si recibirán PDFs)

- API Key de Google AI Studio / Google Cloud.
- Cuota activa del modelo `gemini-1.5-flash` (o `gemini-1.5-flash-8b`).

---

## 3. Instalación y permisos

### 3.1 Grupos de seguridad

| Grupo | Permisos |
|-------|----------|
| **Supplier Automation / User** | Lectura de logs, tablero, pendientes de revisión |
| **Supplier Automation / Manager** | CRUD completo + menú Configuración |

Asignar grupos en: **Ajustes → Usuarios → [Usuario] → Supplier Automation**.

### 3.2 Menús disponibles

```
Automatización de Proveedores
├── Tablero              → KPIs en tiempo real
├── Analítica            → Gráficos y pivot de logs
├── Logs de Correos      → Auditoría de cada correo
├── Pendientes de Revisión → Facturas en manual_review
└── Configuración (Manager)
    ├── Motivos de Falla
    ├── Sinónimos de Compañía (NIT)
    └── Log de API Gemini
```

---

## 4. Configuraciones adicionales

### 4.1 Ajustes del módulo

**Ruta:** Ajustes → Contabilidad → bloque **Supplier Automation**

| Parámetro | Descripción | Valor recomendado |
|-----------|-------------|-------------------|
| **Gemini API Key** | Clave para extracción de PDFs | Obligatorio si hay PDFs |
| **Gemini Model** | Modelo de IA | `gemini-1.5-flash` |
| **Default Support Document Journal** | Diario de compras por defecto | Diario de compras principal |
| **Default Expense Product** | Producto genérico para líneas | Producto de gasto/servicio genérico |
| **Async Mail Processing** | Encolar correos vs. procesar al instante | `True` (producción) |
| **Queue Batch Size** | Correos por ejecución del cron (1–20) | `5` (ajustar según volumen) |
| **Automatic DIAN Acknowledgment** | Acuse RADIAN 030 vía Jorels | `True` |

### 4.2 Alias de correo entrante (manual)

El módulo **no crea** el alias automáticamente. Configurar en:

**Ajustes → Técnico → Correo electrónico → Alias**

| Campo | Valor |
|-------|-------|
| **Nombre del alias** | ej. `facturas-proveedores` |
| **Modelo** | `bo.supplier.automation.mail.log` |
| **Dirección** | ej. `facturas-proveedores@tudominio.com` |

El servidor entrante (Fetchmail / OAuth) debe apuntar a ese buzón.

### 4.3 Sinónimos de compañía (NIT)

**Ruta:** Automatización de Proveedores → Configuración → Sinónimos de Compañía (NIT)

Útil cuando el XML trae un NIT receptor distinto al registrado en Odoo (filiales, formatos alternos, guiones, etc.).

| Campo | Ejemplo |
|-------|---------|
| **Nombre** | Filial Bogotá |
| **NIT** | `901000111-1` |
| **Compañía** | Compañía matriz en Odoo |

### 4.4 Configuración Jorels (por compañía)

Verificar en la ficha de compañía / ajustes Jorels:

- [ ] `ei_enable` = activo
- [ ] API Key Jorels configurada
- [ ] Nimbus API Key (consulta CUFE en facturas de proveedor)
- [ ] Secuencias RADIAN `radian_030_supplier` existentes
- [ ] Ambiente de pruebas con `TestSetId` si no es producción

### 4.5 Cron de cola

| Campo | Valor |
|-------|-------|
| **Nombre** | Supplier Automation: Process Mail Queue |
| **Intervalo** | 1 minuto |
| **Modelo** | `bo.supplier.automation.mail.log` |
| **Estado** | Activo |

Verificar en: **Ajustes → Técnico → Automatización → Acciones planificadas**.

Para alto volumen (10+ correos simultáneos): subir **Queue Batch Size** a `10`–`15` y confirmar que el cron corre sin retrasos.

---

## 5. Flujo operativo

```mermaid
flowchart TD
    A[Correo entrante con adjuntos] --> B[Log creado - estado: Queued]
    B --> C{Cron procesa lote}
    C --> D[Estado: Processing]
    D --> E{¿Adjunto válido?}
    E -->|No| F[Failed]
    E -->|Sí| G{¿XML/ZIP?}
    G -->|Sí| H[Parseo UBL 2.1]
    G -->|No| I[Extracción Gemini PDF]
    H --> J{¿NIT receptor válido?}
    I --> J
    J -->|No| F
    J -->|Sí| K{¿Duplicado?}
    K -->|Sí| F
    K -->|No| L[Crear factura proveedor]
    L --> M{¿Fecha mes anterior?}
    M -->|Sí| N[manual_review]
    M -->|No| O[draft]
    L --> P{¿XML + acuse DIAN?}
    P -->|Éxito| Q[Processed]
    P -->|Falla acuse| N
    N --> Q
    O --> Q
```

### 5.1 Estados del log de correo

| Estado | Significado |
|--------|-------------|
| `Queued` | En cola, esperando cron |
| `Processing` | Procesándose en este momento |
| `Processed` | Factura creada (puede tener acuse DIAN pendiente/fallido) |
| `Not Processed` | Error; ver motivo de falla |

### 5.2 Estados de la factura

| Estado | Cuándo ocurre |
|--------|---------------|
| `draft` | Factura creada correctamente, mes actual |
| `manual_review` | Fecha anterior al mes actual **o** fallo en acuse DIAN |

### 5.3 Motivos de falla precargados

1. Sin adjuntos válidos (.zip, .xml, .pdf)
2. NIT receptor no pertenece al grupo
3. XML inválido (UBL 2.1)
4. Documento duplicado
5. Gemini HTTP 402 (pago requerido)
6. Gemini HTTP 429 (cuota excedida)
7. Error Gemini / procesamiento
8. Fallo acuse DIAN (Jorels)

---

## 6. Guía de pruebas y validación

### 6.1 Checklist pre-go-live

| # | Verificación | ¿OK? |
|---|-------------|------|
| 1 | Módulo instalado sin errores | ☐ |
| 2 | Grupos asignados a usuarios clave | ☐ |
| 3 | Alias de correo apunta a `bo.supplier.automation.mail.log` | ☐ |
| 4 | Cron de cola activo | ☐ |
| 5 | NIT de compañías configurados | ☐ |
| 6 | Diario y producto por defecto en ajustes | ☐ |
| 7 | Jorels EDI habilitado + API Key | ☐ |
| 8 | Usuario técnico con datos DIAN completos | ☐ |
| 9 | Gemini API Key (si hay PDFs) | ☐ |
| 10 | Correo de prueba enviado y procesado | ☐ |

---

### 6.2 Pruebas funcionales manuales

#### Prueba 1 — XML DIAN válido (flujo completo)

**Objetivo:** Validar parseo UBL, creación de factura y acuse DIAN.

**Pasos:**

1. Enviar correo al alias con adjunto `.xml` o `.zip` con XML UBL 2.1.
2. El NIT receptor del XML debe coincidir con una compañía del grupo.
3. Esperar 1–2 minutos (cola async) o desactivar async para prueba inmediata.
4. Revisar **Logs de Correos** → estado `Processed`.
5. Abrir la factura vinculada → verificar proveedor, referencia, total.
6. Verificar acuse DIAN: campo `DIAN Acknowledgment` = `Success` o revisar evento RADIAN 030 en Jorels.

**Resultado esperado:** Log `Processed`, factura en `draft`, acuse DIAN exitoso.

---

#### Prueba 2 — PDF internacional (Gemini)

**Objetivo:** Validar extracción IA cuando no hay XML.

**Pasos:**

1. Configurar Gemini API Key.
2. Enviar correo con solo adjunto `.pdf` (factura USD u otro formato).
3. Revisar log → pestaña **Gemini API Logs** (tokens, costo estimado).
4. Verificar factura creada con datos extraídos.

**Resultado esperado:** Log `Processed`, entrada en log Gemini con status `200`.

---

#### Prueba 3 — NIT receptor inválido

**Objetivo:** Validar rechazo por enrutamiento.

**Pasos:**

1. Enviar XML con NIT receptor que no exista en ninguna compañía ni sinónimo.
2. Revisar log → estado `Not Processed`.
3. Motivo: *Receiver NIT does not belong to any company in the group*.

---

#### Prueba 4 — Documento duplicado

**Objetivo:** Evitar doble registro.

**Pasos:**

1. Procesar un XML correctamente.
2. Reenviar el mismo XML (mismo proveedor + número de factura o CUFE).
3. Verificar rechazo con motivo *Duplicate document*.

---

#### Prueba 5 — Fecha de mes anterior

**Objetivo:** Validar `manual_review` por antigüedad.

**Pasos:**

1. Enviar XML con `IssueDate` del mes anterior.
2. Verificar factura en estado `Pending Manual Review`.
3. Revisar mensaje en chatter de la factura.

---

#### Prueba 6 — Cola con múltiples correos

**Objetivo:** Validar procesamiento masivo.

**Pasos:**

1. Confirmar `Async Mail Processing` = activo, `Queue Batch Size` = 5.
2. Enviar 10 correos con XMLs distintos en menos de 1 minuto.
3. Monitorear **Tablero** → contador `Queued` baja, `Processed` sube.
4. En 2–3 minutos todos deben estar procesados.

---

#### Prueba 7 — Fallo acuse DIAN → revisión manual

**Objetivo:** Validar integración Jorels con error controlado.

**Pasos:**

1. En ambiente de pruebas, enviar XML sin CUFE válido o con Jorels mal configurado.
2. Verificar factura en `manual_review`.
3. Campo `DIAN Acknowledgment` = `Failed` + detalle del error.
4. Log de correo: `dian_ack_state` = `Failed`, pero estado general `Processed` (la factura sí se creó).

---

#### Prueba 8 — Reprocesamiento

**Objetivo:** Validar botón Reprocess tras corregir configuración.

**Pasos:**

1. Abrir un log en `Not Processed`.
2. Corregir la causa (ej. agregar sinónimo NIT, configurar Gemini).
3. Clic en **Reprocess**.
4. Verificar nuevo intento y cambio de estado.

---

### 6.3 Pruebas automatizadas (CI / desarrollo)

El módulo incluye tests en `bo_supplier_automation/tests/`:

| Archivo | Qué valida |
|---------|------------|
| `test_processor.py` | Parseo XML, creación factura, duplicados, fecha vencida, NIT inválido |
| `test_mail_queue.py` | Cola async, cron por lotes, reproceso, timestamps |
| `test_jorels_integration.py` | Acuse DIAN (mock), desactivación por config |

**Ejecutar todos los tests del módulo:**

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags bo_supplier_automation \
  --stop-after-init \
  -u bo_supplier_automation
```

**Ejecutar un archivo específico:**

```bash
odoo-bin -d NOMBRE_BD \
  --test-enable \
  --test-tags /bo_supplier_automation:TestBoSupplierAutomationProcessor \
  --stop-after-init
```

> Los tests usan etiqueta `post_install` y requieren BD con módulos contables instalados.

---

### 6.4 Monitoreo en producción

**Tablero (KPIs):**

- Correos en cola / procesando
- Tasa de éxito (%)
- Tiempo promedio de procesamiento
- Costo acumulado Gemini
- Fallos de acuse DIAN
- Motivo de falla más frecuente

**Analítica:**

- Gráfico por estado y compañía
- Tendencia diaria de procesamiento
- Costo Gemini por día

**Alertas recomendadas (revisión periódica):**

- Logs en `Queued` por más de 5 minutos → revisar cron
- Aumento de fallos Gemini 429 → subir cuota o bajar volumen PDF
- Aumento de `manual_review` → revisar configuración Jorels o fechas de documentos

---

## 7. Solución de problemas frecuentes

| Síntoma | Causa probable | Acción |
|---------|----------------|--------|
| Correos no llegan a Odoo | Alias / Fetchmail mal configurado | Revisar servidor entrante y modelo del alias |
| Quedan en `Queued` | Cron inactivo o detenido | Activar cron y worker de Odoo |
| PDF no procesa | Sin Gemini API Key | Configurar en Ajustes → Contabilidad |
| XML rechazado | No es UBL 2.1 válido | Validar estructura del XML |
| NIT no reconocido | NIT distinto al de Odoo | Crear sinónimo de compañía |
| Acuse DIAN falla | Jorels / usuario / CUFE | Revisar config Jorels y datos del usuario técnico |
| Duplicado | Factura ya existe | Normal; verificar si es reenvío legítimo |

---

## 8. Referencia rápida de parámetros técnicos

| Parámetro (`ir.config_parameter`) | Default |
|-----------------------------------|---------|
| `bo_supplier_automation.gemini_api_key` | — |
| `bo_supplier_automation.gemini_model` | `gemini-1.5-flash` |
| `bo_supplier_automation.default_journal_id` | — |
| `bo_supplier_automation.default_product_id` | — |
| `bo_supplier_automation.async_enabled` | `True` |
| `bo_supplier_automation.queue_batch_size` | `5` |
| `bo_supplier_automation.auto_dian_ack` | `True` |

---

## 9. Soporte

**BackOffice SAS** — [https://boffice.cloud](https://boffice.cloud)

# MAPEO CORRECTO DE CAMPOS - MÓDULO PILA EXPORT

**Fecha:** 2025-01-08  
**Revisión completa del repositorio**

---

## ✅ CAMPOS VERIFICADOS Y CORREGIDOS

### 1. EMPLEADO (hr.employee)

#### Campos de Identificación:
| Campo PILA | Campo Odoo Correcto | Tipo | Origen |
|------------|---------------------|------|---------|
| **Tipo ID** | `private_type_document_identification_id.code` | Many2one → code | l10n_co_hr_payroll |
| **No. ID** | `identification_id` | Char | Odoo base |

#### Campos de Nombres:
| Campo PILA | Campo Odoo Correcto | Tipo | Origen |
|------------|---------------------|------|---------|
| **Primer Apellido** | `private_surname` | Char | l10n_co_hr_payroll |
| **Segundo Apellido** | `private_second_surname` | Char | l10n_co_hr_payroll |
| **Primer Nombre** | `private_first_name` | Char | l10n_co_hr_payroll |
| **Segundo Nombre** | `private_other_names` | Char | l10n_co_hr_payroll |

#### Fallback si no existen campos colombianos:
- `lastname` (Odoo base)
- `firstname` (Odoo base)
- `name` (dividir automáticamente)

---

### 2. CONTRATO (hr.contract)

| Campo PILA | Campo Odoo | Tipo | Estado |
|------------|------------|------|---------|
| **Salario Básico** | `wage` | Float | ✅ Correcto |
| **Fecha Inicio** | `date_start` | Date | ✅ Correcto |
| **Fecha Fin** | `date_end` | Date | ✅ Correcto |
| **Empleado** | `employee_id` | Many2one | ✅ Correcto |
| **Estado** | `state` | Selection | ✅ Correcto |

---

### 3. AUSENCIAS (hr.leave)

| Campo PILA | Campo Odoo | Tipo | Estado |
|------------|------------|------|---------|
| **Tipo** | `holiday_status_id.name` | Many2one → name | ✅ Correcto |
| **Fecha Inicio** | `date_from` | Datetime | ✅ Correcto |
| **Fecha Fin** | `date_to` | Datetime | ✅ Correcto |
| **Estado** | `state` | Selection | ✅ Correcto |
| **Empleado** | `employee_id` | Many2one | ✅ Correcto |

---

### 4. NÓMINA (hr.payslip)

| Campo PILA | Campo Odoo | Tipo | Estado |
|------------|------------|------|---------|
| **Empleado** | `employee_id` | Many2one | ✅ Correcto |
| **Fecha Desde** | `date_from` | Date | ✅ Correcto |
| **Fecha Hasta** | `date_to` | Date | ✅ Correcto |
| **Líneas** | `line_ids` | One2many | ✅ Correcto |
| **Estado** | `state` | Selection | ✅ Correcto |

---

### 5. LÍNEAS DE NÓMINA (hr.payslip.line)

| Campo PILA | Campo Odoo | Tipo | Estado |
|------------|------------|------|---------|
| **Categoría** | `category_id.code` | Many2one → code | ✅ Correcto |
| **Total** | `total` | Float | ✅ Correcto |
| **Nombre** | `name` | Char | ✅ Correcto |

---

## 🔧 CORRECCIONES REALIZADAS

### Antes (Incorrecto):
```python
# Campo que NO existe
employee.l10n_co_document_type  ❌

# Uso directo de private_vat como tipo
document_type = employee.private_vat  ❌
```

### Después (Correcto):
```python
# Campo que SÍ existe
employee.private_type_document_identification_id  ✅

# Obtener código del tipo de documento
doc_type_code = employee.private_type_document_identification_id.code  ✅

# Uso de campos de nombres colombianos
first_surname = employee.private_surname  ✅
second_surname = employee.private_second_surname  ✅
first_name = employee.private_first_name  ✅
second_name = employee.private_other_names  ✅
```

---

## 📝 LÓGICA IMPLEMENTADA

### 1. Tipo de Documento:
```python
# Con fallback a 'CC' si no existe
doc_type_code = 'CC'  # Por defecto
if employee.private_type_document_identification_id:
    doc_type_code = employee.private_type_document_identification_id.code or 'CC'
```

### 2. Nombres con Fallback:
```python
# Prioridad 1: Campos colombianos
if employee.private_surname or employee.private_first_name:
    first_surname = normalize_text(employee.private_surname or '')
    second_surname = normalize_text(employee.private_second_surname or '')
    first_name = normalize_text(employee.private_first_name or '')
    second_name = normalize_text(employee.private_other_names or '')

# Prioridad 2: Campos base de Odoo
elif employee.lastname and employee.firstname:
    first_surname = normalize_text(employee.lastname)
    second_surname = ''
    first_name = normalize_text(employee.firstname)
    second_name = ''

# Prioridad 3: División automática del nombre completo
else:
    first_surname, second_surname, first_name, second_name = split_names(employee.name)
```

---

## 🎯 MODELO DE TIPO DE DOCUMENTO

**Modelo:** `l10n_co_edi_jorels.type_document_identifications`

**Campos:**
- `name` - Nombre del tipo (ej: "Cédula de Ciudadanía")
- `code` - Código (ej: "13" que corresponde a CC)
- `scope` - Ámbito (personas vs empresas)

**Códigos comunes:**
- CC = Cédula de Ciudadanía
- CE = Cédula de Extranjería
- TI = Tarjeta de Identidad
- NIT = Número de Identificación Tributaria
- PA = Pasaporte

---

## ✅ DEPENDENCIAS ACTUALIZADAS

**En `__manifest__.py`:**
```python
'depends': [
    'base',
    'hr',
    'hr_payroll',
    'hr_contract',
    'hr_holidays',
    'l10n_co',
    'l10n_co_edi_jorels',  # ← AGREGADO para tipos de documento
],
```

---

## 🔍 ARCHIVOS MODIFICADOS

1. **`models/pila_export_config.py`:**
   - Línea 444: Validación de `private_type_document_identification_id`
   - Líneas 454-456: Obtención del código de tipo documento
   - Líneas 459-469: Uso de campos colombianos de nombres
   - Línea 583: Uso de `doc_type_code` en lugar de campo directo

2. **`__manifest__.py`:**
   - Agregada dependencia `l10n_co_edi_jorels`

3. **`MAPEO_CAMPOS_COMPLETO.md`:**
   - Actualizada referencia de campo de tipo documento

---

## ✅ VERIFICACIÓN FINAL

### Campos del Repositorio (Confirmados):

**hr.employee (extendido por l10n_co_hr_payroll):**
- ✅ `private_vat` - String con número de identificación
- ✅ `private_type_document_identification_id` - Many2one al tipo de documento
- ✅ `private_surname` - Primer apellido
- ✅ `private_second_surname` - Segundo apellido
- ✅ `private_first_name` - Primer nombre
- ✅ `private_other_names` - Otros nombres
- ✅ `identification_id` - Campo base de Odoo

**l10n_co_edi_jorels.type_document_identifications:**
- ✅ `name` - Nombre del tipo
- ✅ `code` - Código del tipo
- ✅ `scope` - Ámbito

### Estado: ✅ TODOS LOS CAMPOS CORRECTAMENTE MAPEADOS

---

**Revisión completada:** Todos los campos están ahora correctamente mapeados según el repositorio real de Odoo.

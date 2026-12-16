# MAPEO COMPLETO DE CAMPOS PILA

**Fecha:** 2025-01-08  
**Fuente:** Instructivo Cargue PILA v.1.0 + RFC

---

## CAMPOS OFICIALES DEL ARCHIVO PILA

Según el instructivo oficial, estos son los campos requeridos agrupados por categoría:

### 1. DATOS DEL COTIZANTE (Empleado)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 1 | Tipo ID | `employee_id.private_vat` | Selection | ✅ Sí | ✅ | CC, CE, TI, NIT, RC, PA, PE |
| 2 | No ID | `employee_id.identification_id` | Char | ✅ Sí | ✅ | Limpieza: quitar puntos y espacios |
| 3 | Primer Apellido | `employee_id.lastname` | Char | ✅ Sí | ✅ | Mayúsculas, sin tildes, sin Ñ |
| 4 | Segundo Apellido | Split de nombres | Char | ❌ No | ✅ | Mayúsculas, sin tildes, sin Ñ |
| 5 | Primer Nombre | `employee_id.firstname` | Char | ✅ Sí | ✅ | Mayúsculas, sin tildes, sin Ñ |
| 6 | Segundo Nombre | Split de nombres | Char | ❌ No | ✅ | Mayúsculas, sin tildes, sin Ñ |
| 7 | Departamento | `employee_id.l10n_co_state_id` | Many2one | ✅ Sí | ❌ | Código DANE |
| 8 | Ciudad/Municipio | `employee_id.l10n_co_city_id` | Many2one | ✅ Sí | ❌ | Código DANE |
| 9 | Subtipo Cotizante | Configuración | Selection | ✅ Sí | ❌ | 1=Dependiente, 2=Independiente, etc. |
| 10 | Extranjero | `employee_id.country_id` | Boolean | ❌ No | ❌ | SI/NO |

### 2. DATOS DE SALARIOS Y HORAS

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 11 | Salario Básico | `contract_id.wage` | Float | ✅ Sí | ⚠️ | Usado para IBC |
| 12 | Salario Integral | `contract_id.struct_id` | Selection | ❌ No | ❌ | SI/NO |
| 13 | Salario Variable | Cálculo especial | Float | ❌ No | ❌ | Comisiones, bonos variables |
| 14 | Horas Laboradas | `hr.attendance` | Integer | ❌ No | ❌ | Si aplica |

### 3. NOVEDADES DEL MES

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 15 | ING (Ingreso) | `contract_id.date_start` | Char(1) | ❌ No | ✅ | X si ingresó en el mes |
| 16 | Fecha ING | `contract_id.date_start` | Date | ❌ No | ❌ | Si ING = X |
| 17 | RET (Retiro) | `contract_id.date_end` | Char(1) | ❌ No | ✅ | X si se retiró en el mes |
| 18 | Fecha RET | `contract_id.date_end` | Date | ❌ No | ❌ | Si RET = X |
| 19 | VSP (Var. Salario Permanente) | Comparación wage | Char(1) | ❌ No | ❌ | X si cambió salario |
| 20 | Fecha VSP | Fecha del cambio | Date | ❌ No | ❌ | Si VSP = X |
| 21 | TDE (Traslado Desde EPS) | Cambio EPS | Char(1) | ❌ No | ❌ | X si aplica |
| 22 | TAE (Traslado A EPS) | Cambio EPS | Char(1) | ❌ No | ❌ | X si aplica |
| 23 | TDP (Traslado Desde Pensión) | Cambio AFP | Char(1) | ❌ No | ❌ | X si aplica |
| 24 | TAP (Traslado A Pensión) | Cambio AFP | Char(1) | ❌ No | ❌ | X si aplica |
| 25 | VST (Var. Salario Transitoria) | Temp. change | Char(1) | ❌ No | ❌ | X si aplica |
| 26 | SLN (Suspensión Lic. No Rem.) | `hr.leave` | Integer | ❌ No | ❌ | Días de licencia |
| 27 | SLN Fecha Inicio | `hr.leave.date_from` | Date | ❌ No | ❌ | Si SLN > 0 |
| 28 | SLN Fecha Fin | `hr.leave.date_to` | Date | ❌ No | ❌ | Si SLN > 0 |
| 29 | IGE (Incapacidad General) | `hr.leave` | Integer | ❌ No | ❌ | Días de incapacidad |
| 30 | IGE Fecha Inicio | `hr.leave.date_from` | Date | ❌ No | ❌ | Si IGE > 0 |
| 31 | IGE Fecha Fin | `hr.leave.date_to` | Date | ❌ No | ❌ | Si IGE > 0 |
| 32 | LMA (Licencia Maternidad) | `hr.leave` | Integer | ❌ No | ❌ | Días |
| 33 | LMA Fecha Inicio | `hr.leave.date_from` | Date | ❌ No | ❌ | Si LMA > 0 |
| 34 | LMA Fecha Fin | `hr.leave.date_to` | Date | ❌ No | ❌ | Si LMA > 0 |
| 35 | VAC-LR (Vacaciones-Lic. Rem.) | `hr.leave` | Integer | ❌ No | ❌ | Días |
| 36 | VAC-LR Fecha Inicio | `hr.leave.date_from` | Date | ❌ No | ❌ | Si VAC-LR > 0 |
| 37 | VAC-LR Fecha Fin | `hr.leave.date_to` | Date | ❌ No | ❌ | Si VAC-LR > 0 |
| 38 | AVP (Aporte Voluntario Pensión) | Campo nuevo | Char(1) | ❌ No | ❌ | X si aplica |
| 39 | VCT (Variación Centros Trabajo) | Campo nuevo | Integer | ❌ No | ❌ | Días |
| 40 | VCT Fecha Inicio | Campo nuevo | Date | ❌ No | ❌ | Si VCT > 0 |
| 41 | VCT Fecha Fin | Campo nuevo | Date | ❌ No | ❌ | Si VCT > 0 |
| 42 | IRL (Incap. Riesgo Laboral) | `hr.leave` | Integer | ❌ No | ❌ | Días |
| 43 | IRL Fecha Inicio | `hr.leave.date_from` | Date | ❌ No | ❌ | Si IRL > 0 |
| 44 | IRL Fecha Fin | `hr.leave.date_to` | Date | ❌ No | ❌ | Si IRL > 0 |

### 4. PENSIÓN (AFP)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 45 | AFP (Código) | `employee_id.afp_id.code` | Char | ✅ Sí | ❌ | Código administradora |
| 46 | Días Cotizados Pensión | Cálculo | Integer | ✅ Sí | ✅ | Default 30 |
| 47 | IBC Pensión | Cálculo complejo | Float | ✅ Sí | ⚠️ | Devengos + Novedades |
| 48 | Tarifa (%) Pensión | Por ley / config | Float | ✅ Sí | ❌ | 16% típico |
| 49 | Cotización Pensión | IBC * Tarifa | Float | ✅ Sí | ❌ | Calculado |
| 50 | Aporte Voluntario Afiliado | Campo nuevo | Float | ❌ No | ❌ | Adicional |
| 51 | Valor No Retenido | Cálculo | Float | ❌ No | ❌ | Parte empleado |
| 52 | Aportes a FS | Si IBC > 4 SMMLV | Float | ❌ No | ❌ | Fondo Solidaridad |
| 53 | Aportes Subsistencia | Si IBC > 16 SMMLV | Float | ❌ No | ❌ | Fondo Subsistencia |
| 54 | Total Cotización Pensión | Suma | Float | ❌ No | ❌ | Total AFP |
| 55 | Nueva AFP (Código) | Si TAP = X | Char | ❌ No | ❌ | Traslado |

### 5. SALUD (EPS)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 56 | EPS (Código) | `employee_id.eps_id.code` | Char | ✅ Sí | ❌ | Código administradora |
| 57 | Días Cotizados Salud | Cálculo | Integer | ✅ Sí | ✅ | Default 30 |
| 58 | IBC Salud | Cálculo complejo | Float | ✅ Sí | ⚠️ | Devengos + Novedades |
| 59 | Tarifa (%) Salud | Por ley / config | Float | ✅ Sí | ❌ | 12.5% típico |
| 60 | Cotización Salud | IBC * Tarifa | Float | ✅ Sí | ❌ | Calculado |
| 61 | Valor UPC Adicional | Si aplica | Float | ❌ No | ❌ | Beneficiarios |
| 62 | N° Autorizac. Incap. EG | Si IGE > 0 | Char | ❌ No | ❌ | Número autorización |
| 63 | Valor Incapacidad EG | Calculado | Float | ❌ No | ❌ | Monto |
| 64 | N° Autorizac. Lic. Maternidad | Si LMA > 0 | Char | ❌ No | ❌ | Número autorización |
| 65 | Valor Lic. Maternidad | Calculado | Float | ❌ No | ❌ | Monto |
| 66 | Nueva EPS (Código) | Si TAE = X | Char | ❌ No | ❌ | Traslado |

### 6. RIESGOS LABORALES (ARL)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 67 | ARL (Código) | `employee_id.arl_id.code` | Char | ✅ Sí | ❌ | Código administradora |
| 68 | Clase Riesgo | `contract_id.risk_class` | Selection | ✅ Sí | ❌ | 1-5 |
| 69 | Tarifa (%) ARL | Según clase | Float | ✅ Sí | ❌ | 0.522% - 6.96% |
| 70 | Días Cotizados ARL | Cálculo | Integer | ❌ No | ❌ | Default 30 |
| 71 | Cotización ARL | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 72 | Centro de Trabajo | `employee_id.work_location` | Char | ❌ No | ❌ | Lugar físico |
| 73 | Código Actividad Económica | `company_id.ciiu_code` | Char | ❌ No | ❌ | CIIU |

### 7. PARAFISCALES

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 74 | CCF (Código) | `employee_id.ccf_id.code` | Char | ❌ No | ❌ | Caja Compensación |
| 75 | IBC CCF | = IBC Salud | Float | ❌ No | ❌ | Base |
| 76 | Tarifa (%) CCF | 4% típico | Float | ❌ No | ❌ | Porcentaje |
| 77 | Aporte CCF | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 78 | IBC Otros Parafiscales | = IBC Salud | Float | ❌ No | ❌ | Base común |
| 79 | Tarifa (%) SENA | 2% típico | Float | ❌ No | ❌ | Porcentaje |
| 80 | Aporte SENA | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 81 | Tarifa (%) ICBF | 3% típico | Float | ❌ No | ❌ | Porcentaje |
| 82 | Aporte ICBF | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 83 | Tarifa (%) ESAP | Variable | Float | ❌ No | ❌ | Si aplica |
| 84 | Aporte ESAP | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 85 | Tarifa (%) MEN | Variable | Float | ❌ No | ❌ | Si aplica |
| 86 | Aporte MEN | IBC * Tarifa | Float | ❌ No | ❌ | Calculado |
| 87 | Exonerado Parafiscales | Según Ley 1607 | Selection | ❌ No | ❌ | SI/NO |

### 8. DATOS DE LA PLANILLA (Encabezado)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 88 | Periodo Salud | Mes/Año | Char(7) | ✅ Sí | ✅ | YYYY-MM |
| 89 | Periodo Pensión | Mes/Año | Char(7) | ✅ Sí | ✅ | YYYY-MM |
| 90 | Tipo Planilla | Configuración | Selection | ✅ Sí | ❌ | E=Electrónica, etc. |
| 91 | Planilla Asociada | Si es corrección | Char | ❌ No | ❌ | Número planilla anterior |
| 92 | Fecha Planilla | Auto | Date | ❌ No | ❌ | Fecha generación |
| 93 | Código Sucursal | `company_id.branch_code` | Char | ❌ No | ❌ | Si aplica |
| 94 | Nombre Sucursal | `company_id.branch_name` | Char | ❌ No | ❌ | Si aplica |
| 95 | Tipo Aportante | Configuración | Selection | ✅ Sí | ❌ | Persona jurídica, etc. |
| 96 | Razón Social | `company_id.name` | Char | ✅ Sí | ❌ | Nombre empresa |
| 97 | NIT Aportante | `company_id.vat` | Char | ✅ Sí | ❌ | Identificación empresa |

### 9. UPC ADICIONAL (Beneficiarios)

| # | Campo PILA | Campo Odoo | Tipo | Obligatorio | Implementado | Notas |
|---|------------|------------|------|-------------|--------------|-------|
| 98 | Tipo ID Cotizante Principal | Si hay UPC adicional | Char | ❌ No | ❌ | Tipo doc beneficiario |
| 99 | No ID Cotizante Principal | Si hay UPC adicional | Char | ❌ No | ❌ | ID beneficiario |

---

## RESUMEN DE IMPLEMENTACIÓN

### Por Estado:
- ✅ **Completamente Implementado:** 10 campos (10.1%)
- ⚠️ **Parcialmente Implementado:** 3 campos (3.0%)
- ❌ **No Implementado:** 86 campos (86.9%)

### Por Prioridad:
- 🔴 **Obligatorios:** 24 campos (14 implementados, 10 faltantes)
- 🟡 **Opcionales:** 75 campos (0 implementados, 75 faltantes)

### Por Categoría:
1. **Datos Cotizante:** 3/10 (30%)
2. **Salarios:** 0/4 (0%)
3. **Novedades:** 2/29 (7%)
4. **Pensión:** 2/11 (18%)
5. **Salud:** 2/11 (18%)
6. **ARL:** 0/7 (0%)
7. **Parafiscales:** 0/14 (0%)
8. **Planilla:** 2/10 (20%)
9. **UPC Adicional:** 0/2 (0%)

---

## CAMPOS QUE NECESITAN MODELOS NUEVOS EN ODOO

### Administradoras (res.partner o modelos específicos):
1. `pila.afp` - Administradoras de Pensión
2. `pila.eps` - Entidades Promotoras de Salud
3. `pila.arl` - Administradoras de Riesgos Laborales
4. `pila.ccf` - Cajas de Compensación Familiar

Campos por modelo:
- `code` (Código oficial)
- `name` (Nombre)
- `active` (Activo/Inactivo)

### Configuración SMMLV:
Modelo: `pila.smmlv.config`
- `year` (Año)
- `amount` (Valor SMMLV)
- `company_id` (Compañía)

### Códigos DANE:
Modelo: `pila.dane.code`
- `code` (Código)
- `department_code` (Código departamento)
- `department_name` (Nombre departamento)
- `city_name` (Nombre ciudad)

### Tarifas por Clase de Riesgo:
Modelo: `pila.arl.tariff`
- `risk_class` (Clase 1-5)
- `min_rate` (Tarifa mínima %)
- `max_rate` (Tarifa máxima %)
- `year` (Año vigencia)

---

## CAMPOS A AGREGAR EN EMPLEADO (hr.employee):
- `afp_id` → Many2one('pila.afp')
- `eps_id` → Many2one('pila.eps')
- `arl_id` → Many2one('pila.arl')
- `ccf_id` → Many2one('pila.ccf')
- `l10n_co_state_id` → Código DANE departamento
- `l10n_co_city_id` → Código DANE ciudad
- `subtipo_cotizante` → Selection
- `foreign_worker` → Boolean

## CAMPOS A AGREGAR EN CONTRATO (hr.contract):
- `risk_class` → Selection('1','2','3','4','5')
- `is_integral_salary` → Boolean
- `work_location` → Char

---

## PRIORIDAD DE IMPLEMENTACIÓN

### FASE 1 - Crítico (Campos Obligatorios):
1. Administradoras (AFP, EPS, ARL)
2. Códigos DANE
3. Cálculo IBC completo
4. Tarifas de cotización
5. Subtipo cotizante

### FASE 2 - Alta (Novedades Principales):
6. Integración hr.leave (SLN, IGE, LMA)
7. VSP (Variación salario)
8. Traslados (TDE, TAE, TDP, TAP)

### FASE 3 - Media (Parafiscales):
9. CCF, SENA, ICBF
10. Exoneración Ley 1607
11. IBC otros parafiscales

### FASE 4 - Baja (Complementarios):
12. UPC Adicional
13. Otros tipos de novedades (VAC-LR, VCT, IRL)
14. Valores autorizaciones incapacidades

---

**FIN DEL MAPEO**

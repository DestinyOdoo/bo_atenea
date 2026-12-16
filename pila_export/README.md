# Módulo de Exportación PILA

## Descripción

Módulo para la exportación de archivos PILA (Planilla Integrada de Liquidación de Aportes) para el sistema de seguridad social colombiano.

## Características

- ✅ Wizard intuitivo para crear nuevas exportaciones
- ✅ Previsualización de datos antes de generar el archivo
- ✅ Validaciones previas al cargue
- ✅ Generación de archivos Excel en formato XLS
- ✅ Historial completo de archivos generados
- ✅ Auditoría de cambios con Chatter
- ✅ Permisos diferenciados (Usuario y Administrador)
- ✅ Soporte para múltiples compañías
- ✅ Traducciones en español

## Instalación

### Requisitos

- Odoo 17.0
- Python 3.10+
- Módulos base: `hr`, `hr_payroll`, `hr_contract`, `l10n_co`
- Librería Python: `xlwt`

### Instalación de dependencias

```bash
pip install xlwt
```

### Instalar el módulo

1. Copiar el módulo a la carpeta de addons de Odoo
2. Actualizar la lista de módulos
3. Buscar "Exportación PILA" e instalar

## Uso

### 1. Crear Nueva Exportación

1. Ir a **Nómina > PILA > Exportaciones > Nueva Exportación**
2. Seleccionar el mes y año del período
3. Clic en "Crear Exportación"

### 2. Previsualizar Datos

1. En la configuración creada, clic en **"1. Previsualizar Datos"**
2. El sistema cargará automáticamente todos los empleados con contratos activos en el período
3. Revisar las líneas generadas

### 3. Validar Datos

1. Clic en **"2. Validar Datos"**
2. El sistema ejecutará validaciones:
   - Tipo de documento permitido
   - Números de identificación completos
   - IBC mayor a cero
   - Datos obligatorios
3. Revisar errores y advertencias en la pestaña "Validaciones"

### 4. Generar Archivo

1. Si no hay errores críticos, clic en **"3. Generar Archivo"**
2. El archivo XLS se generará y descargará automáticamente
3. El archivo queda guardado en el historial para descargas futuras

## Estructura de Datos

### Campos Exportados

| Campo | Descripción | Tipo |
|-------|-------------|------|
| Tipo ID | Tipo de documento (CC, CE, TI, etc.) | Texto |
| No. ID | Número de identificación | Texto |
| Primer Apellido | Primer apellido del empleado | Texto |
| Segundo Apellido | Segundo apellido del empleado | Texto |
| Primer Nombre | Primer nombre del empleado | Texto |
| Segundo Nombre | Segundo nombre del empleado | Texto |
| ING | Novedad de ingreso (X si aplica) | Texto |
| RET | Novedad de retiro (X si aplica) | Texto |
| VSP | Variación salario permanente | Texto |
| SLN | Días de licencia no remunerada | Numérico |
| IGE | Días de incapacidad general | Numérico |
| IBC Pensión | Ingreso base de cotización pensión | Numérico |
| IBC Salud | Ingreso base de cotización salud | Numérico |
| Días Cotizados | Días cotizados en el período | Numérico |

## Permisos

### Usuario PILA
- Crear y gestionar exportaciones
- Generar archivos
- Ver historial

### Administrador PILA
- Todas las funciones de Usuario
- Eliminar configuraciones
- Volver exportaciones a borrador
- Gestión completa del módulo

## Notas Técnicas

- El módulo genera archivos en formato XLS (Excel 97-2003) para máxima compatibilidad
- Los archivos se almacenan en el sistema de attachments de Odoo
- Las validaciones se basan en el RFC del sistema PILA colombiano
- Soporte para múltiples monedas (utiliza digits='Payroll')

## Soporte

Para soporte técnico, contactar a:
- **Email**: soporte@destiny.co
- **Website**: https://destiny.co

## Licencia

LGPL-3

## Autor

Destiny - 2025

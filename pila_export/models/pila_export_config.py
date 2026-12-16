# -*- coding: utf-8 -*-
# models/pila_export_config.py

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import base64
import io
from datetime import datetime
import logging
import unicodedata
import re

_logger = logging.getLogger(__name__)

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None
    _logger.error('La librería xlsxwriter no está instalada. Por favor instálela: pip install xlsxwriter')


# ==================== FUNCIONES DE LIMPIEZA Y TRANSFORMACIÓN ====================

# ==================== FUNCIONES DE LIMPIEZA Y TRANSFORMACIÓN ====================

def map_document_type_code(numeric_code):
    """
    Mapea códigos numéricos de tipo de documento a códigos alfabéticos PILA
    
    Códigos DIAN Colombia:
    13 = CC (Cédula de Ciudadanía)
    22 = CE (Cédula de Extranjería)
    12 = TI (Tarjeta de Identidad)
    31 = NIT (Número de Identificación Tributaria)
    11 = RC (Registro Civil)
    41 = PA (Pasaporte)
    42 = PE (Permiso Especial de Permanencia)
    """
    code_mapping = {
        '13': 'CC',
        '22': 'CE',
        '12': 'TI',
        '31': 'NIT',
        '11': 'RC',
        '41': 'PA',
        '42': 'PE',
        'CC': 'CC',  # Si ya viene en formato texto
        'CE': 'CE',
        'TI': 'TI',
        'NIT': 'NIT',
        'RC': 'RC',
        'PA': 'PA',
        'PE': 'PE',
    }
    
    if not numeric_code:
        return 'CC'  # Por defecto
    
    return code_mapping.get(str(numeric_code), 'CC')


def clean_identification(id_number):
    """
    Limpia el número de identificación:
    - Elimina puntos
    - Elimina espacios
    - Elimina guiones
    """
    if not id_number:
        return ''
    cleaned = str(id_number).replace('.', '').replace(' ', '').replace('-', '').strip()
    return cleaned


def normalize_text(text):
    """
    Normaliza texto para PILA:
    - Convierte a mayúsculas
    - Elimina tildes (á → A, é → E, etc.)
    - Elimina caracteres especiales (Ñ → N)
    - Mantiene solo letras, números y espacios
    """
    if not text:
        return ''
    
    # Convertir a mayúsculas
    text = str(text).upper()
    
    # Eliminar tildes usando unicodedata
    # NFD: Normalización de forma canónica de descomposición
    text = unicodedata.normalize('NFD', text)
    text = ''.join(char for char in text if unicodedata.category(char) != 'Mn')
    
    # Reemplazar caracteres especiales comunes
    replacements = {
        'Ñ': 'N',
        'Ü': 'U',
        'Ä': 'A',
        'Ë': 'E',
        'Ï': 'I',
        'Ö': 'O',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    # Eliminar caracteres que no sean letras, números o espacios
    text = re.sub(r'[^A-Z0-9\s]', '', text)
    
    # Limpiar espacios múltiples
    text = ' '.join(text.split())
    
    return text


def split_names(full_name):
    """
    Divide un nombre completo en sus componentes:
    Retorna: (primer_apellido, segundo_apellido, primer_nombre, segundo_nombre)
    
    Intenta identificar apellidos y nombres basándose en patrones comunes
    """
    if not full_name:
        return ('', '', '', '')
    
    # Normalizar el nombre
    name_parts = normalize_text(full_name).split()
    
    # Por defecto, asumimos: Primer_Apellido Segundo_Apellido Primer_Nombre Segundo_Nombre
    if len(name_parts) == 0:
        return ('', '', '', '')
    elif len(name_parts) == 1:
        return (name_parts[0], '', '', '')
    elif len(name_parts) == 2:
        return (name_parts[0], '', name_parts[1], '')
    elif len(name_parts) == 3:
        return (name_parts[0], name_parts[1], name_parts[2], '')
    else:
        # 4 o más partes: primeros 2 son apellidos, siguientes 2 son nombres
        return (name_parts[0], name_parts[1], name_parts[2], ' '.join(name_parts[3:]))


def calculate_days_in_month(date_from, date_to, period_start, period_end):
    """
    Calcula los días dentro de un período específico
    """
    if not date_from or not date_to:
        return 0
    
    # Ajustar fechas al período
    start = max(date_from, period_start)
    end = min(date_to, period_end)
    
    if start > end:
        return 0
    
    # Calcular días
    days = (end - start).days + 1
    return max(0, days)


class PilaExportConfig(models.Model):
    """
    Configuración principal para la exportación PILA
    Gestiona el flujo completo de extracción y generación de archivos
    """
    _name = 'pila.export.config'
    _description = 'Configuración de Exportación PILA'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    
    # ==================== CAMPOS BÁSICOS ====================
    
    name = fields.Char(
        string='Número',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('Nuevo'),
        tracking=True,
        help='Número secuencial de la configuración'
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
        tracking=True
    )
    
    # ==================== SELECCIÓN DE PERÍODO ====================
    
    period_month = fields.Selection([
        ('01', 'Enero'),
        ('02', 'Febrero'),
        ('03', 'Marzo'),
        ('04', 'Abril'),
        ('05', 'Mayo'),
        ('06', 'Junio'),
        ('07', 'Julio'),
        ('08', 'Agosto'),
        ('09', 'Septiembre'),
        ('10', 'Octubre'),
        ('11', 'Noviembre'),
        ('12', 'Diciembre'),
    ], string='Mes', required=True, states={'done': [('readonly', True)]}, tracking=True)
    
    period_year = fields.Char(
        string='Año',
        required=True,
        size=4,
        default=lambda self: str(datetime.now().year),
        states={'done': [('readonly', True)]},
        tracking=True
    )
    
    # ==================== ESTADO Y RELACIONES ====================
    
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('preview', 'Previsualizado'),
        ('validated', 'Validado'),
        ('done', 'Generado')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    line_ids = fields.One2many(
        'pila.export.line',
        'config_id',
        string='Líneas de Previsualización',
        readonly=True
    )
    
    record_ids = fields.One2many(
        'pila.export.record',
        'config_id',
        string='Historial de Archivos Generados'
    )
    
    # ==================== CAMPOS COMPUTADOS ====================
    
    line_count = fields.Integer(
        string='Total de Líneas',
        compute='_compute_line_count',
        store=True
    )
    
    total_employees = fields.Integer(
        string='Total Empleados',
        compute='_compute_line_count',
        store=True
    )
    
    record_count = fields.Integer(
        string='Archivos Generados',
        compute='_compute_record_count'
    )
    
    validation_errors = fields.Text(
        string='Errores de Validación',
        readonly=True
    )
    
    validation_warnings = fields.Text(
        string='Advertencias',
        readonly=True
    )
    
    # ==================== MÉTODOS COMPUTE ====================
    
    @api.depends('line_ids')
    def _compute_line_count(self):
        """Calcula el número total de líneas y empleados"""
        for record in self:
            record.line_count = len(record.line_ids)
            record.total_employees = len(record.line_ids.mapped('employee_id'))
    
    @api.depends('record_ids')
    def _compute_record_count(self):
        """Calcula el número de archivos generados"""
        for record in self:
            record.record_count = len(record.record_ids)
    
    # ==================== MÉTODOS DE CREACIÓN ====================
    
    @api.model_create_multi
    def create(self, vals_list):
        """Crea la secuencia automática para el nombre"""
        for vals in vals_list:
            if vals.get('name', _('Nuevo')) == _('Nuevo'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pila.export.config') or _('Nuevo')
        return super().create(vals_list)
    
    # ==================== VALIDACIONES ====================
    
    @api.constrains('period_year')
    def _check_period_year(self):
        """Valida que el año sea válido"""
        for record in self:
            try:
                year = int(record.period_year)
                if year < 2000 or year > 2100:
                    raise ValidationError(_('El año debe estar entre 2000 y 2100'))
            except ValueError:
                raise ValidationError(_('El año debe ser un número válido'))
    
    # ==================== ACCIÓN: PREVISUALIZAR ====================
    
    def _calculate_ibc_from_payslip(self, employee, period_start, period_end):
        """
        Calcula el IBC a partir de las nóminas del empleado en el período
        Suma todos los devengos salariales
        """
        # Buscar nóminas del empleado en el período
        payslips = self.env['hr.payslip'].search([
            ('employee_id', '=', employee.id),
            ('date_from', '>=', period_start),
            ('date_to', '<=', period_end),
            ('state', 'in', ['done', 'paid'])
        ])
        
        if not payslips:
            # Si no hay nóminas procesadas, usar el salario base del contrato
            return employee.contract_id.wage if employee.contract_id else 0.0
        
        total_ibc = 0.0
        
        for payslip in payslips:
            # Sumar todos los devengos (categoría BASIC, ALW, etc.)
            # Filtrar reglas salariales que aportan al IBC
            for line in payslip.line_ids:
                # Las líneas con categoría BASIC, ALW (allowances) generalmente aportan al IBC
                if line.category_id.code in ['BASIC', 'ALW', 'GROSS']:
                    total_ibc += line.total
        
        return total_ibc if total_ibc > 0 else employee.contract_id.wage
    
    def _process_leave_days(self, employee, period_start, period_end):
        """
        Procesa las ausencias del empleado y retorna días por tipo
        
        Retorna: dict con claves 'sln', 'ige', 'lma', 'vac_lr', 'irl'
        Cada clave tiene: {'days': int, 'date_from': date, 'date_to': date}
        """
        result = {
            'sln': {'days': 0, 'date_from': False, 'date_to': False},  # Licencia No Remunerada
            'ige': {'days': 0, 'date_from': False, 'date_to': False},  # Incapacidad General
            'lma': {'days': 0, 'date_from': False, 'date_to': False},  # Licencia Maternidad
            'vac_lr': {'days': 0, 'date_from': False, 'date_to': False},  # Vacaciones/Lic Remunerada
            'irl': {'days': 0, 'date_from': False, 'date_to': False},  # Incapacidad Riesgo Laboral
        }
        
        # Buscar ausencias del empleado en el período
        leaves = self.env['hr.leave'].search([
            ('employee_id', '=', employee.id),
            ('state', '=', 'validate'),
            ('date_from', '<=', period_end),
            ('date_to', '>=', period_start)
        ])
        
        if not leaves:
            return result
        
        for leave in leaves:
            # Convertir datetime a date para comparaciones consistentes
            leave_date_from = leave.date_from.date() if hasattr(leave.date_from, 'date') else leave.date_from
            leave_date_to = leave.date_to.date() if hasattr(leave.date_to, 'date') else leave.date_to
            
            # Calcular días dentro del período
            days = calculate_days_in_month(
                leave_date_from,
                leave_date_to,
                period_start,
                period_end
            )
            
            if days <= 0:
                continue
            
            # Identificar tipo de ausencia por el nombre del tipo
            leave_type_name = leave.holiday_status_id.name.upper()
            
            # SLN: Licencia No Remunerada
            if any(word in leave_type_name for word in ['NO REMUNERA', 'SIN SUELDO', 'NO PAGA']):
                result['sln']['days'] += days
                if not result['sln']['date_from'] or leave_date_from < result['sln']['date_from']:
                    result['sln']['date_from'] = leave_date_from
                if not result['sln']['date_to'] or leave_date_to > result['sln']['date_to']:
                    result['sln']['date_to'] = leave_date_to
            
            # IGE: Incapacidad General (Enfermedad común)
            elif any(word in leave_type_name for word in ['INCAPACIDAD', 'ENFERMEDAD', 'SICK']):
                # Verificar que no sea laboral
                if 'LABORAL' not in leave_type_name and 'RIESGO' not in leave_type_name:
                    result['ige']['days'] += days
                    if not result['ige']['date_from'] or leave_date_from < result['ige']['date_from']:
                        result['ige']['date_from'] = leave_date_from
                    if not result['ige']['date_to'] or leave_date_to > result['ige']['date_to']:
                        result['ige']['date_to'] = leave_date_to
                else:
                    # IRL: Incapacidad Riesgo Laboral
                    result['irl']['days'] += days
                    if not result['irl']['date_from'] or leave_date_from < result['irl']['date_from']:
                        result['irl']['date_from'] = leave_date_from
                    if not result['irl']['date_to'] or leave_date_to > result['irl']['date_to']:
                        result['irl']['date_to'] = leave_date_to
            
            # LMA: Licencia de Maternidad/Paternidad
            elif any(word in leave_type_name for word in ['MATERNIDAD', 'PATERNIDAD', 'MATERNITY', 'PATERNITY']):
                result['lma']['days'] += days
                if not result['lma']['date_from'] or leave_date_from < result['lma']['date_from']:
                    result['lma']['date_from'] = leave_date_from
                if not result['lma']['date_to'] or leave_date_to > result['lma']['date_to']:
                    result['lma']['date_to'] = leave_date_to
            
            # VAC-LR: Vacaciones o Licencias Remuneradas
            elif any(word in leave_type_name for word in ['VACACION', 'VACATION', 'REMUNERA']):
                result['vac_lr']['days'] += days
                if not result['vac_lr']['date_from'] or leave_date_from < result['vac_lr']['date_from']:
                    result['vac_lr']['date_from'] = leave_date_from
                if not result['vac_lr']['date_to'] or leave_date_to > result['vac_lr']['date_to']:
                    result['vac_lr']['date_to'] = leave_date_to
        
        return result
    
    def action_preview_data(self):
        """
        Genera las líneas de previsualización a partir de los contratos activos
        en el período seleccionado
        
        Aplica transformaciones de datos según RFC PILA
        """
        self.ensure_one()
        
        # Limpiar líneas anteriores
        self.line_ids.unlink()
        
        # Construir fechas del período
        period_start = fields.Date.from_string(f'{self.period_year}-{self.period_month}-01')
        # Último día del mes
        if self.period_month == '12':
            period_end = fields.Date.from_string(f'{int(self.period_year)+1}-01-01')
        else:
            period_end = fields.Date.from_string(f'{self.period_year}-{int(self.period_month)+1:02d}-01')
        
        from dateutil.relativedelta import relativedelta
        period_end = period_end - relativedelta(days=1)
        
        # Buscar contratos activos en el período
        contracts = self.env['hr.contract'].search([
            ('company_id', '=', self.company_id.id),
            '|',
            '&',
            ('date_start', '<=', period_end),
            '|',
            ('date_end', '>=', period_start),
            ('date_end', '=', False),
            '&',
            ('state', '=', 'open'),
            ('date_start', '<=', period_end)
        ])
        
        if not contracts:
            raise UserError(_('No se encontraron contratos activos para el período seleccionado.'))
        
        # Obtener configuración SMMLV del año
        smmlv_config = self.env['pila.smmlv.config'].search([
            ('year', '=', self.period_year),
            ('company_id', '=', self.company_id.id)
        ], limit=1)
        
        smmlv_value = smmlv_config.amount if smmlv_config else 1300000  # Valor por defecto
        
        lines_to_create = []
        errors = []
        warnings = []
        
        for contract in contracts:
            employee = contract.employee_id
            
            # Validaciones básicas
            if not employee.identification_id:
                errors.append(f'Empleado {employee.name}: No tiene número de identificación')
                continue
            
            if not employee.private_type_document_identification_id:
                errors.append(f'Empleado {employee.name}: No tiene tipo de documento')
                continue
            
            # ========== APLICAR TRANSFORMACIONES ==========
            
            # Limpiar número de identificación
            clean_id = clean_identification(employee.identification_id)
            
            # Obtener tipo de documento y mapear a código PILA
            doc_type_code = 'CC'  # Por defecto
            if employee.private_type_document_identification_id:
                numeric_code = employee.private_type_document_identification_id.code
                doc_type_code = map_document_type_code(numeric_code)
            
            # Dividir y normalizar nombres usando los campos específicos de Colombia
            if employee.private_surname or employee.private_first_name:
                first_surname = normalize_text(employee.private_surname or '')
                second_surname = normalize_text(employee.private_second_surname or '')
                first_name = normalize_text(employee.private_first_name or '')
                second_name = normalize_text(employee.private_other_names or '')
            elif employee.lastname and employee.firstname:
                first_surname = normalize_text(employee.lastname)
                second_surname = ''
                first_name = normalize_text(employee.firstname)
                second_name = ''
            else:
                # Si no hay separación, intentar dividir el nombre completo
                first_surname, second_surname, first_name, second_name = split_names(employee.name)
            
            # Determinar novedades del mes
            ing = ''
            ing_date = False
            if contract.date_start >= period_start and contract.date_start <= period_end:
                ing = 'X'
                ing_date = contract.date_start
            
            ret = ''
            ret_date = False
            if contract.date_end and contract.date_end >= period_start and contract.date_end <= period_end:
                ret = 'X'
                ret_date = contract.date_end
            
            # VSP: Detectar variación de salario (comparar con contratos anteriores)
            vsp = ''
            vsp_date = False
            previous_contracts = self.env['hr.contract'].search([
                ('employee_id', '=', employee.id),
                ('id', '!=', contract.id),
                ('date_start', '<', contract.date_start)
            ], order='date_start desc', limit=1)
            
            if previous_contracts and previous_contracts.wage != contract.wage:
                # Verificar si el cambio fue en este mes
                if contract.date_start >= period_start and contract.date_start <= period_end:
                    vsp = 'X'
                    vsp_date = contract.date_start
            
            # ========== CALCULAR IBC ==========
            
            # Intentar calcular IBC desde nóminas procesadas
            ibc_from_payslip = self._calculate_ibc_from_payslip(employee, period_start, period_end)
            
            # IBC básico
            ibc_base = ibc_from_payslip if ibc_from_payslip > 0 else contract.wage
            
            ibc_pension = ibc_base
            ibc_salud = ibc_base
            
            # Aplicar tope máximo de 25 SMMLV
            max_ibc = smmlv_value * 25
            if ibc_pension > max_ibc:
                ibc_pension = max_ibc
                warnings.append(f'Empleado {employee.name}: IBC Pensión ajustado al tope de 25 SMMLV')
            
            if ibc_salud > max_ibc:
                ibc_salud = max_ibc
                warnings.append(f'Empleado {employee.name}: IBC Salud ajustado al tope de 25 SMMLV')
            
            # Validar IBC mínimo
            if ibc_pension < smmlv_value:
                warnings.append(f'Empleado {employee.name}: IBC Pensión ({ibc_pension:,.0f}) es menor al SMMLV ({smmlv_value:,.0f})')
            
            if ibc_salud < smmlv_value:
                warnings.append(f'Empleado {employee.name}: IBC Salud ({ibc_salud:,.0f}) es menor al SMMLV ({smmlv_value:,.0f})')
            
            # ========== PROCESAR AUSENCIAS ==========
            
            leave_data = self._process_leave_days(employee, period_start, period_end)
            
            sln_days = leave_data['sln']['days']
            sln_date_from = leave_data['sln']['date_from']
            sln_date_to = leave_data['sln']['date_to']
            
            ige_days = leave_data['ige']['days']
            ige_date_from = leave_data['ige']['date_from']
            ige_date_to = leave_data['ige']['date_to']
            
            lma_days = leave_data['lma']['days']
            lma_date_from = leave_data['lma']['date_from']
            lma_date_to = leave_data['lma']['date_to']
            
            # ========== CALCULAR FONDOS ADICIONALES ==========
            
            # Fondo de Solidaridad: Si IBC > 4 SMMLV
            solidarity_fund = 0.0
            if ibc_pension > (smmlv_value * 4):
                # 1% del excedente sobre 4 SMMLV hasta 16 SMMLV
                if ibc_pension <= (smmlv_value * 16):
                    solidarity_fund = ibc_pension * 0.01
                else:
                    # 1% adicional sobre el excedente de 16 SMMLV
                    solidarity_fund = (smmlv_value * 16) * 0.01 + (ibc_pension - smmlv_value * 16) * 0.01
            
            # Fondo de Subsistencia: Si IBC > 16 SMMLV
            subsistence_fund = 0.0
            if ibc_pension > (smmlv_value * 16):
                subsistence_fund = (ibc_pension - smmlv_value * 16) * 0.01
            
            # ========== OBTENER ADMINISTRADORAS ==========
            
            # Buscar AFP, EPS, ARL, CCF del empleado
            # Por ahora dejamos en blanco, se pueden configurar manualmente
            afp_id = False
            eps_id = False
            arl_id = False
            ccf_id = False
            
            # Tipo de cotizante por defecto
            cotizante_type = '1'  # Dependiente
            
            # Clase de riesgo por defecto
            risk_class = '1'  # Riesgo mínimo
            
            # Crear línea
            line_vals = {
                'config_id': self.id,
                'employee_id': employee.id,
                'contract_id': contract.id,
                'document_type': doc_type_code,
                'identification_number': clean_id,
                'first_surname': first_surname[:60] if first_surname else '',
                'second_surname': second_surname[:60] if second_surname else '',
                'first_name': first_name[:60] if first_name else '',
                'second_name': second_name[:60] if second_name else '',
                'basic_salary': contract.wage,
                'ing': ing,
                'ing_date': ing_date,
                'ret': ret,
                'ret_date': ret_date,
                'vsp': vsp,
                'vsp_date': vsp_date,
                'sln': sln_days,
                'sln_date_from': sln_date_from,
                'sln_date_to': sln_date_to,
                'ige': ige_days,
                'ige_date_from': ige_date_from,
                'ige_date_to': ige_date_to,
                'lma': lma_days,
                'lma_date_from': lma_date_from,
                'lma_date_to': lma_date_to,
                'ibc_pension': ibc_pension,
                'ibc_salud': ibc_salud,
                'ibc_ccf': ibc_salud,  # CCF usa mismo IBC que salud
                'ibc_other_parafiscales': ibc_salud,  # SENA, ICBF usan mismo IBC
                'cotization_days': 30,  # Por defecto 30 días
                'pension_days': 30,
                'health_days': 30,
                'arl_days': 30,
                'solidarity_fund': solidarity_fund,
                'subsistence_fund': subsistence_fund,
                'cotizante_type': cotizante_type,
                'risk_class': risk_class,
                'afp_id': afp_id,
                'eps_id': eps_id,
                'arl_id': arl_id,
                'ccf_id': ccf_id,
            }
            
            lines_to_create.append(line_vals)
        
        # Crear líneas
        if lines_to_create:
            self.env['pila.export.line'].create(lines_to_create)
        
        # Actualizar estado
        self.state = 'preview'
        
        # Guardar errores y advertencias
        if errors:
            self.validation_errors = '\n'.join(errors)
        if warnings:
            self.validation_warnings = '\n'.join(warnings)
        
        # Mensaje de confirmación
        message = _('Previsualización generada: %d empleados procesados.') % len(lines_to_create)
        if errors:
            message += _(' %d errores encontrados.') % len(errors)
        if warnings:
            message += _(' %d advertencias.') % len(warnings)
        
        self.message_post(body=message)
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    # ==================== ACCIÓN: VALIDAR ====================
    
    def action_validate_data(self):
        """
        Ejecuta validaciones sobre las líneas antes de generar el archivo
        """
        self.ensure_one()
        
        if not self.line_ids:
            raise UserError(_('No hay líneas para validar. Ejecute primero "Previsualizar Datos".'))
        
        errors = []
        warnings = []
        
        for line in self.line_ids:
            # Validación: Tipo de documento permitido
            if line.document_type not in ['CC', 'CE', 'TI', 'NIT', 'RC', 'PA', 'PE']:
                errors.append(f'Línea {line.id}: Tipo de documento {line.document_type} no permitido')
            
            # Validación: Identificación no vacía
            if not line.identification_number:
                errors.append(f'Línea {line.id}: Número de identificación vacío')
            
            # Validación: Nombres y apellidos
            if not line.first_surname:
                warnings.append(f'Empleado {line.employee_id.name}: Falta primer apellido')
            
            if not line.first_name:
                warnings.append(f'Empleado {line.employee_id.name}: Falta primer nombre')
            
            # Validación: IBC mayor a 0
            if line.ibc_pension <= 0:
                errors.append(f'Empleado {line.employee_id.name}: IBC Pensión debe ser mayor a 0')
            
            if line.ibc_salud <= 0:
                errors.append(f'Empleado {line.employee_id.name}: IBC Salud debe ser mayor a 0')
        
        # Guardar resultados de validación
        self.validation_errors = '\n'.join(errors) if errors else ''
        self.validation_warnings = '\n'.join(warnings) if warnings else ''
        
        if errors:
            self.message_post(
                body=_('Validación completada con %d errores críticos. No se puede generar el archivo.') % len(errors),
                message_type='notification'
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Errores de Validación'),
                    'message': _('Se encontraron %d errores críticos. Revise el campo "Errores de Validación".') % len(errors),
                    'type': 'danger',
                    'sticky': True,
                }
            }
        else:
            self.state = 'validated'
            self.message_post(
                body=_('Validación exitosa. %d advertencias encontradas.') % len(warnings)
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Validación Exitosa'),
                    'message': _('Los datos están listos para generar el archivo. %d advertencias.') % len(warnings),
                    'type': 'success',
                }
            }
    
    # ==================== ACCIÓN: GENERAR ARCHIVO ====================
    
    def action_generate_file(self):
        """
        Genera el archivo XLSX con el formato PILA
        """
        self.ensure_one()
        
        if not xlsxwriter:
            raise UserError(_('La librería xlsxwriter no está instalada. Por favor, instálela usando: pip install xlsxwriter'))
        
        if not self.line_ids:
            raise UserError(_('No hay líneas para exportar. Debe ejecutar "Previsualizar Datos" primero.'))
        
        if self.validation_errors:
            raise UserError(_('Hay errores de validación. Debe corregirlos antes de generar el archivo.'))
        
        # Crear archivo XLSX en memoria
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Liquidaciones')
        
        # Definir formatos
        header_format = workbook.add_format({
            'bold': True,
            'font_color': 'darkblue',
            'bg_color': '#E0F0FF',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'text_wrap': True
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'left',
            'valign': 'vcenter'
        })
        
        # Formato especial para IDs (como texto para preservar ceros iniciales)
        text_format = workbook.add_format({
            'border': 1,
            'align': 'left',
            'valign': 'vcenter',
            'num_format': '@'  # Formato de texto
        })
        
        number_format = workbook.add_format({
            'border': 1,
            'align': 'right',
            'valign': 'vcenter',
            'num_format': '#,##0.00'
        })
        
        # Encabezados (campos principales PILA)
        headers = [
            'Tipo ID',
            'No. ID',
            'Primer Apellido',
            'Segundo Apellido',
            'Primer Nombre',
            'Segundo Nombre',
            'Tipo Cotizante',
            'Extranjero',
            'ING',
            'Fecha ING',
            'RET',
            'Fecha RET',
            'VSP',
            'SLN (Días)',
            'IGE (Días)',
            'LMA (Días)',
            'AFP',
            'Días Pensión',
            'IBC Pensión',
            'Tarifa Pensión %',
            'Cotización Pensión',
            'Fondo Solidaridad',
            'Fondo Subsistencia',
            'EPS',
            'Días Salud',
            'IBC Salud',
            'Tarifa Salud %',
            'Cotización Salud',
            'ARL',
            'Clase Riesgo',
            'Tarifa ARL %',
            'Cotización ARL',
            'CCF',
            'IBC CCF',
            'Tarifa CCF %',
            'Cotización CCF',
            'Tarifa SENA %',
            'Cotización SENA',
            'Tarifa ICBF %',
            'Cotización ICBF',
            'Exonerado Parafiscales',
        ]
        
        # Escribir encabezados
        for col, header in enumerate(headers):
            worksheet.write(0, col, header, header_format)
        
        # Ajustar anchos de columna
        worksheet.set_column(0, 0, 10)   # Tipo ID
        worksheet.set_column(1, 1, 18)   # No. ID
        worksheet.set_column(2, 5, 20)   # Nombres
        worksheet.set_column(6, 7, 12)   # Tipo cotizante, extranjero
        worksheet.set_column(8, 15, 10)  # Novedades
        worksheet.set_column(16, 40, 15) # Resto de campos
        
        # Escribir datos
        row = 1
        for line in self.line_ids:
            col = 0
            
            # Identificación
            worksheet.write(row, col, line.document_type or '', cell_format); col += 1
            worksheet.write(row, col, line.identification_number or '', text_format); col += 1
            worksheet.write(row, col, line.first_surname or '', cell_format); col += 1
            worksheet.write(row, col, line.second_surname or '', cell_format); col += 1
            worksheet.write(row, col, line.first_name or '', cell_format); col += 1
            worksheet.write(row, col, line.second_name or '', cell_format); col += 1
            worksheet.write(row, col, line.cotizante_type or '1', cell_format); col += 1
            worksheet.write(row, col, 'SI' if line.foreign_worker else 'NO', cell_format); col += 1
            
            # Novedades
            worksheet.write(row, col, line.ing or '', cell_format); col += 1
            worksheet.write(row, col, line.ing_date.strftime('%Y-%m-%d') if line.ing_date else '', cell_format); col += 1
            worksheet.write(row, col, line.ret or '', cell_format); col += 1
            worksheet.write(row, col, line.ret_date.strftime('%Y-%m-%d') if line.ret_date else '', cell_format); col += 1
            worksheet.write(row, col, line.vsp or '', cell_format); col += 1
            worksheet.write(row, col, line.sln or 0, cell_format); col += 1
            worksheet.write(row, col, line.ige or 0, cell_format); col += 1
            worksheet.write(row, col, line.lma or 0, cell_format); col += 1
            
            # Pensión
            worksheet.write(row, col, line.afp_code or '', cell_format); col += 1
            worksheet.write(row, col, line.pension_days, cell_format); col += 1
            worksheet.write(row, col, line.ibc_pension, number_format); col += 1
            worksheet.write(row, col, line.pension_rate, number_format); col += 1
            worksheet.write(row, col, line.pension_contribution, number_format); col += 1
            worksheet.write(row, col, line.solidarity_fund, number_format); col += 1
            worksheet.write(row, col, line.subsistence_fund, number_format); col += 1
            
            # Salud
            worksheet.write(row, col, line.eps_code or '', cell_format); col += 1
            worksheet.write(row, col, line.health_days, cell_format); col += 1
            worksheet.write(row, col, line.ibc_salud, number_format); col += 1
            worksheet.write(row, col, line.health_rate, number_format); col += 1
            worksheet.write(row, col, line.health_contribution, number_format); col += 1
            
            # ARL
            worksheet.write(row, col, line.arl_code or '', cell_format); col += 1
            worksheet.write(row, col, line.risk_class or '1', cell_format); col += 1
            worksheet.write(row, col, line.arl_rate, number_format); col += 1
            worksheet.write(row, col, line.arl_contribution, number_format); col += 1
            
            # Parafiscales
            worksheet.write(row, col, line.ccf_code or '', cell_format); col += 1
            worksheet.write(row, col, line.ibc_ccf, number_format); col += 1
            worksheet.write(row, col, line.ccf_rate, number_format); col += 1
            worksheet.write(row, col, line.ccf_contribution, number_format); col += 1
            worksheet.write(row, col, line.sena_rate, number_format); col += 1
            worksheet.write(row, col, line.sena_contribution, number_format); col += 1
            worksheet.write(row, col, line.icbf_rate, number_format); col += 1
            worksheet.write(row, col, line.icbf_contribution, number_format); col += 1
            worksheet.write(row, col, 'SI' if line.exonerated_parafiscales else 'NO', cell_format); col += 1
            
            row += 1
        
        # Cerrar y guardar workbook
        workbook.close()
        output.seek(0)
        file_data = base64.b64encode(output.read())
        output.close()
        
        # Generar nombre del archivo con extensión .xlsx
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        file_name = f'PILA_{self.period_year}_{self.period_month}_{self.company_id.name}_{timestamp}.xlsx'
        
        # Crear registro en historial
        record_vals = {
            'config_id': self.id,
            'name': file_name,
            'date_generated': fields.Datetime.now(),
            'user_id': self.env.user.id,
            'file_data': file_data,
            'file_name': file_name,
            'line_count': len(self.line_ids),
            'period': f'{self.period_month}/{self.period_year}',
        }
        
        record = self.env['pila.export.record'].create(record_vals)
        
        # Cambiar estado
        self.state = 'done'
        
        # Mensaje de confirmación
        self.message_post(
            body=_('Archivo PILA generado exitosamente: %s') % file_name
        )
        
        # Descargar archivo automáticamente
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/pila.export.record/{record.id}/file_data/{file_name}?download=true',
            'target': 'new',
        }
    
    # ==================== ACCIÓN: VOLVER A BORRADOR ====================
    
    def action_reset_to_draft(self):
        """Vuelve la configuración a estado borrador"""
        self.ensure_one()
        self.state = 'draft'
        self.line_ids.unlink()
        self.validation_errors = False
        self.validation_warnings = False
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

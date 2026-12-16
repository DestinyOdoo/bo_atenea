# -*- coding: utf-8 -*-
# models/pila_export_line.py

from odoo import models, fields, api


class PilaExportLine(models.Model):
    """
    Líneas de previsualización de datos PILA
    Representa un empleado/cotizante en el período seleccionado
    
    VERSIÓN AMPLIADA con campos críticos y principales
    """
    _name = 'pila.export.line'
    _description = 'Línea de Exportación PILA'
    _order = 'employee_id'
    
    # ==================== RELACIONES ====================
    
    config_id = fields.Many2one(
        'pila.export.config',
        string='Configuración',
        required=True,
        ondelete='cascade',
        index=True
    )
    
    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        index=True
    )
    
    contract_id = fields.Many2one(
        'hr.contract',
        string='Contrato',
        required=True
    )
    
    # ==================== IDENTIFICACIÓN ====================
    
    document_type = fields.Selection([
        ('CC', 'Cédula de Ciudadanía'),
        ('CE', 'Cédula de Extranjería'),
        ('TI', 'Tarjeta de Identidad'),
        ('NIT', 'NIT'),
        ('RC', 'Registro Civil'),
        ('PA', 'Pasaporte'),
        ('PE', 'Permiso Especial'),
    ], string='Tipo de Documento', required=True)
    
    identification_number = fields.Char(
        string='Número de Identificación',
        required=True,
        help='Número de identificación limpio (sin puntos ni espacios)'
    )
    
    # ==================== NOMBRES ====================
    
    first_surname = fields.Char(
        string='Primer Apellido',
        size=60,
        help='Primer apellido en mayúsculas sin tildes'
    )
    
    second_surname = fields.Char(
        string='Segundo Apellido',
        size=60,
        help='Segundo apellido en mayúsculas sin tildes'
    )
    
    first_name = fields.Char(
        string='Primer Nombre',
        size=60,
        help='Primer nombre en mayúsculas sin tildes'
    )
    
    second_name = fields.Char(
        string='Segundo Nombre',
        size=60,
        help='Segundo nombre en mayúsculas sin tildes'
    )
    
    # ==================== UBICACIÓN GEOGRÁFICA ====================
    
    department_code = fields.Char(
        string='Código Departamento (DANE)',
        size=2,
        help='Código DANE del departamento'
    )
    
    city_code = fields.Char(
        string='Código Ciudad (DANE)',
        size=3,
        help='Código DANE de la ciudad/municipio'
    )
    
    # ==================== TIPO DE COTIZANTE ====================
    
    cotizante_type = fields.Selection([
        ('1', '1 - Dependiente'),
        ('2', '2 - Independiente'),
        ('3', '3 - Voluntario'),
        ('12', '12 - Pensionado Activo'),
        ('19', '19 - Aprendiz SENA'),
        ('22', '22 - Profesor Hora Cátedra'),
        ('23', '23 - Trabajador del Servicio Doméstico'),
        ('31', '31 - Pre-pensionado'),
        ('51', '51 - Estudiante Afiliado SISSBEN'),
    ], string='Tipo de Cotizante', default='1')
    
    foreign_worker = fields.Boolean(
        string='Extranjero',
        default=False,
        help='Marcar si el trabajador es extranjero no residente'
    )
    
    #====================INFORMACIÓN SALARIAL ====================
    
    basic_salary = fields.Float(
        string='Salario Básico',
        digits='Payroll',
        help='Salario mensual básico del trabajador'
    )
    
    is_integral_salary = fields.Boolean(
        string='Salario Integral',
        default=False
    )
    
    variable_salary = fields.Float(
        string='Salario Variable',
        digits='Payroll',
        help='Comisiones, bonos variables, etc.'
    )
    
    # ==================== NOVEDADES DEL MES ====================
    
    ing = fields.Char(
        string='ING (Ingreso)',
        size=1,
        help='X si el empleado ingresó en el período'
    )
    
    ing_date = fields.Date(
        string='Fecha Ingreso'
    )
    
    ret = fields.Char(
        string='RET (Retiro)',
        size=1,
        help='X si el empleado se retiró en el período'
    )
    
    ret_date = fields.Date(
        string='Fecha Retiro'
    )
    
    vsp = fields.Char(
        string='VSP (Variación Salario Permanente)',
        size=1,
        help='X si hubo variación permanente de salario'
    )
    
    vsp_date = fields.Date(
        string='Fecha VSP'
    )
    
    sln = fields.Integer(
        string='SLN (Suspensión Licencia No Remunerada)',
        default=0,
        help='Días de licencia no remunerada'
    )
    
    sln_date_from = fields.Date(
        string='SLN Fecha Inicio'
    )
    
    sln_date_to = fields.Date(
        string='SLN Fecha Fin'
    )
    
    ige = fields.Integer(
        string='IGE (Incapacidad General)',
        default=0,
        help='Días de incapacidad general'
    )
    
    ige_date_from = fields.Date(
        string='IGE Fecha Inicio'
    )
    
    ige_date_to = fields.Date(
        string='IGE Fecha Fin'
    )
    
    lma = fields.Integer(
        string='LMA (Licencia Maternidad)',
        default=0,
        help='Días de licencia de maternidad'
    )
    
    lma_date_from = fields.Date(
        string='LMA Fecha Inicio'
    )
    
    lma_date_to = fields.Date(
        string='LMA Fecha Fin'
    )
    
    # ==================== PENSIÓN (AFP) ====================
    
    afp_id = fields.Many2one(
        'pila.afp',
        string='AFP',
        help='Administradora de Fondos de Pensiones'
    )
    
    afp_code = fields.Char(
        related='afp_id.code',
        string='Código AFP',
        store=True
    )
    
    pension_days = fields.Integer(
        string='Días Cotizados Pensión',
        default=30,
        help='Número de días cotizados para pensión'
    )
    
    ibc_pension = fields.Float(
        string='IBC Pensión',
        digits='Payroll',
        help='Ingreso Base de Cotización para Pensión'
    )
    
    pension_rate = fields.Float(
        string='Tarifa (%) Pensión',
        digits=(5, 2),
        default=16.0,
        help='Porcentaje de cotización a pensión (típicamente 16%)'
    )
    
    pension_contribution = fields.Float(
        string='Cotización Pensión',
        digits='Payroll',
        compute='_compute_pension_contribution',
        store=True,
        help='IBC Pensión * Tarifa'
    )
    
    voluntary_contribution = fields.Float(
        string='Aporte Voluntario Afiliado',
        digits='Payroll',
        default=0.0,
        help='Aporte voluntario adicional a pensión'
    )
    
    solidarity_fund = fields.Float(
        string='Fondo de Solidaridad',
        digits='Payroll',
        default=0.0,
        help='Aporte a Fondo de Solidaridad Pensional (si IBC > 4 SMMLV)'
    )
    
    subsistence_fund = fields.Float(
        string='Fondo Subsistencia',
        digits='Payroll',
        default=0.0,
        help='Aporte a Fondo de Subsistencia (si IBC > 16 SMMLV)'
    )
    
    # ==================== SALUD (EPS) ====================
    
    eps_id = fields.Many2one(
        'pila.eps',
        string='EPS',
        help='Entidad Promotora de Salud'
    )
    
    eps_code = fields.Char(
        related='eps_id.code',
        string='Código EPS',
        store=True
    )
    
    health_days = fields.Integer(
        string='Días Cotizados Salud',
        default=30,
        help='Número de días cotizados para salud'
    )
    
    ibc_salud = fields.Float(
        string='IBC Salud',
        digits='Payroll',
        help='Ingreso Base de Cotización para Salud'
    )
    
    health_rate = fields.Float(
        string='Tarifa (%) Salud',
        digits=(5, 2),
        default=12.5,
        help='Porcentaje de cotización a salud (típicamente 12.5%)'
    )
    
    health_contribution = fields.Float(
        string='Cotización Salud',
        digits='Payroll',
        compute='_compute_health_contribution',
        store=True,
        help='IBC Salud * Tarifa'
    )
    
    upc_additional = fields.Float(
        string='Valor UPC Adicional',
        digits='Payroll',
        default=0.0,
        help='UPC Adicional para beneficiarios'
    )
    
    ige_authorization = fields.Char(
        string='N° Autorización Incapacidad',
        size=20,
        help='Número de autorización de la incapacidad general'
    )
    
    ige_value = fields.Float(
        string='Valor Incapacidad',
        digits='Payroll',
        default=0.0
    )
    
    lma_authorization = fields.Char(
        string='N° Autorización Lic. Maternidad',
        size=20,
        help='Número de autorización de la licencia de maternidad'
    )
    
    lma_value = fields.Float(
        string='Valor Lic. Maternidad',
        digits='Payroll',
        default=0.0
    )
    
    # ==================== RIESGOS LABORALES (ARL) ====================
    
    arl_id = fields.Many2one(
        'pila.arl',
        string='ARL',
        help='Administradora de Riesgos Laborales'
    )
    
    arl_code = fields.Char(
        related='arl_id.code',
        string='Código ARL',
        store=True
    )
    
    risk_class = fields.Selection([
        ('1', 'Clase I - Riesgo Mínimo'),
        ('2', 'Clase II - Riesgo Bajo'),
        ('3', 'Clase III - Riesgo Medio'),
        ('4', 'Clase IV - Riesgo Alto'),
        ('5', 'Clase V - Riesgo Máximo'),
    ], string='Clase de Riesgo', default='1')
    
    arl_rate = fields.Float(
        string='Tarifa (%) ARL',
        digits=(5, 3),
        default=0.522,
        help='Tarifa de ARL según clase de riesgo (0.522% a 6.96%)'
    )
    
    arl_days = fields.Integer(
        string='Días Cotizados ARL',
        default=30
    )
    
    arl_contribution = fields.Float(
        string='Cotización ARL',
        digits='Payroll',
        compute='_compute_arl_contribution',
        store=True,
        help='IBC * Tarifa ARL'
    )
    
    work_center = fields.Char(
        string='Centro de Trabajo',
        size=100,
        help='Nombre del centro de trabajo'
    )
    
    # ==================== PARAFISCALES ====================
    
    ccf_id = fields.Many2one(
        'pila.ccf',
        string='CCF',
        help='Caja de Compensación Familiar'
    )
    
    ccf_code = fields.Char(
        related='ccf_id.code',
        string='Código CCF',
        store=True
    )
    
    ibc_ccf = fields.Float(
        string='IBC CCF',
        digits='Payroll',
        help='Ingreso Base para CCF (normalmente = IBC Salud)'
    )
    
    ccf_rate = fields.Float(
        string='Tarifa (%) CCF',
        digits=(5, 2),
        default=4.0,
        help='Tarifa de CCF (típicamente 4%)'
    )
    
    ccf_contribution = fields.Float(
        string='Aporte CCF',
        digits='Payroll',
        compute='_compute_ccf_contribution',
        store=True
    )
    
    ibc_other_parafiscales = fields.Float(
        string='IBC Otros Parafiscales',
        digits='Payroll',
        help='Base para SENA, ICBF, etc.'
    )
    
    sena_rate = fields.Float(
        string='Tarifa (%) SENA',
        digits=(5, 2),
        default=2.0
    )
    
    sena_contribution = fields.Float(
        string='Aporte SENA',
        digits='Payroll',
        compute='_compute_sena_contribution',
        store=True
    )
    
    icbf_rate = fields.Float(
        string='Tarifa (%) ICBF',
        digits=(5, 2),
        default=3.0
    )
    
    icbf_contribution = fields.Float(
        string='Aporte ICBF',
        digits='Payroll',
        compute='_compute_icbf_contribution',
        store=True
    )
    
    exonerated_parafiscales = fields.Boolean(
        string='Exonerado Parafiscales',
        default=False,
        help='Exonerado según Ley 1607 (empresas <50 empleados)'
    )
    
    # ==================== DÍAS COTIZADOS ====================
    
    cotization_days = fields.Integer(
        string='Días Cotizados',
        default=30,
        help='Número de días cotizados en el período (usado como principal)'
    )
    
    # ==================== INFORMACIÓN ADICIONAL ====================
    
    notes = fields.Text(
        string='Notas'
    )
    
    # ==================== MÉTODOS COMPUTE ====================
    
    @api.depends('ibc_pension', 'pension_rate')
    def _compute_pension_contribution(self):
        """Calcula la cotización a pensión"""
        for line in self:
            line.pension_contribution = (line.ibc_pension * line.pension_rate / 100)
    
    @api.depends('ibc_salud', 'health_rate')
    def _compute_health_contribution(self):
        """Calcula la cotización a salud"""
        for line in self:
            line.health_contribution = (line.ibc_salud * line.health_rate / 100)
    
    @api.depends('ibc_salud', 'arl_rate')
    def _compute_arl_contribution(self):
        """Calcula la cotización a ARL"""
        for line in self:
            # ARL usa el mismo IBC que salud
            line.arl_contribution = (line.ibc_salud * line.arl_rate / 100)
    
    @api.depends('ibc_ccf', 'ccf_rate')
    def _compute_ccf_contribution(self):
        """Calcula el aporte a CCF"""
        for line in self:
            if not line.exonerated_parafiscales:
                line.ccf_contribution = (line.ibc_ccf * line.ccf_rate / 100)
            else:
                line.ccf_contribution = 0.0
    
    @api.depends('ibc_other_parafiscales', 'sena_rate')
    def _compute_sena_contribution(self):
        """Calcula el aporte a SENA"""
        for line in self:
            if not line.exonerated_parafiscales:
                line.sena_contribution = (line.ibc_other_parafiscales * line.sena_rate / 100)
            else:
                line.sena_contribution = 0.0
    
    @api.depends('ibc_other_parafiscales', 'icbf_rate')
    def _compute_icbf_contribution(self):
        """Calcula el aporte a ICBF"""
        for line in self:
            if not line.exonerated_parafiscales:
                line.icbf_contribution = (line.ibc_other_parafiscales * line.icbf_rate / 100)
            else:
                line.icbf_contribution = 0.0
    
    # ==================== MÉTODOS ====================
    
    def name_get(self):
        """Retorna el nombre del empleado para la visualización"""
        result = []
        for record in self:
            name = f'{record.employee_id.name} - {record.identification_number}'
            result.append((record.id, name))
        return result

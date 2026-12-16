#-*- coding: utf-8 -*-
from odoo import models, fields, api


class PayrollBankExportLine(models.Model):
    _name = 'payroll.bank.export.line'
    _description = 'Líneas de Previsualización de Pagos'
    _order = 'beneficiary_name'
    
    config_id = fields.Many2one(
        'payroll.bank.export.config',
        string='Configuración',
        required=True,
        ondelete='cascade',
        index=True
    )
    
    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        readonly=True
    )
    
    # Campos que se exportarán al Excel
    source_account = fields.Char(
        string='Cuenta de Origen',
        compute='_compute_source_account',
        store=True
    )

    
    identification = fields.Char(
        string='Id Destino',
        required=True,
        readonly=True
    )
    
    beneficiary_name = fields.Char(
        string='Beneficiario',
        required=True,
        readonly=True
    )
    
    account_type = fields.Char(
        string='Tipo De cuenta',
        required=True,
        readonly=True,
        help='CH = Cuenta de Ahorros'
    )
    
    account_number = fields.Char(
        string='Cuenta Destino',
        required=True,
        readonly=True
    )
    
    bank_code = fields.Char(
        string='Código de entidad',
        required=True,
        readonly=True
    )
    
    amount = fields.Float(
        string='Valor',
        required=True,
        readonly=True,
        digits='Payroll'
    )
    
    concept = fields.Char(
        string='Concepto',
        default='Nomina',
        readonly=True
    )
    
    email = fields.Char(
        string='Correo',
        readonly=True
    )
    
    @api.depends('config_id.bank_account_id')
    def _compute_source_account(self):
        for record in self:
            if record.config_id.bank_account_id:
                record.source_account = record.config_id.bank_account_id.acc_number
            else:
                record.source_account = ''
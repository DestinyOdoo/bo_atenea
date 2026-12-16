# models/payroll_bank_export_record.py
# -*- coding: utf-8 -*-

from odoo import models, fields, api

class PayrollBankExportRecord(models.Model):
    _name = 'payroll.bank.export.record'
    _description = 'Historial de Archivos de Pago Generados'
    _order = 'date_generated desc'
    
    config_id = fields.Many2one(
        'payroll.bank.export.config',
        string='Configuración',
        required=True,
        ondelete='cascade',
        index=True
    )
    
    name = fields.Char(
        string='Nombre del Archivo',
        required=True,
        readonly=True
    )
    
    date_generated = fields.Datetime(
        string='Fecha de Generación',
        required=True,
        readonly=True,
        default=fields.Datetime.now
    )
    
    user_id = fields.Many2one(
        'res.users',
        string='Generado por',
        required=True,
        readonly=True,
        default=lambda self: self.env.user
    )
    
    file_data = fields.Binary(
        string='Archivo',
        required=True,
        readonly=True,
        attachment=True
    )
    
    file_name = fields.Char(
        string='Nombre',
        readonly=True
    )
    
    line_count = fields.Integer(
        string='Cantidad de Líneas',
        readonly=True
    )
    
    total_amount = fields.Float(
        string='Monto Total',
        readonly=True,
        digits='Payroll'
    )
    
    def action_download_file(self):
        """
        Acción para descargar el archivo generado
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/payroll.bank.export.record/{self.id}/file_data/{self.file_name}?download=true',
            'target': 'self',
        }
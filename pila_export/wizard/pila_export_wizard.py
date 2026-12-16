# -*- coding: utf-8 -*-
# wizard/pila_export_wizard.py

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PilaExportWizard(models.TransientModel):
    """
    Wizard para iniciar el proceso de exportación PILA
    Facilita la creación rápida de una nueva configuración
    """
    _name = 'pila.export.wizard'
    _description = 'Wizard de Exportación PILA'
    
    # ==================== CAMPOS ====================
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        required=True,
        default=lambda self: self.env.company
    )
    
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
    ], string='Mes', required=True, default=lambda self: fields.Date.today().strftime('%m'))
    
    period_year = fields.Char(
        string='Año',
        required=True,
        size=4,
        default=lambda self: fields.Date.today().strftime('%Y')
    )
    
    # ==================== ACCIÓN: CREAR EXPORTACIÓN ====================
    
    def action_create_export(self):
        """
        Crea una nueva configuración de exportación PILA
        """
        self.ensure_one()
        
        # Validar que no exista una configuración activa para el mismo período
        existing = self.env['pila.export.config'].search([
            ('company_id', '=', self.company_id.id),
            ('period_month', '=', self.period_month),
            ('period_year', '=', self.period_year),
            ('state', 'in', ['draft', 'preview', 'validated'])
        ])
        
        if existing:
            # Si existe, abrir la configuración existente
            return {
                'type': 'ir.actions.act_window',
                'name': _('Exportación PILA'),
                'res_model': 'pila.export.config',
                'res_id': existing[0].id,
                'view_mode': 'form',
                'target': 'current',
            }
        
        # Crear nueva configuración
        config = self.env['pila.export.config'].create({
            'company_id': self.company_id.id,
            'period_month': self.period_month,
            'period_year': self.period_year,
        })
        
        # Abrir la configuración creada
        return {
            'type': 'ir.actions.act_window',
            'name': _('Exportación PILA'),
            'res_model': 'pila.export.config',
            'res_id': config.id,
            'view_mode': 'form',
            'target': 'current',
        }

# -*- coding: utf-8 -*-
# models/pila_smmlv_config.py

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PilaSMMLVConfig(models.Model):
    """
    Configuración del Salario Mínimo Mensual Legal Vigente por año
    """
    _name = 'pila.smmlv.config'
    _description = 'Configuración SMMLV'
    _order = 'year desc'
    
    year = fields.Char(
        string='Año',
        required=True,
        size=4,
        help='Año de vigencia del SMMLV'
    )
    
    amount = fields.Float(
        string='Valor SMMLV',
        required=True,
        digits='Payroll',
        help='Valor del Salario Mínimo Mensual Legal Vigente'
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )
    
    active = fields.Boolean(
        string='Activo',
        default=True
    )
    
    @api.constrains('year')
    def _check_year(self):
        """Valida que el año sea válido"""
        for record in self:  
            try:
                year = int(record.year)
                if year < 2000 or year > 2100:
                    raise ValidationError(_('El año debe estar entre 2000 y 2100'))
            except ValueError:
                raise ValidationError(_('El año debe ser un número válido'))
    
    @api.constrains('amount')
    def _check_amount(self):
        """Valida que el monto sea mayor a cero"""
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('El valor del SMMLV debe ser mayor a cero'))
    
    _sql_constraints = [
        ('year_company_unique', 'unique(year, company_id)', 'Ya existe una configuración de SMMLV para este año y compañía')
    ]
    
    def name_get(self):
        """Retorna el nombre para la visualización"""
        result = []
        for record in self:
            name = f'{record.year} - ${record.amount:,.0f}'
            result.append((record.id, name))
        return result

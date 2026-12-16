# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ResBank(models.Model):
    _inherit = 'res.bank'
    
    bank_code = fields.Char(
        string='Código Bancario',
        size=10,
        help='Código de la entidad bancaria para archivos ACH/Pagos electrónicos'
    )
    
    @api.constrains('bank_code')
    def _check_bank_code_unique(self):
        for record in self:
            if record.bank_code:
                existing = self.search([
                    ('id', '!=', record.id),
                    ('bank_code', '=', record.bank_code)
                ])
                if existing:
                    raise ValidationError(
                        _('El código bancario "%s" ya está siendo utilizado por el banco "%s".') 
                        % (record.bank_code, existing[0].name)
                    )
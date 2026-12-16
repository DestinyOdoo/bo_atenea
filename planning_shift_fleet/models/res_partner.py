from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'
    
    driver = fields.Boolean(string='Driver')

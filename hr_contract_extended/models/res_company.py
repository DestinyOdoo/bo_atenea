from odoo import models, fields


class ResCompany(models.Model):
    _inherit = 'res.company'

    legal_representative_id = fields.Many2one('hr.employee', 'Representative')

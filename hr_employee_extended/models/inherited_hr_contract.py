
from odoo import models, fields


class HrContract(models.Model):

    _inherit = "hr.contract"

    reference_arl_id = fields.Many2one('hr.arl')
    type_flex_id = fields.Many2one('hr.cotract.type')

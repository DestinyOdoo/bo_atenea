

from odoo import fields, models


class HrContract(models.Model):
    """Hr Contract."""

    _inherit = 'hr.contract'

    recruitment_reason_id = fields.Many2one(
        'recruitment.reason',
        'Recruitment Reasons', copy=False)

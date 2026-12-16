
from odoo import fields, models


class ResConfigSettings(models.TransientModel):

    _inherit = 'res.config.settings'

    module_i10n_payroll_co = fields.Boolean(
        string="Allow Payroll Localization Colombia")

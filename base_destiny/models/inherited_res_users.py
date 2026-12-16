from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    is_bp = fields.Boolean('BP', tracking=True)
    is_daf = fields.Boolean('DAF', tracking=True)
    is_adaf = fields.Boolean('ADAF', tracking=True)
    is_vp = fields.Boolean('VP', tracking=True)

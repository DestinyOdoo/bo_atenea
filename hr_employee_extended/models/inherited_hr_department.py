
from odoo import fields, models


class HrDepartment(models.Model):
    """Overwrite the Hr Department."""

    _inherit = "hr.department"

    description = fields.Text()


from odoo import fields, models


class HRCompetitionLevelLanguage(models.Model):
    """This Class is used to define fields
    and methods for HR Competition Level Language."""

    _name = "hr.competition.level.language"
    _description = "HR Competition Level Language"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean("Active", default=True)

from odoo import fields, models


class HRCompetitionLanguage(models.Model):
    """This Class is used to define fields
    and methods for HR Competition Language."""

    _name = "hr.competition.language"
    _description = "HR Competition Language"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)

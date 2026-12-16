
from odoo import fields, models


class NoveltyStudies(models.Model):
    """Novelty Studies."""

    _name = 'novelty.studies'
    _description = 'Novelty Studies'

    hr_novelty_id = fields.Many2one('hr.novelty')
    name = fields.Char()
    level = fields.Float()


from odoo import fields, models


class LanguageLevelDetails(models.Model):
    _name = "language.level.details"
    _description = 'Language Level Details'

    language_id = fields.Many2one('hr.language', 'Language')
    level_id = fields.Many2one(
        'hr.competition.level.language', 'Competition Level Language')
    novelty_id = fields.Many2one('hr.novelty', 'Novelty')

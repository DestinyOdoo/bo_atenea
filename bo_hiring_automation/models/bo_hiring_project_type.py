# -*- coding: utf-8 -*-

from odoo import fields, models


class BoHiringProjectType(models.Model):
    _name = 'bo.hiring.project.type'
    _description = 'Hiring Project Type'
    _order = 'sequence, name, id'

    name = fields.Char(string='Name', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    description = fields.Text(string='Description', translate=True)

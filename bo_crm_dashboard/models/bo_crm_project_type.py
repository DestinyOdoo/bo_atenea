# -*- coding: utf-8 -*-

from odoo import fields, models


class BoCrmProjectType(models.Model):
    _name = "bo.crm.project.type"
    _description = "Commercial Project Type"
    _order = "sequence, name, id"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", default=10)
    active = fields.Boolean(string="Active", default=True)
    color = fields.Integer(string="Color")

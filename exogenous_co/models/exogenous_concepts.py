# -*- coding: utf-8 -*-
import re
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ExogenousConcepts(models.Model):
    _name = "exogenous.concepts"
    _description = 'Exogenous Concepts'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char("Code", required=True, tracking=True)
    # item = fields.Integer("Item", required=True, copy=False, tracking=True)
    concept = fields.Char("Name", required=True, copy=False, tracking=True)
    format_id = fields.Many2one("exogenous.formats", string="Format", required=True)
    sub_concept_ids = fields.One2many("exogenous.sub.concepts", 'concept_id', domain="[('concept_id', '=' , id)]",
                                      string="Subconcepts", copy=False,
                                      tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not 'name' in vals:
                vals.update({'name': ''})
            restrict_version = self.env['exogenous.concepts'].search(
                [('name', '=', vals['name'])])

            for rec in restrict_version:
                if vals['name'] == rec.name and vals['format_id'] == rec.format_id.id:
                    raise UserError(_('You are trying to create a Concept with an existing code %s in format %s') % (
                        rec.name, rec.format_id.name))

        return super(ExogenousConcepts, self).create(vals_list)

    def write(self, vals):
        res = super(ExogenousConcepts, self).write(vals)
        for record in self:
            format_affected = self.env['exogenous.concepts'].search([('id', '!=', record.id)])
            for rec in format_affected:
                if record.name == rec.name and record.format_id.id == rec.format_id.id:
                    raise UserError(_('You are trying to create a concept with an existing code %s in format %s') % (
                        rec.name, rec.format_id.name))

        return res

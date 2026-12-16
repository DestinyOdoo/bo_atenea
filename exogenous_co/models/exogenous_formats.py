# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ExogenousFormats(models.Model):
    _name = "exogenous.formats"
    _description = 'Exogenous formats'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char("Code", required=True, copy=False, tracking=True)
    format = fields.Char("Name", required=True, copy=False, tracking=True)
    # version_id = fields.Many2one("exogenous.versions", string="Versión", copy=False, tracking=True, )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            restrict_version = self.env['exogenous.formats'].search(
                [('name', '=', vals['name'])])
            if not 'name' in vals:
                vals.update({'name': ''})
            for rec in restrict_version:
                if vals['name'] == rec.name:
                    raise UserError(_('You are trying to create a Format with an existing code %s') % (
                        rec.name))

        return super(ExogenousFormats, self).create(vals_list)

    def write(self, vals):
        res = super(ExogenousFormats, self).write(vals)
        for record in self:
            format_affected = self.env['exogenous.formats'].search([('id', '!=', record.id)])
            for rec in format_affected:
                if record.name == rec.name:
                    raise UserError(_('You are trying to create a Format with an existing code %s') % (
                        rec.name))

        return res
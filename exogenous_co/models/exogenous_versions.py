# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ExogenousVersions(models.Model):
    _name = "exogenous.versions"
    _description = 'Exogenous version control'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char("Code", required=True, tracking=True, copy=False)
    version = fields.Char("Year", required=True, tracking=True)
    compatible_format_id = fields.Many2one('exogenous.formats', string="Format", tracking=True, required=True)
    denomination_ids = fields.One2many('configuration.report.generator', 'configuration_id',
                                       string="Denomination", copy=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            restrict_version = self.env['exogenous.versions'].search(
                [('compatible_format_id', '=', vals['compatible_format_id'])])
            if not 'name' in vals:
                vals.update({'name': ''})
            for rec in restrict_version:
                if vals['name'] == rec.name:
                    raise UserError(_('You are trying to create an already used version in the format %s - %s') % (
                        rec.compatible_format_id.display_name, rec.compatible_format_id.format))

        return super(ExogenousVersions, self).create(vals_list)

    def write(self, vals):
        res = super(ExogenousVersions, self).write(vals)
        for record in self:
            format_affected = self.env['exogenous.versions'].search([('id', '!=', record.id)])
            for rec in format_affected:
                if record.name == rec.name and record.compatible_format_id.id == rec.compatible_format_id.id:
                    raise UserError(_('You are trying to create an already used version in the format %s - %s') % (
                        rec.compatible_format_id.display_name, rec.compatible_format_id.format))

        return res


class ConfigurationReportGenerator(models.Model):
    _name = 'configuration.report.generator'
    _description = 'Configuration report generator'

    configuration_id = fields.Many2one('exogenous.versions')
    sequence = fields.Integer(help="Gives the sequence order when displaying a list of Lines fields SQL.")
    name = fields.Char(string="Name")
    code_sql = fields.Many2one('consult.sql.configuration.code', string="Code SQL")
    concept_ids = fields.Many2many('exogenous.concepts', string="Concept")
    subconcept_ids = fields.Many2many('exogenous.sub.concepts', string="Subconcept",
                                      domain="[('concept_id', '=', concept_ids)]")
    type_search = fields.Selection(selection=[('clt', 'Consult'),
                                              ('cpt', 'Concept')], string="Type of search")

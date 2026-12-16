# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ExogenousSubConcepts(models.Model):
    _name = "exogenous.sub.concepts"
    _description = 'Exogenous Sub Concepts'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    concept_id = fields.Many2one("exogenous.concepts", string="Concept", tracking=True, required=True)

    name = fields.Char("Code", required=True, copy=True, tracking=True)
    account_ids = fields.Many2many('account.account', string="Accounts", copy=True, tracking=True, required=True)
    sub_concept = fields.Char("Name", copy=True, tracking=True, required=True)
    nature_account = fields.Selection([('debit', 'Debit'), ('credit', 'Credit'), ('balance', 'Balance')],
                                      string="Nature", required=True, default="balance", copy=True,
                                      tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not 'name' in vals:
                vals.update({'name': ''})
            restrict_version = self.env['exogenous.sub.concepts'].search(
                [('name', '=', vals['name'])])

            for rec in restrict_version:
                if vals['name'] == rec.name and vals['concept_id'] == rec.concept_id.id:
                    raise UserError(_('You are trying to create a Subconcept with an existing code %s in concept %s') % (
                        rec.name, rec.concept_id.name))

        return super(ExogenousSubConcepts, self).create(vals_list)

    def write(self, vals):
        res = super(ExogenousSubConcepts, self).write(vals)
        for record in self:
            format_affected = self.env['exogenous.sub.concepts'].search([('id', '!=', record.id)])
            for rec in format_affected:
                if record.name == rec.name and record.concept_id.id == rec.concept_id.id:
                    raise UserError(_('You are trying to create a Subconcept with an existing code %s in concept %s') % (
                        rec.name, rec.concept_id.name))

        return res

# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ConsultSqlConfigurationCode(models.Model):
    _name = 'consult.sql.configuration.code'
    _description = 'Consult the sql configuration code'

    name = fields.Char(string="Name")
    fields_ids = fields.One2many('fields.sql.consult', 'relation_id', string='States', copy=True)


class FieldsSqlConsult(models.Model):
    _name = 'fields.sql.consult'
    _description = 'Fields to consult on sql'

    # upgrade v17 - do not have the same name in two fields
    relation_id = fields.Many2one('consult.sql.configuration.code', string="Relation id")
    sequence = fields.Integer(help="Gives the sequence order when displaying a list of Lines fields SQL.")
    name = fields.Char(related="field_id.name", store=True, string="Name")
    model = fields.Char(related="field_id.model", store=True, string="Model")
    relation = fields.Char(related="field_id.relation", store=True, string="Relation")
    field_id = fields.Many2one("ir.model.fields", string="Field", required=True, ondelete='cascade')

    relation_field_id = fields.Many2one("ir.model.fields", related="field_id.related_field_id")

    @api.onchange('field_id')
    def relations(self):

        fields = [i for i in self.relation_id.fields_ids]
        domains = []

        for i in range(len(fields)):
            current_field = fields[i]
            if current_field.sequence == 0:
                domain = [
                    ('model_id.model', '=', 'res.partner'),
                    ('store', '=', True),
                    ('compute', '=', False),
                    ('related', '=', False)
                ]
                domains.append(('field_id', domain))
                continue
            if i < len(fields):
                relation = fields[i - 1].relation
                domain = [
                    ('model_id.model', '=', relation),
                    ('store', '=', True),
                    ('compute', '=', False),
                    ('related', '=', False)
                ]

                domains.append(('field_id', domain))

        return {'domain': dict(domains)}

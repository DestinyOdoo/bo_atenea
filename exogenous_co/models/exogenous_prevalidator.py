# -*- coding: utf-8 -*-
import base64

from odoo import models, fields, api, _
import pandas as pd
from odoo.exceptions import UserError


class ExogenousCoPrincipal(models.Model):
    _name = 'exogenous.co.principal'
    _description = 'Exogenous Co Principal'

    name = fields.Char(string='Name')
    user_id = fields.Many2one(comodel_name='res.users', string="User", readonly=True)
    date_report = fields.Date(string='Creation Date', readonly=True)
    company_id = fields.Char(string="Company", readonly=True)
    format_id = fields.Many2one("exogenous.formats", string="Format", readonly=True)
    version_id = fields.Many2one("exogenous.versions", string="Version", readonly=True)
    concept_ids = fields.Many2many("exogenous.concepts", string="Concepts", readonly=True)
    prevalidator_lines_count = fields.Integer(compute='_compute_prevalidator_lines_count')
    exogenous_co_principal_id = fields.Many2one('exogenous.principal', string='Provision ID')
    line_co_ids = fields.One2many('exogenous.co.line', 'exogenous_co_line_id', string="Line's")

    # upgrade v17 - unlink methods are changed to a proper method and the ondelete api is added.
    @api.ondelete(at_uninstall=True)
    def prevent_delete_prevalidator_history(self):
        raise UserError(_("Not is possible delete prevalidator history"))

    def action_open_lines_prevalidator(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'exogenous.co.line',
            'view_mode': 'tree',
            'domain': [['id', 'in', self.line_co_ids.ids]],
            'name': 'Exogenous Co Line',
        }

    def _compute_prevalidator_lines_count(self):
        for record in self:
            record.prevalidator_lines_count = len(record.line_co_ids)

    def generator(self):
        file_name = 'GENERATOR - PREVALIDATOR V' + self.name + ' - (' + ' F.' + self.format_id.name + ').xlsx'
        name_columnas = []
        row = []
        rel = []
        acc_id = []
        nc = []

        for record in self:
            table = record.version_id.denomination_ids
            [name_columnas.append(line.name) for line in table]

            rvc = record.concept_ids

            for x in rvc:

                accounts = x.sub_concept_ids.account_ids.mapped('id')
                partners = record.line_co_ids.filtered(lambda l: l.account_id.id in accounts).partner_id.mapped('id')
                concept = x.name

                contains_information = record.line_co_ids.filtered(lambda l: l.account_id.id in accounts)
                if not accounts or not contains_information:
                    continue

                for line in table:
                    if line.type_search == 'clt':
                        l_fi = line.code_sql.fields_ids
                        field, relation = l_fi[-1].name, l_fi[-1].model.replace('.', '_')
                        search = f"{relation}.{field}"
                        rel.append(search)
                    elif line.type_search == 'cpt':
                        acc_id.append(
                            line.subconcept_ids.filtered(lambda l: l.concept_id.id == x.id).account_ids.mapped('id'))
                        nc.append(line.subconcept_ids.filtered(lambda l: l.concept_id.id == x.id).nature_account)

                query = (f""" SELECT res_partner.id, {(concept)}, {", ".join(rel)}
                                FROM res_partner
                                JOIN res_partner_document_type ON res_partner.document_type_id = res_partner_document_type.id
                                JOIN res_country_state ON res_partner.state_id = res_country_state.id
                                JOIN res_city ON res_partner.city_id = res_city.id
                                JOIN res_country ON res_partner.country_id = res_country.id
                                LEFT JOIN res_company ON res_partner.company_id = res_company.id
                                     WHERE res_partner.id in %s
                    """)
                params = (tuple(partners),)
                self.env.cr.execute(query, params)
                lines = self._cr.fetchall()

                new_line = [None] * len(lines[0])
                new_line[1] = lines[0][1]
                new_line = tuple(new_line)
                lines.insert(0, new_line)

                for line in lines:
                    updated_line = line
                    for y in range(len(acc_id)):
                        account_search = acc_id[y]
                        nature = nc[y]
                        if account_search:
                            if line[0]:
                                balance_result = sum(record.line_co_ids.filtered(
                                    lambda l: l.account_id.id in account_search and l.cancel_item and l.partner_id.id ==
                                              line[0]).mapped(nature))
                                balance = balance_result if balance_result else 0
                            else:
                                balance_result = sum(record.line_co_ids.filtered(lambda
                                                                                     l: l.account_id.id in account_search and l.cancel_item and not l.partner_id).mapped(
                                    nature))
                                balance = balance_result if balance_result else 0
                        else:
                            balance = 0
                        updated_line += (balance,)

                    updated_line = tuple(updated_line[1:])
                    row.append(updated_line)

                rel = []
                acc_id = []
                nc = []

        income_df = pd.DataFrame(row, columns=name_columnas)

        with pd.ExcelWriter(file_name) as writer:
            income_df.to_excel(writer, index=False, index_label=False)

        with open(file_name, "rb") as file:
            file_base64 = base64.b64encode(file.read())
        # self.write({'attachment': file_base64, 'attachment_name': 'Report_Con_layoffs.xlsx'})
        return ({'attachment': file_base64, 'attachment_name': file_name})

    def start(self):
        self.ensure_one()
        xlsx = self.generator()
        filename = xlsx['attachment_name']
        file = xlsx['attachment']
        self.exogenous_co_principal_id.adding_plain_file(self, filename, file)


class ExogenousCoLine(models.Model):
    _name = 'exogenous.co.line'
    _description = 'Exogenous Co Line'

    exogenous_co_line_id = fields.Many2one('exogenous.co.principal', string='Provision ID')

    cancel_item = fields.Boolean(string='Cancel', readonly=True, default=True)
    date = fields.Date(string='Date')
    company_id = fields.Char(string='Company')
    journal_id = fields.Char(string='Journal')
    move_id = fields.Char(string='Journal Entry')
    account_id = fields.Many2one('account.account', string='Account', )
    account_name = fields.Char(string='Account Name')
    partner_id = fields.Many2one('res.partner', string='Partner')
    partner_name = fields.Char(string='NIT')
    ref = fields.Char(string='Reference')
    name = fields.Char(string='Description')
    analytic_account_id = fields.Char(string='Analytic Account')
    # analytic_tag_ids = fields.Char(string='Analytic Tags')
    debit = fields.Float(string='Debit')
    credit = fields.Float(string='Credit')
    balance = fields.Float(string='Balance')
    concept_name = fields.Char(string='Concept')
    sub_concept_name = fields.Char(string='Sub Concept')

    def cancel_items(self):
        for record in self:
            record.cancel_item = False

    def active_items(self):
        for record in self:
            record.cancel_item = True

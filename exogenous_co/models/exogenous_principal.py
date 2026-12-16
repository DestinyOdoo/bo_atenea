# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from typing import Callable, List, Dict, AnyStr, Any
import pandas as pd
import base64


class ExogenousPrincipal(models.Model):
    _name = "exogenous.principal"
    _description = 'Exogenous emissions report'
    _inherit = ['mail.thread', 'mail.activity.mixin']


    name = fields.Char(string="Name", )
    format_id = fields.Many2one("exogenous.formats", string="Format", required=True, copy=False, tracking=True)
    version_id = fields.Many2one("exogenous.versions", string="Version", required=True, copy=False, tracking=True,
                                 domain="[('compatible_format_id', '=' , format_id)]")
    concept_ids = fields.Many2many("exogenous.concepts", string="Concept",
                                   domain="[('format_id', '=' , format_id)]")
    company_id = fields.Many2one("res.company", string="Company", required=True, copy=False, tracking=True,
                                 default=lambda self: self.env.company)
    date_init = fields.Date("Initial Date Consult", copy=False, required=True, tracking=True)
    date_end = fields.Date("End Date Consult", copy=False, required=True, tracking=True)

    prevalidator_line_count = fields.Integer(compute='_compute_prevalidator_line_count')
    # generator_line_count = fields.Integer(compute='_compute_generator_line_count')

    # relations
    line_ids = fields.One2many('exogenous.co.principal', 'exogenous_co_principal_id', string="Line's")
    log_attachment_ids = fields.One2many("exogenous.log.attachment", 'ex_principal_id', string="Attachments", )

    # upgrade v17 - unlink methods are changed to a proper method and the ondelete api is added.
    @api.ondelete(at_uninstall=True)
    def prevent_delete_report(self):
        raise UserError(_("It is not possible to delete a report already created"))

    @api.onchange('format_id', 'version_id')
    def _onchange_name(self):
        if self.format_id and self.version_id:
            self.name = self.format_id.name + ' - ' + self.version_id.name + ' ' + self.company_id.name

    def action_open_prevalidator(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'exogenous.co.principal',
            'view_mode': 'tree,form',
            'domain': [['id', 'in', self.line_ids.ids]],
            'name': 'Exogenous Line',
        }

    def _compute_prevalidator_line_count(self):
        for record in self:
            record.prevalidator_line_count = len(record.line_ids)

    def direct_generator(self):
        name_columnas = []
        row = []
        rel = []
        acc_id = []
        nc = []

        for record in self:
            file_name = 'GENERATOR DIRECT' + ' - (' + ' F. ' + record.format_id.name + ').xlsx'
            table = record.version_id.denomination_ids.sorted(key='sequence')

            to_start = record.date_init.strftime('%Y-%m-%d')
            to_end = record.date_end.strftime('%Y-%m-%d')

            [name_columnas.append(y.name) for y in table]
            if not record.concept_ids:
                raise UserError('You are trying to generate a report without a prior concept.')

            rvc = record.concept_ids
            sub = record.version_id.denomination_ids.subconcept_ids.ids

            for x in rvc:

                accounts = x.sub_concept_ids.filtered(lambda l: l.id in sub).account_ids.mapped('id')

                contains_information = self.env['account.move.line'].search(
                    [('account_id', 'in', accounts), ('company_id', '=', self.company_id.id),
                     ('date', '>=', record.date_init), ('date', '<=', record.date_end)])

                if not accounts or not contains_information:
                    continue

                query_ = (f"""
                SELECT DISTINCT rp.id
                        FROM account_move_line aml
                                 JOIN res_partner rp ON aml.partner_id = rp.id
                                 JOIN account_account aa ON aml.account_id = aa.id
                        WHERE aa.id IN ({",".join(str(acc) for acc in accounts)})
                                  AND aml.date BETWEEN %s AND %s
                            """)

                params = (to_start, to_end)
                self.env.cr.execute(query_, params)
                partners = [r[0] for r in self._cr.fetchall()]
                if not partners:
                    continue
                concept = x.name

                query = (f"""SELECT CONCAT(res_partner.name, ' (id=', res_partner.id, ') no tiene un Tipo de Documento registrado (document_type_id).') as name
FROM res_partner
WHERE res_partner.id in ({", ".join(str(p) for p in partners)})
  AND NOT EXISTS (SELECT 1 FROM l10n_latam_identification_type WHERE res_partner.document_type_id = l10n_latam_identification_type.id)
                    """)

                self.env.cr.execute(query, params)
                partners_warning = [r[0] for r in self._cr.fetchall()]
                if partners_warning:
                    raise UserError(_("Please validate the following errors:\n%s") % (partners_warning))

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

                query = (f"""
                        SELECT res_partner.id, {(concept)}, {", ".join(rel)}
                        FROM res_partner
                            JOIN l10n_latam_identification_type ON res_partner.document_type_id = l10n_latam_identification_type.id
                            --JOIN res_partner_document_type ON res_partner.document_type_id = res_partner_document_type.id
                            LEFT JOIN res_country_state ON res_partner.state_id = res_country_state.id
                            LEFT JOIN res_city ON res_partner.city_id = res_city.id
                            LEFT JOIN res_country ON res_partner.country_id = res_country.id
                            LEFT JOIN res_company ON res_partner.company_id = res_company.id
                            LEFT JOIN l10n_co_edi_jorels_postal_department ON res_partner.postal_department_id = l10n_co_edi_jorels_postal_department.id
                            LEFT JOIN l10n_co_edi_jorels_postal_municipality ON res_partner.postal_municipality_id = l10n_co_edi_jorels_postal_municipality.id
                        WHERE res_partner.id in ({",".join(str(p) for p in partners)})
                    """)

                self.env.cr.execute(query)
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
                        params = []
                        if account_search:
                            _query = (f"""SELECT sum({(nature)})
                                            FROM account_move_line aml
                                            JOIN account_account aa ON aml.account_id = aa.id
                                            LEFT JOIN res_partner rp ON aml.partner_id = rp.id
                                            JOIN account_move am ON aml.move_id = am.id
                                                WHERE aa.id IN ({",".join(str(p) for p in account_search)})
                                                AND am.state = 'posted'
                                                AND aml.company_id = %s
                                                AND aml.date BETWEEN %s AND %s
                            """)

                            params.append(record.company_id.id)
                            params.append(to_start)
                            params.append(to_end)

                            if line[0]:
                                _query += " AND rp.id IN (%s)"
                                params.append(line[0], )
                            if not line[0]:
                                _query += " AND aml.partner_id IS NULL"

                            self.env.cr.execute(_query, params=params)
                            balance_result = self.env.cr.fetchone()
                            balance = 0 if not balance_result[0] else balance_result[0]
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

        return ({'attachment': file_base64, 'attachment_name': file_name})

    def prevalidator(self):
        for record in self:
            if not record.concept_ids:
                raise UserError('You are trying to generate a report without a prior concept.')

            company_id = record.company_id.id
            date_start = record.date_init.strftime('%Y-%m-%d')
            date_end = record.date_end.strftime('%Y-%m-%d')

            concept_data = []
            params = []

            for concept in record.concept_ids:
                cname = concept.name
                for sub_concept in concept.sub_concept_ids:
                    sname = sub_concept.name
                    account_ids = sub_concept.mapped('account_ids').ids
                    if not account_ids:
                        continue

                    params.append((cname, sname, tuple(account_ids), company_id, date_start, date_end))

            for param in params:
                query = """
                    SELECT aml.date, rc.name, acj.name ->>'en_US' as acj_name, am.name, aa.id, aa.name ->>'en_US' as aa_name, rp.id,
                           rp.vat, aml.ref, aml.name, aml.debit, aml.credit, aml.balance, %s, %s
                    FROM account_move_line aml
                    JOIN res_company rc ON aml.company_id = rc.id
                    JOIN account_journal acj ON aml.journal_id = acj.id
                    JOIN account_move am ON aml.move_id = am.id
                    JOIN account_account aa ON aml.account_id = aa.id
                    LEFT JOIN res_partner rp ON aml.partner_id = rp.id
                    WHERE 
                        aml.account_id IN %s
                        AND am.state = 'posted'
                        AND aml.company_id = %s
                        AND aml.date BETWEEN %s AND %s
                """
                self.env.cr.execute(query, param)
                concept_data.extend(self.env.cr.fetchall())

            prev_name = float(record.line_ids[-1].name) + 1.0 if record.line_ids else 1.0

            report_values = {
                'name': prev_name,
                'user_id': self.env.user.id,
                'date_report': fields.Date.today(),
                'company_id': record.company_id.name,
                'format_id': record.format_id.id,
                'version_id': record.version_id.id,
                'concept_ids': record.concept_ids.ids,
                'line_co_ids': [
                    (0, 0, {
                        'date': line[0],
                        'company_id': line[1],
                        'journal_id': line[2],
                        'move_id': line[3],
                        'account_id': line[4],
                        'account_name': line[5],
                        'partner_id': line[6],
                        'partner_name': line[7],
                        'ref': line[8],
                        'name': line[9],
                        # 'analytic_account_id': line[11],
                        # 'analytic_tag_ids': line[12],
                        'debit': line[10],
                        'credit': line[11],
                        'balance': line[12],
                        'concept_name': line[13],
                        'sub_concept_name': line[14],
                    }) for line in concept_data
                ],
            }

            record.line_ids = [(0, 0, report_values)]

    def start(self):
        self.ensure_one()
        xlsx = self.direct_generator()
        filename = xlsx['attachment_name']
        file = xlsx['attachment']
        self.adding_plain_file(self, filename, file)

    def adding_plain_file(self, xlsx_id, filename: str, file: AnyStr) -> Any:
        self.ensure_one()
        actual_record = self.env['exogenous.log.attachment']

        if not file:
            return

        raise_error = False
        attachment = self.env['ir.attachment']

        try:
            attachment += attachment.create({
                'res_id': self.id,
                'res_model': 'exogenous.principal',
                'datas': file,
                'description': filename,
                'name': filename,
            })

        except Exception:
            raise_error = True

        if not raise_error and attachment.exists():
            actual_record = self.env['exogenous.log.attachment'].create({
                'attachment_id': attachment.id,
                'attachment_name': filename,
                'ex_principal_id': self.id,
                'user_id': self.env.user.id,
                'state': 'actual',
            })

            for lines in self.log_attachment_ids:
                if lines == actual_record:
                    pass
                else:
                    lines.state = 'past'

        return attachment, actual_record

# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoHiringContractDocument(models.Model):
    _name = 'bo.hiring.contract.document'
    _description = 'Hiring contract document template'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    report_xmlid = fields.Char(
        string='Report',
        required=True,
        help='XML id of the QWeb PDF report used to generate this contract.',
    )
    requires_end_date = fields.Boolean(
        string='Requires end date',
        help='The applicant must set a contract end date when this template is used.',
    )


class HrContractType(models.Model):
    _inherit = 'hr.contract.type'

    bo_hiring_document_id = fields.Many2one(
        'bo.hiring.contract.document',
        string='Plantilla de contrato',
        ondelete='restrict',
        help='Documento que se genera al contratar con este tipo. '
             'Se sugiere solo; se puede cambiar.',
    )

    @api.onchange('name', 'code')
    def _onchange_bo_hiring_document_id(self):
        """Suggest a template from the name when none has been chosen yet."""
        if self.bo_hiring_document_id:
            return
        self.bo_hiring_document_id = self._bo_hiring_suggested_document()

    def _bo_hiring_suggested_document(self):
        self.ensure_one()
        Applicant = self.env['hr.applicant']
        text = Applicant._bo_hiring_contract_type_text(self)
        xmlid = 'bo_hiring_automation.bo_hiring_document_indefinite'
        if 'aprendiz' in text:
            xmlid = 'bo_hiring_automation.bo_hiring_document_apprentice'
        elif 'prestacion' in text and 'servic' in text:
            xmlid = 'bo_hiring_automation.bo_hiring_document_service'
        elif 'obra' in text and 'labor' in text:
            xmlid = 'bo_hiring_automation.bo_hiring_document_work_labor'
        return self.env.ref(xmlid, raise_if_not_found=False)

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'code', 'bo_hiring_document_id'} & set(vals):
            applicants = self.env['hr.applicant'].sudo().search([
                ('bo_hiring_contract_type_id', 'in', self.ids),
            ])
            applicants._bo_hiring_sync_apprentice_end_dates()
        return result

    @api.model
    def _register_hook(self):
        res = super()._register_hook()
        self._bo_hiring_fill_empty_documents()
        self._bo_hiring_assign_apprentice_documents()
        self._bo_hiring_assign_work_labor_documents()
        return res

    @api.model
    def _bo_hiring_fill_empty_documents(self):
        """Assign the suggested template to types that do not have one yet."""
        if not self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        ):
            return
        pending = self.sudo().search([('bo_hiring_document_id', '=', False)])
        for contract_type in pending:
            document = contract_type._bo_hiring_suggested_document()
            if document:
                contract_type.bo_hiring_document_id = document.id

    @api.model
    def _bo_hiring_assign_apprentice_documents(self):
        """Point apprentice types at the apprenticeship letter once.

        Types created before that letter existed were left on the indefinite
        template. A later manual change on the type is kept.
        """
        param = self.env['ir.config_parameter'].sudo()
        key = 'bo_hiring_automation.apprentice_document_default'
        if param.get_param(key):
            return
        document = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_apprentice',
            raise_if_not_found=False,
        )
        if not document:
            return
        indefinite = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )
        Applicant = self.env['hr.applicant']
        for contract_type in self.sudo().search([]):
            text = Applicant._bo_hiring_contract_type_text(contract_type)
            if 'aprendiz' not in text:
                continue
            current = contract_type.bo_hiring_document_id
            if not current or (indefinite and current == indefinite):
                contract_type.bo_hiring_document_id = document.id
        param.set_param(key, '1')

    @api.model
    def _bo_hiring_assign_work_labor_documents(self):
        """Point obra o labor types at that letter once.

        Types created before the letter existed were left on the indefinite
        template. A later manual change on the type is kept.
        """
        param = self.env['ir.config_parameter'].sudo()
        key = 'bo_hiring_automation.work_labor_document_default'
        document = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_work_labor',
            raise_if_not_found=False,
        )
        if document and not document.requires_end_date:
            document.sudo().write({'requires_end_date': True})
        if param.get_param(key):
            return
        if not document:
            return
        indefinite = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )
        Applicant = self.env['hr.applicant']
        for contract_type in self.sudo().search([]):
            text = Applicant._bo_hiring_contract_type_text(contract_type)
            if 'obra' not in text or 'labor' not in text:
                continue
            current = contract_type.bo_hiring_document_id
            if not current or (indefinite and current == indefinite):
                contract_type.bo_hiring_document_id = document.id
        param.set_param(key, '1')

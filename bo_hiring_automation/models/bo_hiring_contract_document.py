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

    active = fields.Boolean(string='Active', default=True)
    bo_hiring_document_id = fields.Many2one(
        'bo.hiring.contract.document',
        string='Plantilla de contrato',
        ondelete='restrict',
        domain="[('id', 'in', bo_hiring_available_document_ids)]",
        help='Documento que se genera al contratar con este tipo. '
             'Se sugiere solo; solo se pueden elegir las plantillas posibles '
             'para este tipo de contrato.',
    )
    bo_hiring_allowed_document_ids = fields.Many2many(
        'bo.hiring.contract.document',
        'hr_contract_type_bo_hiring_document_rel',
        'contract_type_id',
        'document_id',
        string='Plantillas permitidas',
        help='Plantillas que se pueden elegir con este tipo de contrato. '
             'Si se deja vacío, se deducen del nombre del tipo '
             '(indefinido, término fijo/temporal, prestación de servicios, '
             'obra o labor, aprendizaje).',
    )
    bo_hiring_available_document_ids = fields.Many2many(
        'bo.hiring.contract.document',
        string='Plantillas disponibles',
        compute='_compute_bo_hiring_available_document_ids',
        help='Plantillas realmente ofrecidas para este tipo de contrato.',
    )

    def _bo_hiring_default_document_codes(self):
        """Template codes that fit this type by its name, in order of preference.

        An empty list means the type is not recognised, so no template is
        filtered out.
        """
        self.ensure_one()
        Applicant = self.env['hr.applicant']
        text = Applicant._bo_hiring_contract_type_text(self)
        if 'aprendiz' in text or 'apprentice' in text:
            return ['apprenticeship']
        if 'prestacion' in text and 'servic' in text:
            return ['service']
        if 'obra' in text and 'labor' in text:
            return ['work_labor']
        if 'indefin' in text or 'permanen' in text:
            return ['indefinite']
        if (
            Applicant._bo_hiring_contract_type_is_fixed(self)
            or any(
                token in text
                for token in ('temporar', 'temporada', 'seasonal', 'interin', 'interim')
            )
        ):
            # Término fijo / temporal: never the indefinite letter.
            return ['work_labor', 'service']
        return []

    @api.model
    def _bo_hiring_allowed_documents_ready(self):
        """True once the module update has created the relation table.

        The field is new. Until ``-u bo_hiring_automation`` runs, the table
        does not exist. Reading the field anyway aborts the registry load,
        so the server never gets far enough to create the table.
        """
        self.env.cr.execute(
            "SELECT to_regclass('public.hr_contract_type_bo_hiring_document_rel')"
        )
        return bool(self.env.cr.fetchone()[0])

    @api.depends('name', 'code', 'bo_hiring_allowed_document_ids')
    def _compute_bo_hiring_available_document_ids(self):
        Document = self.env['bo.hiring.contract.document'].sudo()
        relation_ready = self._bo_hiring_allowed_documents_ready()
        for contract_type in self:
            documents = (
                contract_type.bo_hiring_allowed_document_ids
                if relation_ready else Document.browse()
            )
            if not documents:
                codes = contract_type._bo_hiring_default_document_codes()
                if codes:
                    documents = Document.search([('code', 'in', codes)])
            contract_type.bo_hiring_available_document_ids = (
                documents or Document.search([])
            )

    @api.onchange('name', 'code', 'bo_hiring_allowed_document_ids')
    def _onchange_bo_hiring_document_id(self):
        """Suggest a template when none is set or the current one does not fit."""
        document = self.bo_hiring_document_id
        if document and document in self.bo_hiring_available_document_ids:
            return
        self.bo_hiring_document_id = self._bo_hiring_suggested_document()

    def _bo_hiring_suggested_document(self):
        """Most fitting template among the ones allowed for this type."""
        self.ensure_one()
        available = self.bo_hiring_available_document_ids
        for code in self._bo_hiring_default_document_codes():
            document = available.filtered(lambda doc: doc.code == code)[:1]
            if document:
                return document
        if available:
            indefinite = self.env.ref(
                'bo_hiring_automation.bo_hiring_document_indefinite',
                raise_if_not_found=False,
            )
            if indefinite and indefinite in available:
                return indefinite
            return available[:1]
        return self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'code', 'bo_hiring_document_id'} & set(vals):
            applicants = self.env['hr.applicant'].sudo().search([
                ('bo_hiring_contract_type_id', 'in', self.ids),
            ])
            applicants._bo_hiring_sync_apprentice_end_dates()
        return result

    @api.model
    def _bo_hiring_active_column_ready(self):
        """True once the module update has created hr_contract_type.active."""
        self.env.cr.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' "
            "AND table_name = 'hr_contract_type' "
            "AND column_name = 'active'"
        )
        return bool(self.env.cr.fetchone())

    @api.model
    def _register_hook(self):
        res = super()._register_hook()
        if not self._bo_hiring_active_column_ready():
            return res
        self._bo_hiring_fill_empty_documents()
        self._bo_hiring_assign_apprentice_documents()
        self._bo_hiring_assign_work_labor_documents()
        self._bo_hiring_fix_unavailable_documents()
        return res

    @api.model
    def _bo_hiring_fix_unavailable_documents(self):
        """Replace, once, templates that do not fit their contract type.

        Types such as "temporal" were left on the indefinite letter. The
        template list is now filtered by type, so those types move to a
        template that fits. Later manual changes are limited by the domain.
        """
        param = self.env['ir.config_parameter'].sudo()
        key = 'bo_hiring_automation.document_by_type_default'
        if param.get_param(key):
            return
        if not self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        ):
            return
        for contract_type in self.sudo().search([('bo_hiring_document_id', '!=', False)]):
            document = contract_type.bo_hiring_document_id
            if document in contract_type.bo_hiring_available_document_ids:
                continue
            suggested = contract_type._bo_hiring_suggested_document()
            if suggested and suggested != document:
                contract_type.bo_hiring_document_id = suggested.id
        param.set_param(key, '1')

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

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class DocumentManage(models.Model):
    _name = 'documents.manage'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Document Management'
    _sql_constraints = [
        ('unique_document',
         'UNIQUE(document_id)',
         _('A record for this document already exists.'))
    ]

    name = fields.Char(
        string='Name',
        store=True,
        help='Name of the document management record.'
    )
    document_id = fields.Many2one(
        comodel_name='documents.document',
        string='Document',
        help='Reference to the related document.',
        ondelete='restrict',
        copy=False
    )
    procedure_ids = fields.One2many('documents.procedure', 'document_manage_id',
        help='List of procedures associated with this document management record.',
        string='Procedures', copy=True)
    procedure_id = fields.Many2one('documents.procedure', string='Procedure',
        help='Reference to the related procedure.',)
    user_id = fields.Many2one(comodel_name='res.users', string='User',
        help='The user associated with the document management record.')
    is_completed = fields.Boolean(string='Completed', tracking=True,
        compute='_compute_is_completed', store=True, copy=False,
        help="Indicates whether all procedure are completed.")
    is_duplicate = fields.Boolean(string="Duplicate")

    def action_add_procedure(self):
        """Add selected procedure to procedure_ids."""
        self.ensure_one()
        if self.procedure_id and self.procedure_id.id not in self.procedure_ids.ids:
            self.write({
                'procedure_ids': [(4, self.procedure_id.id)],
                'procedure_id': False
            })
        else:
            raise ValidationError(
                _("This procedure is already added to the list."))
        return True

    # Compute whether the procedure is completed based on its steps' completion status.
    @api.depends('procedure_ids.is_completed', 'procedure_ids')
    def _compute_is_completed(self):
        for procedure in self:
            if procedure.procedure_ids:
                procedure.is_completed = all(step.is_completed for step in procedure.procedure_ids)
            else:
                procedure.is_completed = False

    @api.model
    def get_default_document_management(self, document_id):
        existing = self.search([('document_id', '=', document_id)], limit=1)
        if existing:
            return existing.id
        return False

    # Method to create new records while checking for duplicate documents.
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            name = vals.get('name')
            document_id = vals.get('document_id') or False
            is_duplicate = vals.get('is_duplicate', False)

            # ✅ 1. Block duplicate name ONLY IF an existing non-duplicate record exists
            if name and not is_duplicate:
                existing_with_name = self.search([
                    ('name', '=', name),
                    ('is_duplicate', '=', False)
                ], limit=1)
                if existing_with_name:
                    raise ValidationError(_(
                        'A template with the name "%s" already exists. Please use a different name.'
                    ) % name)

            # ✅ 2. Block duplicate document_id ONLY IF not a duplicate
            if document_id and not is_duplicate:
                existing_record = self.search([
                    ('document_id', '=', document_id),
                    ('is_duplicate', '=', False)
                ], limit=1)

                if existing_record:
                    document = self.env['documents.document'].browse(document_id)
                    raise ValidationError(_(
                        'There is already a record for the document "%(doc)s". '
                        'You can find the existing record with Name: %(name)s. '
                        'Please edit the existing record instead of creating a new one.',
                        doc=document.name or 'N/A',
                        name=existing_record.name or 'N/A'
                    ))

        records = super().create(vals_list)

        for record in records:
            if record.document_id and record.procedure_ids:
                record.procedure_ids.write({
                    'document_id': record.document_id.id
                })

        return records



    # Method to update existing records and prevent changing to a document already associated with another record.
    def write(self, vals):
        if 'document_id' in vals:
            for record in self:
                existing_record = self.search([
                    ('document_id', '=', vals['document_id']),
                    ('id', '!=', record.id)
                ], limit=1)
        res = super().write(vals)
        if 'document_id' in vals:
            for record in self:
                # Ensure the procedure records are updated when document_id is changed.
                record.procedure_ids.write({
                    'document_id': record.document_id.id
                })
        return res

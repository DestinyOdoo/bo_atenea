from odoo import models, fields, api
from odoo.exceptions import ValidationError


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'


    procedure_ids = fields.One2many(
        'documents.procedure',
        'document_id',
        string='Procedures',
        help='List of procedures associated with current document'
    )
    document_manage_id = fields.Many2one(
        'documents.manage',
        string='Document Management',
        compute='_compute_document_manage',
        inverse='_inverse_document_manage',
        store=True,
        search='_search_document_manage',
        help='Related document management record for advanced tracking and organization'
    )

    # Retrieve or reset the associated document management record
    def _compute_document_manage(self):
        for record in self:
            existing_manage = self.env['documents.manage'].search([
                ('document_id', '=', record.id)
            ], limit=1)
            if existing_manage:
                record.document_manage_id = existing_manage
            else:
                record.document_manage_id = False

    # Create a reverse link to the document management record
    def _inverse_document_manage(self):
        for record in self:
            if record.document_manage_id:
                record.document_manage_id.document_id = record

    # Custom search method to find documents via document management records
    def _search_document_manage(self, operator, value):
        if value is None or value == '':
            return []
        if not isinstance(value, (list, tuple)):
            value = [value]
        manage_records = self.env['documents.manage'].search([
            ('id', operator, value)
        ])
        return [('id', 'in', manage_records.mapped('document_id').ids)]

    # Provide default values for a new document management record
    @api.model
    def get_default_document_management(self, *args, **kwargs):
        return {
            'name': 'New Document Management',
            'active': True,
            'state': 'draft',
        }

     # Create a document management record for documents without one
    def create_document_management(self):
        DocumentManage = self.env['documents.manage']
        for record in self:
            if not record.document_manage_id:
                default_values = record.get_default_document_management()
                default_values.update({
                    'document_id': record.id,
                })
                new_manage = DocumentManage.create(default_values)
                record.document_manage_id = new_manage.id
        return True

    def write(self, vals):
        if 'document_manage_id' in vals:
            for rec in self:
                current_manage = rec.document_manage_id
                selected_manage_id = vals['document_manage_id']
                if selected_manage_id and (not current_manage or current_manage.id != selected_manage_id):
                    selected_manage = self.env['documents.manage'].browse(selected_manage_id)

                    if not selected_manage.is_duplicate:
                        # It's a template – create a duplicate
                        duplicate_vals = selected_manage.copy_data()[0]
                        duplicate_vals.update({
                            'document_id': rec.id,
                            'is_duplicate': True,
                            'name': f"{selected_manage.name}",
                        })
                        duplicate = self.env['documents.manage'].create(duplicate_vals)
                        vals['document_manage_id'] = duplicate.id
        return super().write(vals)

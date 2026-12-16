from odoo import models, fields, api, _


class DocumentFolder(models.Model):
    _inherit = 'documents.folder'

    alert_type = fields.Selection(
        [('status', 'Status'),
         ('expiry', 'Expiry')],
        string='Alert Type',
        help="Alert Type for the document"
    )
    status_id = fields.Many2one(
        comodel_name='document.status',
        string='Status',
        help="Status for the document"
    )
    recipients_type = fields.Selection(
        [('partner', 'Partner'),
        ('group', 'Group'),
        ('document_user', 'Document User')],
        string='Recipients Type',
        help="Recipients of Document Alert"
    )
    res_partner_ids = fields.Many2many(
        comodel_name='res.partner',
        string='Partners',
        help='Partners able to get the alerts for the documments in this workspace.'
    )
    alert_group_ids = fields.Many2many(
        'res.groups',
        'documents_folder_alert_groups',
        string='User Groups',
        help='Groups able to get the alerts for the documments in this workspace.'
    )
    document_user_ids = fields.Many2many(
        'res.partner',
        'documents_partner_alert_groups',
        string='Document Partners',
        compute='_compute_document_users',
        store=True,
        help='Documemets parter able to get the alerts for the documments in this workspace.'
    )

    # Method to fetch document partners in document_user_ids when document_user is selected
    @api.depends('document_ids', 'recipients_type')
    def _compute_document_users(self):
        for record in self:
            if record.recipients_type == 'document_user':
                partners = record.document_ids.mapped('partner_id')
                record.document_user_ids = [(6, 0, partners.ids)]
            else:
                record.document_user_ids = [(6, 0, [])]

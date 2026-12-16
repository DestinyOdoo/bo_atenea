from odoo import models, fields


class DocumentStatus(models.Model):
    _name = 'document.status'
    _description = 'Document Status'


    name = fields.Char(
        string='Document Status',
        help="Status of the document"
    )

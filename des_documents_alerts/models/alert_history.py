from odoo import models, fields


class AlertHistory(models.Model):
    _name = 'contract.alert.history'
    _description = 'Contract Alert History'
    _order = 'create_date DESC'


    document_id = fields.Reference(
        selection=[
            ('documents.document', 'Document'),
            ('account.move', 'Invoice'),
        ],
        string='Related Document',
        help="Releted document for this alert."
    )
    sent_date = fields.Datetime(
        string='Sent Date',
        default=fields.Datetime.now,
        help="Email sent date"
    )
    recipient_ids = fields.Many2many(
        'res.users',
        string='Recipients',
        help="Recipients of the alert"
    )
    state = fields.Selection(
        [('sent', 'Sent'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled')],
        default='sent',
        help="State for this alert."
    )
    error_message = fields.Text(
        string='Error Message',
        help="Error Message for this alert."
    )

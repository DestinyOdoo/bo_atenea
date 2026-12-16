# -*- coding: utf-8 -*-

from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    mail_log_id = fields.Many2one(
        'bo.supplier.automation.mail.log',
        string='Supplier Mail Log',
        copy=False,
        index=True,
    )
    state = fields.Selection(
        selection_add=[('manual_review', 'Pending Manual Review')],
        ondelete={'manual_review': 'set default'},
    )
    dian_ack_state = fields.Selection(
        selection=[
            ('not_applicable', 'Not Applicable'),
            ('pending', 'Pending'),
            ('success', 'Success'),
            ('failed', 'Failed'),
            ('skipped', 'Skipped'),
        ],
        string='DIAN Acknowledgment',
        default='not_applicable',
        copy=False,
        tracking=True,
    )
    dian_ack_error = fields.Text(
        string='DIAN Acknowledgment Error',
        copy=False,
    )

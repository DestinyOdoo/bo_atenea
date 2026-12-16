from odoo import models, fields, api, _

class HelpdeskTicket(models.Model):
    _inherit = 'helpdesk.ticket'

    vendor_id = fields.Many2one(
        'res.users',
        string="Vendor",
        tracking=True,
        help="Vendor assigned to this ticket"
    )
    date_end = fields.Date(string="Date End")
    responsible_id = fields.Many2one('res.partner', string="Responsible")

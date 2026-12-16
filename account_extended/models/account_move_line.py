from odoo import api, fields, models, Command, _


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    doc_number = fields.Char(string="Partner Vat", related="partner_id.vat")
    journal_type = fields.Selection([
            ('sale', 'Sales'),
            ('purchase', 'Purchase'),
            ('cash', 'Cash'),
            ('bank', 'Bank'),
            ('general', 'Miscellaneous'),
        ], compute="_compute_journal_type", store=True)

    @api.depends('move_id.journal_id.type')
    def _compute_journal_type(self):
        for record in self:
            if record.move_id.journal_id.type == 'sale':
                record.journal_type ='sale'
            elif record.move_id.journal_id.type == 'purchase':
                record.journal_type = 'purchase'
            else:
                record.journal_type = 'general'

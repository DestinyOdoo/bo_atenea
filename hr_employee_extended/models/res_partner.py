from odoo import models, api
import logging
_logger = logging.getLogger(__name__)

class ResPartner(models.Model):
    _inherit = 'res.partner'

    def write(self, vals):
        """Override write method to prevent email sync from contact to employee"""
        if 'email' in vals and not self.env.context.get('skip_email_sync'):
            related_employees = self.env['hr.employee'].search([
                ('work_contact_id', 'in', self.ids)
            ])

            if related_employees:
                _logger.info(f"Contact email update detected, but NOT syncing to {len(related_employees)} employees")
                context = self.env.context.copy()
                context['skip_email_sync'] = True
                self = self.with_context(context)

        result = super(ResPartner, self).write(vals)
        return result

    @api.model
    def create(self, vals):
        """Override create method to prevent email sync during contact creation"""
        context = self.env.context.copy()
        context['skip_email_sync'] = True
        self = self.with_context(context)

        result = super(ResPartner, self).create(vals)
        return result

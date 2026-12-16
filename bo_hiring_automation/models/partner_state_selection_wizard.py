# -*- coding: utf-8 -*-

from odoo import _, models


class PartnerStateSelectionWizard(models.TransientModel):
    _inherit = 'partner.state.selection.wizard'

    def action_select_state(self):
        """After Destiny refuse: mark discarded, email the applicant, archive."""
        result = super().action_select_state()
        context = self.env.context
        if context.get('active_model') != 'hr.applicant' or not context.get('active_id'):
            return result
        applicant = self.env['hr.applicant'].browse(context['active_id']).exists()
        if not applicant:
            return result
        # Super already sets active=False; still send rejection mail + flags.
        applicant._bo_hiring_mark_rejected_flags()
        try:
            applicant.with_context(active_test=False)._bo_hiring_send_rejection_email()
        except Exception:
            applicant.with_context(active_test=False).message_post(
                body=_(
                    'Applicant rejected and archived, but the rejection email '
                    'could not be sent. Check the email configuration.'
                ),
                subtype_xmlid='mail.mt_note',
            )
        else:
            applicant.with_context(active_test=False).message_post(
                body=_('Applicant rejected, emailed and archived from Hiring Automation.'),
                subtype_xmlid='mail.mt_note',
            )
        return result

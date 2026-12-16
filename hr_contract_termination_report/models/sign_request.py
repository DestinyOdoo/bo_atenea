# -*- coding: utf-8 -*-

import logging

from odoo import models

_logger = logging.getLogger(__name__)


class SignRequest(models.Model):
    _inherit = 'sign.request'

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'signed':
            self._notify_hr_contract_termination_signed()
        return res

    def _notify_hr_contract_termination_signed(self):
        """Notify configured emails when a termination document is signed."""
        Completion = self.env['hr.contract.completion'].sudo()
        for request in self.filtered(lambda req: req.state == 'signed'):
            completion = Completion.search([
                '|',
                ('sign_request_id', '=', request.id),
                ('payslip_sign_request_id', '=', request.id),
            ], limit=1)
            if not completion:
                continue
            try:
                completion._notify_termination_sign_completed(request)
            except Exception:
                _logger.exception(
                    'Failed to notify termination signature for sign.request %s '
                    '(completion %s)',
                    request.id,
                    completion.id,
                )

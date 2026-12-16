# -*- coding: utf-8 -*-

import logging

from odoo import SUPERUSER_ID, api, models

_logger = logging.getLogger(__name__)


class SignRequest(models.Model):
    _inherit = 'sign.request'

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'signed':
            self._bo_hiring_create_employee_after_contract_signed()
        return res

    def _bo_hiring_create_employee_after_contract_signed(self):
        Applicant = self.env['hr.applicant'].sudo()
        for request in self.filtered(lambda req: req.state == 'signed'):
            applicants = Applicant.search([
                ('bo_hiring_contract_sign_request_id', '=', request.id),
                ('bo_hiring_contract_employee_created', '=', False),
            ])
            for applicant in applicants:
                try:
                    applicant._bo_hiring_create_employee_and_contract_from_sign()
                except Exception as error:
                    _logger.exception(
                        'Failed to create employee/contract after Sign request %s '
                        'for applicant %s',
                        request.id,
                        applicant.id,
                    )
                    applicant.message_post(
                        body=(
                            'The contract was signed, but the employee/contract '
                            'could not be created automatically: %s'
                        ) % (str(error) or error.__class__.__name__),
                        subtype_xmlid='mail.mt_note',
                    )


class SignRequestItem(models.Model):
    _inherit = 'sign.request.item'

    def _bo_hiring_parent_sign_requests(self):
        """Return parent sign.request records (field name differs by Sign build)."""
        if 'sign_request_id' in self._fields:
            return self.mapped('sign_request_id')
        if 'request_id' in self._fields:
            return self.mapped('request_id')
        return self.env['sign.request']

    def write(self, vals):
        res = super().write(vals)
        # Odoo Sign marks items completed first, then may set the request to
        # signed via action_signed(). Re-check the parent so we still create
        # the employee if the request write hook was skipped.
        if vals.get('state') == 'completed':
            parent_requests = self._bo_hiring_parent_sign_requests()
            requests = parent_requests.filtered(lambda req: req.state == 'signed')
            if requests:
                requests._bo_hiring_create_employee_after_contract_signed()
            else:
                # Some builds update request.state after item write returns;
                # schedule a post-commit check for just-completed items.
                request_ids = parent_requests.ids
                if request_ids:
                    registry = self.env.registry
                    context = dict(self.env.context)

                    def _create_after_commit():
                        try:
                            with registry.cursor() as cr:
                                env = api.Environment(cr, SUPERUSER_ID, context)
                                signed = env['sign.request'].browse(
                                    request_ids,
                                ).exists().filtered(
                                    lambda req: req.state == 'signed',
                                )
                                if signed:
                                    signed._bo_hiring_create_employee_after_contract_signed()
                                cr.commit()
                        except Exception:
                            _logger.exception(
                                'Deferred hiring employee create failed for '
                                'Sign requests %s',
                                request_ids,
                            )

                    self.env.cr.postcommit.add(_create_after_commit)
        return res

# -*- coding: utf-8 -*-

from odoo import _, models


class AccountExternalTaxMixin(models.AbstractModel):
    _inherit = 'account.external.tax.mixin'

    def _handle_response(self, response, *args, **kwargs):
        """Ensure AvaTax errors always expose a details list.

        Enterprise ``account_avatax`` does::

            response['error']['details']

        Some AvaTax failures only send ``message`` / ``code`` and omit
        ``details``, which raises KeyError and hides the real reason.
        """
        if isinstance(response, dict):
            error = response.get('error')
            if isinstance(error, dict) and 'details' not in error:
                message = (
                    error.get('message')
                    or error.get('description')
                    or error.get('fault')
                    or _('Unknown AvaTax error.')
                )
                if not isinstance(message, str):
                    message = str(message)
                code = error.get('code') or error.get('number')
                if code:
                    message = '%s (%s)' % (message, code)
                error['details'] = [{'message': message}]
            elif isinstance(error, dict) and error.get('details') is None:
                error['details'] = [{
                    'message': error.get('message') or _('Unknown AvaTax error.'),
                }]
            elif isinstance(error, dict) and isinstance(error.get('details'), list):
                # Guard against detail rows missing 'message'.
                normalized = []
                for detail in error['details']:
                    if isinstance(detail, dict):
                        if not detail.get('message'):
                            detail = dict(detail)
                            detail['message'] = (
                                detail.get('description')
                                or detail.get('fault')
                                or str(detail)
                            )
                        normalized.append(detail)
                    else:
                        normalized.append({'message': str(detail)})
                error['details'] = normalized
        return super()._handle_response(response, *args, **kwargs)

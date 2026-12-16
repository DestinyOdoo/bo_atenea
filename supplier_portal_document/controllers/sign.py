# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request
from odoo.tools import consteq


class SupplierPortalSignController(http.Controller):

    @http.route(
        ['/sign/supplier_portal_next/<int:request_id>/<token>'],
        type='json',
        auth='public',
    )
    def supplier_portal_next_sign_item(self, request_id, token):
        """Return next same-partner sign URL, or done when fully signed."""
        SignRequest = request.env['sign.request'].sudo()
        sign_request = SignRequest.browse(request_id).exists()
        if not sign_request or not sign_request._is_supplier_portal_sign_request():
            return {'done': False, 'next_url': False}

        current_item = sign_request.request_item_ids.filtered(
            lambda item: consteq(item.access_token, token)
        )[:1]
        if not current_item:
            return {'done': False, 'next_url': False}

        if sign_request.state == 'signed':
            return {
                'done': True,
                'next_url': False,
                'redirect': sign_request._get_supplier_portal_redirect_url(),
            }

        next_item = sign_request._get_next_supplier_portal_sign_item(current_item)
        if not next_item:
            return {'done': False, 'next_url': False, 'waiting': True}

        return {
            'done': False,
            'next_url': '/sign/document/%s/%s?portal=1' % (
                sign_request.id,
                next_item.access_token,
            ),
        }

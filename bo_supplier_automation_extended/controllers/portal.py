# -*- coding: utf-8 -*-

import base64
import logging
from urllib.parse import quote

from odoo import _, http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.addons.purchase.controllers.portal import CustomerPortal
from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
    VALID_EXTENSIONS,
    VALID_MIMETYPES,
)

_logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
SOCIAL_SECURITY_ACCEPT = (
    '.pdf,.jpg,.jpeg,.png,.xml,.zip,.txt,.doc,.docx,'
    'application/pdf,image/jpeg,image/png,application/xml,'
    'application/zip,text/plain,application/msword,'
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
)
MAIN_DOCUMENT_ACCEPT = SOCIAL_SECURITY_ACCEPT


class SupplierPortalBills(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'tus_facturas_count' in counters:
            PurchaseOrder = request.env['purchase.order']
            values['tus_facturas_count'] = PurchaseOrder.search_count(
                self._tus_facturas_domain(),
            ) if PurchaseOrder.check_access_rights('read', raise_exception=False) else 0
        return values

    def _tus_facturas_domain(self):
        """Confirmed purchase orders visible to the current portal user.

        Do not reuse sale's ``_prepare_orders_domain``: that filters
        ``state = 'sale'`` and would always return an empty list.
        Record rules already restrict portal users to their vendor POs
        (``partner_id`` or ``message_partner_ids``).
        """
        return [('state', 'in', ('purchase', 'done'))]

    def _redirect_order(self, order, error=None, success=None):
        params = []
        if error:
            params.append('error=%s' % quote((error or '')[:400], safe=''))
        if success:
            params.append('success=%s' % quote((success or '')[:400], safe=''))
        url = '/my/tus_facturas/%s' % order.id
        if params:
            url = '%s?%s' % (url, '&'.join(params))
        return request.redirect(url)

    def _redirect_list(self, error=None):
        url = '/my/tus_facturas'
        if error:
            url = '%s?error=%s' % (url, quote((error or '')[:400], safe=''))
        return request.redirect(url)

    def _is_allowed_upload(self, filename, mimetype, size):
        name = (filename or '').strip().lower()
        if size and size > MAX_UPLOAD_BYTES:
            return False
        if name.endswith(VALID_EXTENSIONS):
            return True
        return (mimetype or '').lower() in VALID_MIMETYPES

    def _read_upload_files(self, field_name):
        uploaded = request.httprequest.files.getlist(field_name)
        attachment_vals = []
        for item in uploaded:
            filename = item.filename or ''
            data = item.read()
            if not filename or not data:
                continue
            if not self._is_allowed_upload(
                filename, item.mimetype, len(data),
            ):
                return False, _(
                    'Only .xml, .pdf, .zip, images, .txt or Word files '
                    'of up to 20 MB are accepted.'
                )
            attachment_vals.append({
                'name': filename,
                'datas': base64.b64encode(data),
                'mimetype': item.mimetype,
            })
        return attachment_vals, False

    @http.route(
        ['/my/tus_facturas', '/my/tus_facturas/page/<int:page>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_tus_facturas(self, page=1, **kwargs):
        PurchaseOrder = request.env['purchase.order']
        domain = self._tus_facturas_domain()
        order_count = PurchaseOrder.search_count(domain)
        pager = portal_pager(
            url='/my/tus_facturas',
            total=order_count,
            page=page,
            step=self._items_per_page,
        )
        orders = PurchaseOrder.search(
            domain,
            order='date_order desc, id desc',
            limit=self._items_per_page,
            offset=pager['offset'],
        )
        values = self._prepare_portal_layout_values()
        values.update({
            'page_name': 'tus_facturas',
            'orders': orders,
            'pager': pager,
            'error_message': kwargs.get('error'),
            'success_message': kwargs.get('success'),
            'default_url': '/my/tus_facturas',
            'tus_facturas_order': False,
        })
        return request.render(
            'bo_supplier_automation_extended.portal_tus_facturas',
            values,
        )

    @http.route(
        ['/my/tus_facturas/<int:order_id>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_tus_facturas_order(self, order_id, **kwargs):
        try:
            order = self._document_check_access('purchase.order', order_id)
        except (AccessError, MissingError):
            return self._redirect_list(
                error=_('You do not have access to that purchase order.'),
            )
        order = order.sudo()
        values = self._prepare_portal_layout_values()
        values.update({
            'page_name': 'tus_facturas',
            'order': order,
            'tus_facturas_order': order,
            'error_message': kwargs.get('error'),
            'success_message': kwargs.get('success'),
            'requires_social_security': order._portal_requires_social_security_support(),
            'smmlv_amount': order._portal_smmlv_amount(),
            'main_document_accept': MAIN_DOCUMENT_ACCEPT,
            'social_security_accept': SOCIAL_SECURITY_ACCEPT,
        })
        return request.render(
            'bo_supplier_automation_extended.portal_tus_facturas_order',
            values,
        )

    @http.route(
        ['/my/tus_facturas/<int:order_id>/upload'],
        type='http',
        auth='user',
        website=True,
        methods=['POST'],
        csrf=True,
    )
    def portal_tus_facturas_upload(self, order_id, **post):
        try:
            order = self._document_check_access('purchase.order', order_id)
        except (AccessError, MissingError):
            return self._redirect_list(
                error=_('You do not have access to that purchase order.'),
            )
        order = order.sudo()
        order._compute_portal_bill_log()
        if not order.portal_bill_can_upload:
            return self._redirect_order(
                order,
                error=_('This order does not accept a new vendor bill or support document.'),
            )

        attachment_vals, error = self._read_upload_files('attachment')
        if error:
            return self._redirect_order(order, error=error)
        if not attachment_vals:
            return self._redirect_order(
                order,
                error=_(
                    'Please attach at least one vendor bill / support document '
                    '(.xml, .pdf, .zip, image, .txt or Word).'
                ),
            )

        social_vals, social_error = self._read_upload_files(
            'social_security_attachment',
        )
        if social_error:
            return self._redirect_order(order, error=social_error)

        requires_social = order._portal_requires_social_security_support()
        if requires_social and not social_vals:
            return self._redirect_order(
                order,
                error=_(
                    'Social security support is mandatory because the purchase '
                    'order amount exceeds the current SMMLV (%(smmlv)s).'
                ) % {'smmlv': '%.0f' % order._portal_smmlv_amount()},
            )

        for vals in social_vals:
            vals['description'] = _('Social security support')
            vals['name'] = _('Social security - %s') % (vals.get('name') or 'file')

        try:
            log = request.env['bo.supplier.automation.mail.log'].sudo().create_from_portal_purchase(
                order,
                attachment_vals + social_vals,
                user=request.env.user,
            )
        except UserError as exc:
            return self._redirect_order(order, error=exc.args[0] if exc.args else str(exc))
        except Exception:
            _logger.exception(
                'Portal bill upload failed for purchase order %s', order.id,
            )
            return self._redirect_order(
                order,
                error=_(
                    'The document could not be processed. Try again or contact '
                    'your buyer.'
                ),
            )

        log.invalidate_recordset()
        if log.state == 'failed':
            return self._redirect_order(
                order,
                error=log.fail_description or _('The document could not be processed.'),
            )
        if log.state == 'processed':
            return self._redirect_order(
                order,
                success=_(
                    'Document processed. The vendor bill or support document '
                    'was created.'
                ),
            )
        return self._redirect_order(
            order,
            success=_('Document received. It will be processed shortly.'),
        )

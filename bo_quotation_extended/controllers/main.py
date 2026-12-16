# -*- coding: utf-8 -*-

import base64
import logging
import mimetypes
import re

from odoo import _, http
from odoo.http import request

_logger = logging.getLogger(__name__)

CTA_STYLE_TEMPLATE = """
<style id="bo-quotation-cta-style">
  .bo-quotation-cta-bar {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 2147483646;
    display: flex;
    gap: 12px;
    justify-content: center;
    align-items: center;
    flex-wrap: wrap;
    padding: 14px 18px;
    background: %(bar_bg_rgba)s;
    color: #fff;
    font-family: Inter, system-ui, sans-serif;
    box-shadow: 0 -8px 28px rgba(0,0,0,.25);
  }
  .bo-quotation-cta-bar a {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    text-decoration: none;
    border-radius: 999px;
    padding: 10px 18px;
    font-weight: 600;
    font-size: 14px;
  }
  .bo-quotation-cta-bar .bo-cta-primary {
    background: %(primary)s;
    color: %(primary_text)s;
  }
  .bo-quotation-cta-bar .bo-cta-secondary {
    background: transparent;
    color: #fff;
    border: 1px solid rgba(255,255,255,.35);
  }
  body { padding-bottom: 84px !important; }
</style>
"""


class QuotationHtmlController(http.Controller):

    def _get_order_by_token(self, token):
        if not token:
            return request.env['sale.order']
        order = request.env['sale.order'].sudo().search([
            ('quotation_html_token', '=', token),
            ('quotation_html_state', '=', 'ready'),
        ], limit=1)
        if not order:
            return order
        if order.state in ('cancel',):
            return request.env['sale.order']
        return order

    def _get_cta_style(self, order):
        company = order.company_id.sudo()
        colors = company.get_quotation_html_cta_colors()
        return CTA_STYLE_TEMPLATE % colors

    def _inject_cta(self, html_text, order):
        portal_url = order._get_quotation_html_portal_url()
        bar = (
            '<div class="bo-quotation-cta-bar" role="region" '
            'aria-label="%(aria)s">'
            '<a class="bo-cta-secondary" href="%(url)s" target="_blank" rel="noopener">'
            '%(view)s</a>'
            '<a class="bo-cta-primary" href="%(url)s" target="_blank" rel="noopener">'
            '%(accept)s</a>'
            '</div>'
        ) % {
            'aria': _('Quotation actions'),
            'url': portal_url,
            'view': _('View quotation in Odoo'),
            'accept': _('Accept quotation in Odoo'),
        }
        injection = self._get_cta_style(order) + bar
        if re.search(r'</body\s*>', html_text, flags=re.IGNORECASE):
            return re.sub(
                r'</body\s*>',
                injection + '</body>',
                html_text,
                count=1,
                flags=re.IGNORECASE,
            )
        return html_text + injection

    def _make_file_response(self, content, mimetype, filename=None):
        headers = [
            ('Content-Type', mimetype or 'application/octet-stream'),
            ('X-Content-Type-Options', 'nosniff'),
            ('Cache-Control', 'public, max-age=300'),
        ]
        if filename and not str(mimetype).startswith('text/html'):
            headers.append((
                'Content-Disposition',
                'inline; filename="%s"' % filename.replace('"', ''),
            ))
        return request.make_response(content, headers=headers)

    @http.route(
        ['/quotation/<string:token>', '/quotation/<string:token>/'],
        type='http',
        auth='public',
        website=False,
        sitemap=False,
        csrf=False,
    )
    def quotation_html_index(self, token, **kwargs):
        order = self._get_order_by_token(token)
        if not order:
            return request.not_found()
        entry = order.quotation_html_entry or 'index.html'
        attachment = order.get_quotation_html_asset(entry)
        if not attachment or not attachment.datas:
            return request.not_found()
        raw = base64.b64decode(attachment.datas)
        try:
            html_text = raw.decode('utf-8')
        except UnicodeDecodeError:
            html_text = raw.decode('latin-1', errors='replace')
        html_text = self._inject_cta(html_text, order)
        return self._make_file_response(
            html_text.encode('utf-8'),
            'text/html; charset=utf-8',
            filename=entry,
        )

    @http.route(
        ['/quotation/<string:token>/<path:asset_path>'],
        type='http',
        auth='public',
        website=False,
        sitemap=False,
        csrf=False,
    )
    def quotation_html_asset(self, token, asset_path, **kwargs):
        order = self._get_order_by_token(token)
        if not order:
            return request.not_found()
        path = (asset_path or '').replace('\\', '/').lstrip('/')
        if not path or '..' in path.split('/'):
            return request.not_found()

        # If someone hits the entry HTML via path, inject CTA too
        attachment = order.get_quotation_html_asset(path)
        if not attachment or not attachment.datas:
            return request.not_found()

        raw = base64.b64decode(attachment.datas)
        mimetype = attachment.mimetype or mimetypes.guess_type(path)[0] or (
            'application/octet-stream'
        )
        if path.lower().endswith(('.html', '.htm')):
            try:
                html_text = raw.decode('utf-8')
            except UnicodeDecodeError:
                html_text = raw.decode('latin-1', errors='replace')
            html_text = self._inject_cta(html_text, order)
            return self._make_file_response(
                html_text.encode('utf-8'),
                'text/html; charset=utf-8',
                filename=path,
            )
        return self._make_file_response(raw, mimetype, filename=path.split('/')[-1])

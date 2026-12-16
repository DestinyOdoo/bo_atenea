# -*- coding: utf-8 -*-

from odoo import _, models


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    def generate_email(self, res_ids, fields=None):
        result = super().generate_email(res_ids, fields)
        if self.model != 'sale.order':
            return result

        multi_mode = True
        if isinstance(res_ids, int):
            res_ids = [res_ids]
            multi_mode = False

        orders = self.env['sale.order'].browse(res_ids)
        for order in orders:
            if order.quotation_html_state != 'ready' or not order.quotation_html_url:
                continue
            values = result[order.id] if multi_mode else result
            body = values.get('body_html') or values.get('body') or ''
            if order.quotation_html_url in body:
                continue
            colors = order.company_id.sudo().get_quotation_html_cta_colors()
            block = (
                '<div style="margin:16px 0;padding:14px 16px;border:1px solid #e3e3e3;'
                'border-radius:10px;background:#fafafa;">'
                '<p style="margin:0 0 8px 0;font-family:Arial,sans-serif;font-size:14px;">'
                '<strong>%(title)s</strong></p>'
                '<p style="margin:0;font-family:Arial,sans-serif;font-size:14px;">'
                '<a href="%(url)s" target="_blank" rel="noopener" '
                'style="display:inline-block;padding:10px 18px;border-radius:999px;'
                'background:%(primary)s;color:%(primary_text)s;text-decoration:none;'
                'font-weight:600;">%(label)s</a></p>'
                '</div>'
            ) % {
                'title': _('Interactive HTML proposal'),
                'url': order.quotation_html_url,
                'label': _('Open interactive proposal'),
                'primary': colors['primary'],
                'primary_text': colors['primary_text'],
            }
            if 'body_html' in values:
                values['body_html'] = body + block
            elif 'body' in values:
                values['body'] = body + block
            else:
                values['body_html'] = body + block
        return result

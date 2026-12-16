# -*- coding: utf-8 -*-

import re

from odoo import api, fields, models

DEFAULT_CTA_PRIMARY = '#abff46'
DEFAULT_CTA_PRIMARY_TEXT = '#111111'
DEFAULT_CTA_BAR_BG = 'rgba(17, 17, 17, 0.94)'
_HEX_COLOR_RE = re.compile(r'^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$')


class ResCompany(models.Model):
    _inherit = 'res.company'

    quotation_html_cta_primary_color = fields.Char(
        string='Quotation CTA primary color',
        default=DEFAULT_CTA_PRIMARY,
        help='Background color of the primary button that opens the Odoo quotation '
             '(Accept). Used on the public HTML proposal for this company.',
    )
    quotation_html_cta_primary_text_color = fields.Char(
        string='Quotation CTA primary text color',
        default=DEFAULT_CTA_PRIMARY_TEXT,
        help='Text color of the primary CTA button on the public HTML proposal.',
    )
    quotation_html_cta_bar_bg_color = fields.Char(
        string='Quotation CTA bar background',
        default='#111111',
        help='Background color of the bottom action bar on the public HTML proposal.',
    )

    @api.model
    def _sanitize_css_color(self, value, fallback):
        """Allow #RGB / #RRGGBB only (safe for CSS injection)."""
        color = (value or '').strip()
        if _HEX_COLOR_RE.match(color):
            return color.lower() if len(color) == 7 else self._expand_short_hex(color)
        return fallback

    @api.model
    def _expand_short_hex(self, color):
        raw = color.lstrip('#')
        if len(raw) != 3:
            return color.lower()
        return '#%s' % ''.join(ch * 2 for ch in raw).lower()

    def get_quotation_html_cta_colors(self):
        """Return sanitized CTA colors for the public HTML bar."""
        self.ensure_one()
        primary = self._sanitize_css_color(
            self.quotation_html_cta_primary_color, DEFAULT_CTA_PRIMARY,
        )
        primary_text = self._sanitize_css_color(
            self.quotation_html_cta_primary_text_color, DEFAULT_CTA_PRIMARY_TEXT,
        )
        bar_bg = self._sanitize_css_color(
            self.quotation_html_cta_bar_bg_color, '#111111',
        )
        return {
            'primary': primary,
            'primary_text': primary_text,
            'bar_bg': bar_bg,
            'bar_bg_rgba': self._hex_to_rgba(bar_bg, 0.94),
        }

    @api.model
    def _hex_to_rgba(self, hex_color, alpha=0.94):
        color = self._sanitize_css_color(hex_color, '#111111').lstrip('#')
        if len(color) != 6:
            return DEFAULT_CTA_BAR_BG
        r = int(color[0:2], 16)
        g = int(color[2:4], 16)
        b = int(color[4:6], 16)
        return 'rgba(%s, %s, %s, %s)' % (r, g, b, alpha)

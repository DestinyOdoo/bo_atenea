# -*- coding: utf-8 -*-

import base64
import io
import logging
import mimetypes
import os
import re
import secrets
import zipfile

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {
    '.html', '.htm', '.css', '.js', '.mjs',
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico',
    '.woff', '.woff2', '.ttf', '.eot', '.otf',
    '.pdf', '.json', '.map', '.txt',
}
IGNORE_NAME_PARTS = ('__macosx', '.ds_store', 'thumbs.db')
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_FILES = 500


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    quotation_html_zip = fields.Binary(
        string='HTML Package (ZIP)',
        attachment=True,
        help='ZIP with HTML entry (index.html or a single HTML file) and relative assets.',
    )
    quotation_html_zip_filename = fields.Char(string='ZIP Filename')
    quotation_html_token = fields.Char(
        string='HTML Public Token',
        copy=False,
        index=True,
        readonly=True,
    )
    quotation_html_entry = fields.Char(
        string='HTML Entry Path',
        copy=False,
        readonly=True,
    )
    quotation_html_url = fields.Char(
        string='Public HTML URL',
        compute='_compute_quotation_html_url',
    )
    quotation_html_state = fields.Selection(
        selection=[
            ('empty', 'Empty'),
            ('ready', 'Ready'),
            ('error', 'Error'),
        ],
        string='HTML Package Status',
        default='empty',
        copy=False,
        readonly=True,
    )
    quotation_html_error = fields.Text(
        string='HTML Package Error',
        copy=False,
        readonly=True,
    )
    quotation_html_attachment_ids = fields.Many2many(
        'ir.attachment',
        string='HTML Assets',
        compute='_compute_quotation_html_attachment_ids',
        readonly=True,
    )

    _sql_constraints = [
        (
            'quotation_html_token_uniq',
            'unique(quotation_html_token)',
            'The quotation HTML token must be unique.',
        ),
    ]

    @api.depends('quotation_html_state', 'quotation_html_token')
    def _compute_quotation_html_attachment_ids(self):
        Attachment = self.env['ir.attachment'].sudo()
        for order in self:
            if not order.id:
                order.quotation_html_attachment_ids = Attachment
                continue
            order.quotation_html_attachment_ids = Attachment.search([
                ('res_model', '=', 'sale.order'),
                ('res_id', '=', order.id),
                ('is_quotation_html_asset', '=', True),
            ])


    @api.depends('quotation_html_token')
    def _compute_quotation_html_url(self):
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        for order in self:
            if order.quotation_html_token:
                order.quotation_html_url = '%s/quotation/%s/' % (
                    base, order.quotation_html_token,
                )
            else:
                order.quotation_html_url = False

    def _get_quotation_html_attachments(self):
        self.ensure_one()
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'sale.order'),
            ('res_id', '=', self.id),
            ('is_quotation_html_asset', '=', True),
        ])

    def _clear_quotation_html_package(self):
        for order in self:
            attachments = order._get_quotation_html_attachments()
            if attachments:
                attachments.unlink()
            order.write({
                'quotation_html_token': False,
                'quotation_html_entry': False,
                'quotation_html_state': 'empty',
                'quotation_html_error': False,
            })

    @api.model
    def _quotation_html_normalize_member(self, name):
        """Return sanitized relative path or False if ignored/invalid."""
        if not name or name.endswith('/'):
            return False
        # ZIP may use backslashes
        path = name.replace('\\', '/')
        path = path.lstrip('/')
        lowered = path.lower()
        if any(part in lowered for part in IGNORE_NAME_PARTS):
            return False
        # Zip Slip / absolute
        if path.startswith('/') or re.match(r'^[a-zA-Z]:', path):
            raise UserError(_('Invalid path inside ZIP: %s') % name)
        parts = []
        for part in path.split('/'):
            if part in ('', '.'):
                continue
            if part == '..':
                raise UserError(_('Invalid path inside ZIP (Zip Slip): %s') % name)
            parts.append(part)
        if not parts:
            return False
        rel = '/'.join(parts)
        ext = os.path.splitext(rel)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise UserError(_(
                'File type not allowed in quotation HTML package: %s'
            ) % rel)
        return rel

    @api.model
    def _quotation_html_strip_single_root(self, paths):
        """If all files share a single top folder, strip it."""
        tops = set()
        for path in paths:
            tops.add(path.split('/', 1)[0])
        if len(tops) == 1:
            root = next(iter(tops))
            # Only strip if it looks like a directory prefix used by all
            stripped = []
            for path in paths:
                if '/' not in path:
                    return paths
                stripped.append(path.split('/', 1)[1])
            return stripped
        return paths

    @api.model
    def _quotation_html_resolve_entry(self, relative_paths):
        """Pick index.html or the single root HTML file."""
        root_html = []
        for path in relative_paths:
            if '/' in path:
                continue
            lower = path.lower()
            if lower in ('index.html', 'index.htm'):
                return path
            if lower.endswith(('.html', '.htm')):
                root_html.append(path)
        if len(root_html) == 1:
            return root_html[0]
        if root_html:
            return sorted(root_html, key=lambda p: p.lower())[0]
        # Fallback: any html in package
        all_html = sorted(
            [p for p in relative_paths if p.lower().endswith(('.html', '.htm'))],
            key=lambda p: (p.count('/'), p.lower()),
        )
        if all_html:
            return all_html[0]
        raise UserError(_(
            'The ZIP must contain an index.html or at least one HTML file.'
        ))

    def action_process_quotation_html_zip(self):
        """Extract uploaded ZIP into attachments and publish a public token URL."""
        for order in self:
            if not order.quotation_html_zip:
                raise UserError(_('Please upload a ZIP file first.'))
            try:
                order._process_quotation_html_zip()
            except UserError as exc:
                order.write({
                    'quotation_html_state': 'error',
                    'quotation_html_error': str(exc),
                    'quotation_html_token': False,
                    'quotation_html_entry': False,
                })
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('HTML package'),
                        'message': str(exc),
                        'type': 'danger',
                        'sticky': True,
                    },
                }
            except Exception as exc:
                _logger.exception(
                    'Failed processing quotation HTML ZIP for order %s', order.id,
                )
                order.write({
                    'quotation_html_state': 'error',
                    'quotation_html_error': str(exc),
                    'quotation_html_token': False,
                    'quotation_html_entry': False,
                })
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('HTML package'),
                        'message': _(
                            'Could not process the ZIP package: %s'
                        ) % exc,
                        'type': 'danger',
                        'sticky': True,
                    },
                }
        return True

    def _process_quotation_html_zip(self):
        self.ensure_one()
        raw = base64.b64decode(self.quotation_html_zip)
        if len(raw) > MAX_ZIP_BYTES:
            raise UserError(_(
                'The ZIP file exceeds the maximum size of %s MB.'
            ) % (MAX_ZIP_BYTES // (1024 * 1024)))

        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile as exc:
            raise UserError(_('The uploaded file is not a valid ZIP.')) from exc

        with zf:
            members = [info for info in zf.infolist() if not info.is_dir()]
            if len(members) > MAX_FILES:
                raise UserError(_(
                    'The ZIP contains too many files (max %s).'
                ) % MAX_FILES)

            normalized = []
            for info in members:
                rel = self._quotation_html_normalize_member(info.filename)
                if not rel:
                    continue
                normalized.append((info, rel))

            if not normalized:
                raise UserError(_('No valid files found inside the ZIP.'))

            rel_paths = [rel for _info, rel in normalized]
            stripped_paths = self._quotation_html_strip_single_root(rel_paths)
            # Map original rel -> stripped rel
            path_map = dict(zip(rel_paths, stripped_paths))
            final_pairs = []
            for info, rel in normalized:
                final_pairs.append((info, path_map[rel]))

            entry = self._quotation_html_resolve_entry(
                [rel for _info, rel in final_pairs]
            )

            # Replace previous package
            self._get_quotation_html_attachments().unlink()
            token = self.quotation_html_token or secrets.token_urlsafe(24)

            Attachment = self.env['ir.attachment'].sudo()
            for info, rel in final_pairs:
                data = zf.read(info)
                mimetype = mimetypes.guess_type(rel)[0] or 'application/octet-stream'
                if rel.lower().endswith(('.html', '.htm')):
                    mimetype = 'text/html; charset=utf-8'
                Attachment.create({
                    'name': rel,
                    'datas': base64.b64encode(data),
                    'res_model': 'sale.order',
                    'res_id': self.id,
                    'type': 'binary',
                    'mimetype': mimetype,
                    'is_quotation_html_asset': True,
                    'quotation_html_path': rel,
                })

            self.write({
                'quotation_html_token': token,
                'quotation_html_entry': entry,
                'quotation_html_state': 'ready',
                'quotation_html_error': False,
            })
            self.message_post(
                body=_(
                    'HTML quotation package processed. Public URL: '
                    '<a href="%(url)s" target="_blank">%(url)s</a>'
                ) % {'url': self.quotation_html_url},
                subtype_xmlid='mail.mt_note',
            )

    def action_open_quotation_html_preview(self):
        self.ensure_one()
        if self.quotation_html_state != 'ready' or not self.quotation_html_url:
            raise UserError(_(
                'Process a valid ZIP package before opening the preview.'
            ))
        return {
            'type': 'ir.actions.act_url',
            'url': self.quotation_html_url,
            'target': 'new',
        }

    def action_clear_quotation_html_package(self):
        self._clear_quotation_html_package()
        self.write({
            'quotation_html_zip': False,
            'quotation_html_zip_filename': False,
        })
        return True

    def _get_quotation_html_portal_url(self):
        """Portal URL for this quotation (view / accept)."""
        self.ensure_one()
        self.sudo()._portal_ensure_token()
        base = self.get_base_url().rstrip('/')
        return '%s/my/orders/%s?access_token=%s' % (
            base, self.id, self.access_token,
        )

    def get_quotation_html_asset(self, relative_path):
        """Return attachment for a relative path inside the package."""
        self.ensure_one()
        path = (relative_path or '').replace('\\', '/').lstrip('/')
        if not path or '..' in path.split('/'):
            return self.env['ir.attachment']
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'sale.order'),
            ('res_id', '=', self.id),
            ('is_quotation_html_asset', '=', True),
            ('quotation_html_path', '=', path),
        ], limit=1)

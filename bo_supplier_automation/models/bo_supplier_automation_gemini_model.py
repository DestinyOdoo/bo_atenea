# -*- coding: utf-8 -*-

import logging

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .gemini_utils import (
    DEFAULT_GEMINI_MODEL,
    FALLBACK_GEMINI_MODEL_SELECTION,
    resolve_gemini_model,
)

_logger = logging.getLogger(__name__)

GEMINI_LIST_MODELS_URL = (
    'https://generativelanguage.googleapis.com/v1beta/models'
)
# Prefer generation models; skip embeddings / AQA / etc.
SUPPORTED_METHODS = {'generateContent'}
# Still listed by some projects but rejected for new API keys (404 NOT_FOUND).
FORCE_INACTIVE_TECHNICAL_NAMES = {
    'gemini-1.5-flash',
    'gemini-1.5-flash-8b',
    'gemini-2.0-flash',
    'gemini-2.0-flash-lite',
    'gemini-2.5-flash-lite',
}


class BoSupplierAutomationGeminiModel(models.Model):
    _name = 'bo.supplier.automation.gemini.model'
    _description = 'Gemini Model Catalog'
    _order = 'sequence, name, technical_name'

    name = fields.Char(string='Display Name', required=True, translate=True)
    technical_name = fields.Char(
        string='Technical Name',
        required=True,
        index=True,
        help='API model id without the models/ prefix, e.g. gemini-3.5-flash-lite.',
    )
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    description = fields.Text(string='Description')
    supports_generate_content = fields.Boolean(
        string='Supports generateContent',
        default=True,
    )
    last_sync = fields.Datetime(string='Last Sync', readonly=True)
    synced_from_api = fields.Boolean(
        string='Synced from API',
        default=False,
        readonly=True,
        help='True when this row was created or refreshed by Update Gemini Models.',
    )

    _sql_constraints = [
        (
            'technical_name_uniq',
            'unique(technical_name)',
            'The Gemini technical model name must be unique.',
        ),
    ]

    @api.model
    def get_selection(self):
        """Active models for Settings Selection; fallback to built-in list."""
        records = self.sudo().search([
            ('active', '=', True),
            ('supports_generate_content', '=', True),
        ])
        if records:
            return [(rec.technical_name, rec.name) for rec in records]
        return list(FALLBACK_GEMINI_MODEL_SELECTION)

    @api.model
    def get_valid_technical_names(self):
        records = self.sudo().search([
            ('active', '=', True),
            ('supports_generate_content', '=', True),
        ])
        if records:
            return set(records.mapped('technical_name'))
        return {value for value, _label in FALLBACK_GEMINI_MODEL_SELECTION}

    @api.model
    def resolve_stored_model(self, stored_model):
        return resolve_gemini_model(
            stored_model,
            valid_models=self.get_valid_technical_names(),
        )

    @api.model
    def _get_api_key(self):
        return (
            self.env['ir.config_parameter'].sudo().get_param(
                'bo_supplier_automation.gemini_api_key',
            ) or ''
        ).strip()

    @api.model
    def _fetch_models_from_api(self, api_key):
        """Call Google listModels; return list of dicts with technical_name, etc."""
        models = []
        page_token = None
        timeout = int(
            self.env['ir.config_parameter'].sudo().get_param(
                'bo_supplier_automation.gemini_timeout', '240',
            ) or 240,
        )
        timeout = max(timeout, 30)
        while True:
            params = {'key': api_key, 'pageSize': 100}
            if page_token:
                params['pageToken'] = page_token
            try:
                response = requests.get(
                    GEMINI_LIST_MODELS_URL,
                    params=params,
                    timeout=timeout,
                )
            except requests.RequestException as exc:
                raise UserError(
                    _('Could not reach Gemini listModels: %s') % exc
                ) from exc
            if response.status_code >= 400:
                raise UserError(
                    _('Gemini listModels failed (%(code)s): %(body)s') % {
                        'code': response.status_code,
                        'body': (response.text or '')[:800],
                    },
                )
            payload = response.json() or {}
            for item in payload.get('models') or []:
                raw_name = (item.get('name') or '').strip()
                if not raw_name:
                    continue
                technical = raw_name.split('/', 1)[-1]
                methods = set(item.get('supportedGenerationMethods') or [])
                if not (methods & SUPPORTED_METHODS):
                    continue
                if not technical.startswith('gemini'):
                    continue
                models.append({
                    'technical_name': technical,
                    'name': item.get('displayName') or technical,
                    'description': item.get('description') or '',
                    'supports_generate_content': 'generateContent' in methods,
                })
            page_token = payload.get('nextPageToken')
            if not page_token:
                break
        return models

    @api.model
    def action_sync_from_api(self):
        """Refresh catalog from Gemini listModels. Activate new, deactivate stale."""
        api_key = self._get_api_key()
        if not api_key:
            raise UserError(_(
                'Configure the Gemini API Key in Settings → Accounting → '
                'Supplier Automation before updating models.',
            ))
        remote = self._fetch_models_from_api(api_key)
        if not remote:
            raise UserError(_(
                'Gemini returned no generateContent models. Check the API key '
                'and Google AI availability for this project.',
            ))
        now = fields.Datetime.now()
        Model = self.sudo()
        remote_by_tech = {row['technical_name']: row for row in remote}
        existing = Model.with_context(active_test=False).search([])
        existing_by_tech = {rec.technical_name: rec for rec in existing}

        created = updated = reactivated = 0
        for technical, row in remote_by_tech.items():
            force_inactive = technical in FORCE_INACTIVE_TECHNICAL_NAMES
            vals = {
                'name': row['name'],
                'description': row['description'],
                'supports_generate_content': row['supports_generate_content'],
                'active': not force_inactive,
                'last_sync': now,
                'synced_from_api': True,
            }
            if force_inactive and not (row.get('description') or '').strip():
                vals['description'] = _(
                    'Deprecated for new Google AI projects. Prefer a Gemini 3.5 model.'
                )
            record = existing_by_tech.get(technical)
            if record:
                was_inactive = not record.active
                record.write(vals)
                updated += 1
                if was_inactive and not force_inactive:
                    reactivated += 1
            else:
                sequence = 50
                if 'lite' in technical:
                    sequence = 20
                elif 'flash' in technical and 'pro' not in technical:
                    sequence = 10
                elif 'pro' in technical:
                    sequence = 30
                if force_inactive:
                    sequence = 90
                Model.create({
                    **vals,
                    'technical_name': technical,
                    'sequence': sequence,
                })
                created += 1

        deactivated = 0
        for technical, record in existing_by_tech.items():
            if technical in remote_by_tech:
                continue
            if record.active:
                record.write({
                    'active': False,
                    'last_sync': now,
                })
                deactivated += 1

        params = self.env['ir.config_parameter'].sudo()
        current = params.get_param('bo_supplier_automation.gemini_model')
        resolved = self.resolve_stored_model(current)
        if current != resolved:
            params.set_param('bo_supplier_automation.gemini_model', resolved)
            _logger.info(
                'Gemini model setting migrated %s → %s after catalog sync',
                current, resolved,
            )

        message = _(
            'Gemini models updated.\n'
            'Created: %(created)s\n'
            'Updated: %(updated)s (reactivated: %(reactivated)s)\n'
            'Deactivated (no longer returned by API): %(deactivated)s\n'
            'Active model in settings: %(model)s'
        ) % {
            'created': created,
            'updated': updated,
            'reactivated': reactivated,
            'deactivated': deactivated,
            'model': resolved,
        }
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Gemini Models'),
                'message': message,
                'type': 'success',
                'sticky': True,
                'next': {
                    'type': 'ir.actions.act_window',
                    'name': _('Gemini Models'),
                    'res_model': 'bo.supplier.automation.gemini.model',
                    'view_mode': 'tree,form',
                    'target': 'current',
                },
            },
        }

    @api.model
    def _ensure_seed_models(self):
        """Create fallback rows when the catalog is empty (install / first open)."""
        Model = self.sudo()
        if Model.with_context(active_test=False).search_count([]):
            return
        for index, (technical, label) in enumerate(FALLBACK_GEMINI_MODEL_SELECTION):
            Model.create({
                'name': label,
                'technical_name': technical,
                'sequence': (index + 1) * 10,
                'active': True,
                'supports_generate_content': True,
                'synced_from_api': False,
            })

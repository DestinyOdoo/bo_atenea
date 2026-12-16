# -*- coding: utf-8 -*-

import base64
import logging

from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

AUTO_DIAN_ACK_PARAM = 'bo_supplier_automation.auto_dian_ack'
AUTO_DIAN_ACK_VALIDATE_PARAM = 'bo_supplier_automation.auto_dian_ack_validate'


class BoSupplierAutomationJorelsService:
    """DIAN acknowledgment helpers via l10n_co_edi_jorels.

    Automated intake only creates and validates the first supplier RADIAN
    event: **030 Acuse de recibo**. It never creates 032/033/034 (those are
    left for the accountant via Jorels ``create_radian_default_events``).
    """

    # l10n_co_edi_jorels.events.csv id=3 → code 030
    ACK_EVENT_ID = 3
    ACK_EVENT_CODE = '030'

    def __init__(self, env):
        self.env = env

    def _get_param(self, key, default=None):
        return self.env['ir.config_parameter'].sudo().get_param(key, default)

    def is_enabled(self):
        """Create RADIAN 030 automatically when processing electronic invoices."""
        return self._get_param(AUTO_DIAN_ACK_PARAM, 'True') == 'True'

    def is_auto_validate_enabled(self):
        """Post and send the RADIAN 030 to DIAN automatically."""
        return self._get_param(AUTO_DIAN_ACK_VALIDATE_PARAM, 'False') == 'True'

    def process_acknowledgment(self, move, parsed_data, xml_content=None):
        """Create RADIAN 030; optionally post/validate.

        Returns:
            'success' — posted and accepted by DIAN
            'pending' — created in draft (auto-validate off)
            'failed' — creation or DIAN validation failed
        """
        if not self.is_enabled():
            return 'success'

        company = move.company_id
        if not company.ei_enable:
            _logger.info(
                'Skipping DIAN ack for move %s: EDI not enabled on company.',
                move.id,
            )
            return 'success'

        # Always operate in the invoice company (not the user/cron company).
        move = move.with_company(company).sudo()

        move_vals = {}
        if xml_content:
            move_vals['ei_attached_document_base64_bytes'] = base64.b64encode(
                xml_content,
            )
        if parsed_data.get('cufe'):
            move_vals['ei_uuid'] = parsed_data['cufe']
        if move_vals:
            move.write(move_vals)

        if not move.ei_uuid:
            move.get_uuid_from_nimbus()

        if not move.ei_uuid:
            self._set_manual_review(
                move,
                _('CUFE/UUID not available for DIAN acknowledgment.'),
            )
            return 'failed'

        radian = self._get_or_create_ack_radian(move)
        if not radian:
            self._set_manual_review(
                move,
                _('Could not create RADIAN event 030 (receipt acknowledgment).'),
            )
            return 'failed'

        radian = radian.with_company(company).sudo()

        if not self.is_auto_validate_enabled():
            move.write({
                'dian_ack_state': 'pending',
                'dian_ack_error': False,
            })
            move.message_post(
                body=_(
                    'DIAN receipt acknowledgment (event 030) created in '
                    '<b>draft</b>. Automatic validation is disabled; post and '
                    'validate it manually in Jorels / RADIAN.'
                ),
                subtype_xmlid='mail.mt_note',
            )
            return 'pending'

        try:
            if radian.state == 'draft':
                radian.action_post()
            radian.invalidate_recordset()
            if radian.state == 'posted' and not radian.edi_is_valid:
                radian.validate_dian()
            radian.invalidate_recordset()
        except UserError as exc:
            self._set_manual_review(move, str(exc))
            return 'failed'
        except Exception as exc:
            _logger.exception('DIAN acknowledgment failed for move %s', move.id)
            self._set_manual_review(move, str(exc))
            return 'failed'

        if radian.edi_is_valid:
            move.write({
                'dian_ack_state': 'success',
                'dian_ack_error': False,
            })
            move.message_post(
                body=_(
                    'DIAN receipt acknowledgment (event 030) sent successfully. '
                    'No further RADIAN events (032/033) were created automatically.'
                ),
                subtype_xmlid='mail.mt_note',
            )
            return 'success'

        error_msg = (
            radian.edi_status_message
            or radian.edi_errors_messages
            or radian.edi_status_description
            or _('DIAN acknowledgment was rejected.')
        )
        self._set_manual_review(move, error_msg)
        return 'failed'

    def _ack_event(self):
        Event = self.env['l10n_co_edi_jorels.events'].sudo()
        event = Event.browse(self.ACK_EVENT_ID)
        if not event.exists():
            event = Event.search([('code', '=', self.ACK_EVENT_CODE)], limit=1)
        if not event:
            _logger.error(
                'RADIAN event %s (%s) not found in l10n_co_edi_jorels.events',
                self.ACK_EVENT_ID, self.ACK_EVENT_CODE,
            )
        return event

    def _get_or_create_ack_radian(self, move):
        """Ensure a single supplier event 030 exists for the move company."""
        event = self._ack_event()
        if not event:
            return self.env['l10n_co_edi_jorels.radian']

        company = move.company_id
        Radian = self.env['l10n_co_edi_jorels.radian'].sudo().with_company(company)
        radian = Radian.search([
            ('move_id', '=', move.id),
            ('event_id', '=', event.id),
            ('type', '=', 'supplier'),
        ], limit=1)
        if radian:
            return self._align_radian_company(radian, company)

        # Jorels defaults company_id / EDI env from env.company; force the
        # invoice company so multi-company intake does not post under the wrong NIT.
        vals = {
            'move_id': move.id,
            'event_id': event.id,
            'type': 'supplier',
            'company_id': company.id,
        }
        edi_env = self._edi_type_environment_for_company(company)
        if edi_env:
            vals['edi_type_environment'] = edi_env.id
        return Radian.create(vals)

    def _edi_type_environment_for_company(self, company):
        EnvType = self.env['l10n_co_edi_jorels.type_environments'].sudo()
        if not EnvType.search_count([]):
            self.env['res.company'].sudo().init_csv_data(
                'l10n_co_edi_jorels.l10n_co_edi_jorels.type_environments',
            )
        # id 1 = production, id 2 = test (same as Jorels radian defaults)
        return EnvType.browse(1 if company.is_not_test else 2)

    def _align_radian_company(self, radian, company):
        """Fix draft radians created under the wrong company (cron/user context)."""
        radian = radian.sudo()
        vals = {}
        if radian.company_id != company:
            if radian.state != 'draft':
                _logger.warning(
                    'RADIAN %s company (%s) differs from move company (%s) '
                    'but state is %s; cannot realign.',
                    radian.id,
                    radian.company_id.display_name,
                    company.display_name,
                    radian.state,
                )
            else:
                vals['company_id'] = company.id
                edi_env = self._edi_type_environment_for_company(company)
                if edi_env:
                    vals['edi_type_environment'] = edi_env.id
        if vals:
            radian.write(vals)
            radian.invalidate_recordset()
        return radian.with_company(company)

    def _set_manual_review(self, move, message):
        move.sudo().write({
            'state': 'manual_review',
            'dian_ack_state': 'failed',
            'dian_ack_error': message,
        })
        move.message_post(
            body=_(
                'DIAN acknowledgment failed. Document pending manual review.'
                '<br/>%s'
            ) % message,
            subtype_xmlid='mail.mt_note',
        )

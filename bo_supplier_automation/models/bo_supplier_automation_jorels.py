# -*- coding: utf-8 -*-

import base64
import logging

from odoo import _, fields
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class BoSupplierAutomationJorelsService:
    """DIAN acknowledgment helpers via l10n_co_edi_jorels."""

    ACK_EVENT_ID = 3  # Acuse de recibo (code 030)

    def __init__(self, env):
        self.env = env

    def _get_param(self, key, default=None):
        return self.env['ir.config_parameter'].sudo().get_param(key, default)

    def is_enabled(self):
        return self._get_param(
            'bo_supplier_automation.auto_dian_ack',
            'True',
        ) == 'True'

    def process_acknowledgment(self, move, parsed_data, xml_content=None):
        """Send DIAN receipt acknowledgment. Returns True on success."""
        if not self.is_enabled():
            return True

        company = move.company_id
        if not company.ei_enable:
            _logger.info(
                'Skipping DIAN ack for move %s: EDI not enabled on company.',
                move.id,
            )
            return True

        move_vals = {}
        if xml_content:
            move_vals['ei_attached_document_base64_bytes'] = base64.b64encode(
                xml_content,
            )
        if parsed_data.get('cufe'):
            move_vals['ei_uuid'] = parsed_data['cufe']
        if move_vals:
            move.sudo().write(move_vals)

        if not move.ei_uuid:
            move.sudo().get_uuid_from_nimbus()

        if not move.ei_uuid:
            self._set_manual_review(
                move,
                _('CUFE/UUID not available for DIAN acknowledgment.'),
            )
            return False

        Radian = self.env['l10n_co_edi_jorels.radian'].sudo()
        radian = Radian.search([
            ('move_id', '=', move.id),
            ('event_id', '=', self.ACK_EVENT_ID),
        ], limit=1)
        if not radian:
            radian = Radian.create({
                'move_id': move.id,
                'event_id': self.ACK_EVENT_ID,
                'type': 'supplier',
            })

        try:
            if radian.state == 'draft':
                radian.action_post()
            if radian.state == 'posted' and not radian.edi_is_valid:
                radian.validate_dian()
        except UserError as exc:
            self._set_manual_review(move, str(exc))
            return False
        except Exception as exc:
            _logger.exception('DIAN acknowledgment failed for move %s', move.id)
            self._set_manual_review(move, str(exc))
            return False

        if radian.edi_is_valid:
            move.sudo().write({
                'dian_ack_state': 'success',
                'dian_ack_error': False,
            })
            move.message_post(
                body=_(
                    'DIAN receipt acknowledgment (event 030) sent successfully.'
                ),
                subtype_xmlid='mail.mt_note',
            )
            return True

        error_msg = (
            radian.edi_status_message
            or radian.edi_errors_messages
            or radian.edi_status_description
            or _('DIAN acknowledgment was rejected.')
        )
        self._set_manual_review(move, error_msg)
        return False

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

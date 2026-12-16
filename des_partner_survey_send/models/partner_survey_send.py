# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PartnerSurveySend(models.Model):
    _name = 'partner.survey.send'
    _description = 'Partner Survey Send'
    _order = 'create_date desc'

    partner_id = fields.Many2one(
        'res.partner',
        string='Contact',
        required=True,
        ondelete='cascade',
        index=True
    )
    survey_user_input_id = fields.Many2one(
        'survey.user_input',
        string='Survey Answer',
        required=True,
        ondelete='restrict',
        help='Survey response; can be in progress or completed. Send email only when completed.'
    )
    survey_name = fields.Char(
        related='survey_user_input_id.survey_id.title',
        string='Survey',
        readonly=True
    )
    survey_input_state = fields.Selection(
        related='survey_user_input_id.state',
        string='Answer Status',
        readonly=True
    )
    state = fields.Selection(
        [
            ('pending', 'Pending to Send'),
            ('sent', 'Sent'),
        ],
        string='Status',
        default='pending',
        required=True,
        tracking=True
    )
    sent_date = fields.Datetime(
        string='Sent Date',
        readonly=True
    )

    _sql_constraints = [
        (
            'survey_user_input_unique',
            'UNIQUE(survey_user_input_id)',
            'Esta encuesta ya está asignada a otro contacto. Cada respuesta de encuesta solo puede asignarse a un contacto.',
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.survey_user_input_id:
                rec.survey_user_input_id.assigned = True
        return records

    def write(self, vals):
        if 'survey_user_input_id' in vals:
            for rec in self:
                old_input = rec.survey_user_input_id
                if old_input and old_input.id != vals.get('survey_user_input_id'):
                    old_input.assigned = False
        result = super().write(vals)
        if 'survey_user_input_id' in vals:
            for rec in self:
                if rec.survey_user_input_id:
                    rec.survey_user_input_id.assigned = True
        return result

    def unlink(self):
        sent = self.filtered(lambda r: r.state == 'sent')
        if sent:
            raise UserError(
                _('No se puede eliminar una solicitud ya enviada. Registros: %s')
                % ', '.join(str(s.id) for s in sent)
            )
        for rec in self:
            if rec.survey_user_input_id:
                rec.survey_user_input_id.assigned = False
        return super().unlink()

    def action_send(self):
        """Send survey to contact and set state to sent (only when survey is completed)."""
        for rec in self:
            # Actualizar la respuesta de encuesta con el contacto y email desde el que se ejecuta
            rec.survey_user_input_id.write({
                'partner_id': rec.partner_id.id,
                'email': rec.partner_id.email or False,
            })
            if rec.state == 'sent':
                continue
            if rec.survey_user_input_id.state != 'done':
                raise UserError(
                    _('Survey must be completed before sending. Current status: %s.')
                    % rec.survey_user_input_id.state
                )
            if not rec.partner_id.email:
                raise UserError(_('Contact %s has no email.') % rec.partner_id.name)
            success = rec.partner_id._send_completed_survey_email(
                user_input=rec.survey_user_input_id
            )
            if success:
                rec.write({
                    'state': 'sent',
                    'sent_date': fields.Datetime.now(),
                })

    def action_reset_to_pending(self):
        """Change state back to pending"""
        self.write({
            'state': 'pending',
            'sent_date': False,
        })

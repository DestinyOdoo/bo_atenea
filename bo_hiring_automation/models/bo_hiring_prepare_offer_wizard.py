# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoHiringPrepareOfferWizard(models.TransientModel):
    _name = 'bo.hiring.prepare.offer.wizard'
    _description = 'Prepare Hiring Offer'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
    )
    choose_template_manually = fields.Boolean(
        string='Escoger plantilla manualmente',
        default=False,
        help='Marque esta opción solo si desea usar una plantilla Sign distinta '
             'a la carta de oferta Destiny.',
    )
    template_id = fields.Many2one(
        'sign.template',
        string='Offer Sign template',
        required=False,
        help='Plantilla Sign alternativa. Si no se elige, se construye la carta '
             'Destiny. El postulante recibe un correo corto con el enlace de firma.',
    )
    signer_user_id = fields.Many2one(
        'res.users',
        string='Company signer',
        required=True,
        domain="[('share', '=', False), ('active', '=', True)]",
        default=lambda self: self.env.user,
        help='Internal user who signs the offer with the applicant.',
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        # Always start blank: Destiny letter unless the user opts into a manual template.
        values['choose_template_manually'] = False
        values['template_id'] = False
        applicant_id = values.get('applicant_id') or self.env.context.get(
            'default_applicant_id'
        )
        applicant = self.env['hr.applicant'].browse(applicant_id).exists()
        if applicant and not values.get('signer_user_id'):
            values['signer_user_id'] = (
                applicant._bo_hiring_offer_user().id
                or self.env.user.id
            )
        return values

    @api.onchange('choose_template_manually')
    def _onchange_choose_template_manually(self):
        if not self.choose_template_manually:
            self.template_id = False

    def action_prepare(self):
        self.ensure_one()
        if not self.applicant_id:
            raise UserError(_('Select the applicant.'))
        if not self.signer_user_id or not self.signer_user_id.partner_id:
            raise UserError(_('Select a company signer with a linked contact.'))
        template = self.env['sign.template']
        if self.choose_template_manually:
            if not self.template_id:
                raise UserError(_(
                    'Seleccione la plantilla Sign o desmarque '
                    '"Escoger plantilla manualmente".'
                ))
            template = self.template_id
        self.applicant_id._bo_hiring_prepare_offer_with_template(
            template,
            signer=self.signer_user_id,
        )
        return {'type': 'ir.actions.act_window_close'}

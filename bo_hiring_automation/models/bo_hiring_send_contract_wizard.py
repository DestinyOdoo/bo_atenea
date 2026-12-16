# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoHiringSendContractWizard(models.TransientModel):
    _name = 'bo.hiring.send.contract.wizard'
    _description = 'Send Hiring Contract'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
    )
    choose_template_manually = fields.Boolean(
        string='Escoger plantilla manualmente',
        default=False,
        help='Marque esta opción solo si desea usar una plantilla Sign distinta '
             'al contrato Destiny indefinido.',
    )
    template_id = fields.Many2one(
        'sign.template',
        string='Contract document template',
        required=False,
        help='Plantilla Sign alternativa. Si no se elige, se genera el contrato '
             'Destiny con los datos del postulante y la compañía.',
    )
    signer_user_id = fields.Many2one(
        'res.users',
        string='Company signer',
        required=True,
        domain="[('share', '=', False), ('active', '=', True)]",
        help='Usuario interno que firma el contrato como empleador '
             '(después del postulante).',
        default=lambda self: self.env.user,
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        values['choose_template_manually'] = False
        values['template_id'] = False
        applicant_id = values.get('applicant_id') or self.env.context.get(
            'default_applicant_id'
        )
        applicant = self.env['hr.applicant'].browse(applicant_id).exists()
        if applicant and not values.get('signer_user_id'):
            values['signer_user_id'] = (
                applicant.bo_hiring_contract_signer_id.id
                or self.env.user.id
            )
        return values

    @api.onchange('choose_template_manually')
    def _onchange_choose_template_manually(self):
        if not self.choose_template_manually:
            self.template_id = False

    def action_send(self):
        self.ensure_one()
        applicant = self.applicant_id
        if not applicant:
            raise UserError(_('Select the applicant.'))
        email = applicant.email_from or (
            applicant.partner_id.email if applicant.partner_id else False
        )
        if not email:
            raise UserError(_('The applicant needs an email address.'))
        if not self.signer_user_id or not self.signer_user_id.partner_id:
            raise UserError(_('Select a company signer with a linked contact.'))

        use_destiny = not self.choose_template_manually
        template = self.env['sign.template']
        if self.choose_template_manually:
            if not self.template_id:
                raise UserError(_(
                    'Seleccione la plantilla Sign o desmarque '
                    '"Escoger plantilla manualmente".'
                ))
            template = self.template_id
        else:
            # Fail in backoffice before the applicant reaches the portal form.
            applicant._bo_hiring_company_legal_representative()

        applicant.sudo().write({
            'bo_hiring_contract_template_id': template.id if template else False,
            'bo_hiring_contract_use_destiny': use_destiny,
            'bo_hiring_contract_signer_id': self.signer_user_id.id,
            'bo_hiring_contract_sent': True,
            'bo_hiring_contract_full_name': (
                applicant.bo_hiring_contract_full_name
                or applicant.partner_name
                or applicant.partner_id.name
            ),
            'bo_hiring_contract_email': (
                applicant.bo_hiring_contract_email
                or applicant.email_from
                or applicant.partner_id.email
            ),
            'bo_hiring_contract_phone': (
                applicant.bo_hiring_contract_phone
                or applicant.partner_phone
                or getattr(applicant, 'partner_mobile', False)
            ),
        })
        form_url = applicant._bo_hiring_contract_form_url()
        mail_template = applicant._bo_hiring_mail_template(
            'bo_hiring_automation.contract_invite_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_contract_invite',
        )
        if not mail_template:
            raise UserError(_('Configure the contract invitation email template.'))
        applicant._bo_hiring_post_applicant_mail(mail_template)
        if use_destiny:
            note = _(
                'Contract invitation sent with Destiny indefinite contract. '
                'Form link: %(url)s. Company signer: %(signer)s.'
            ) % {
                'url': form_url,
                'signer': self.signer_user_id.display_name,
            }
        else:
            note = _(
                'Contract invitation sent. Form link: %(url)s. '
                'Template: %(template)s. Company signer: %(signer)s.'
            ) % {
                'url': form_url,
                'template': template.display_name,
                'signer': self.signer_user_id.display_name,
            }
        applicant.message_post(body=note, subtype_xmlid='mail.mt_note')
        return {'type': 'ir.actions.act_window_close'}

# -*- coding: utf-8 -*-
import base64
import logging
import re

from odoo import _, api, fields, models, Command
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class HrContractCompletion(models.Model):
    _inherit = 'hr.contract.completion'

    state = fields.Selection(
        selection_add=[
            ('approved_accounting', 'Aprobado por contabilidad'),
            ('rejected',),
        ],
        ondelete={'approved_accounting': 'set default'},
    )
    is_contract_renewal = fields.Boolean(
        string='Renovación de contrato',
        help='Marque esta opción cuando la liquidación corresponda a una renovación de contrato.',
    )
    sign_request_id = fields.Many2one(
        'sign.request',
        string='Solicitud de firma (desistimiento)',
        copy=False,
        readonly=True,
    )
    payslip_sign_request_id = fields.Many2one(
        'sign.request',
        string='Solicitud de firma (liquidación)',
        copy=False,
        readonly=True,
    )
    signed_document_notify_label = fields.Char(
        string='Documento firmado (notificación)',
        copy=False,
        help='Etiqueta temporal del documento firmado usada al notificar a verificadores.',
    )
    signed_document_notify_ref = fields.Char(
        string='Referencia firma (notificación)',
        copy=False,
    )

    def action_approve_accounting(self):
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_(
                    'Solo puede aprobar por contabilidad registros en estado Aprobado.'
                ))
            # El ajuste de vacaciones se hace al crear el asiento en la
            # nómina de liquidación (hr.payslip.action_payslip_done).
            rec.state = 'approved_accounting'

    def _get_employee_email(self):
        """Correo del contacto del empleado (partner_id.email) para envíos."""
        self.ensure_one()
        employee = self.employee_id
        email = False
        if employee.partner_id:
            email = employee.partner_id.email
        if not email:
            email = employee.work_email
        if not email and employee.address_home_id:
            email = employee.address_home_id.email
        if not email:
            email = getattr(employee, 'private_email', False)
        return email

    def _get_employee_sign_partner(self):
        """Partner usado para enviar la solicitud de firma Sign."""
        self.ensure_one()
        employee = self.employee_id
        partner = (
            employee.partner_id
            or employee.work_contact_id
            or employee.address_home_id
            or employee.user_partner_id
            or (employee.user_id and employee.user_id.partner_id)
        )
        if not partner:
            raise UserError(_(
                'El empleado no tiene un contacto asociado para solicitar la firma.'
            ))
        email = partner.email or self._get_employee_email()
        if not email:
            raise UserError(_(
                'El contacto del empleado no tiene correo electrónico configurado '
                'para la solicitud de firma.'
            ))
        if not partner.email:
            partner.sudo().write({'email': email})
        return partner

    def _sanitize_filename(self, name):
        safe_name = re.sub(r'[\\/:*?"<>|]', '-', name or '')
        return safe_name.strip() or _('Documento')

    @api.model
    def format_report_monetary(self, amount, currency):
        """Format monetary values for PDF reports without extra spaces."""
        from odoo.tools.misc import formatLang
        if not currency:
            return formatLang(self.env, amount or 0.0)
        amount_part = formatLang(
            self.env,
            amount or 0.0,
            digits=currency.decimal_places,
            grouping=True,
        )
        return '%s%s' % (currency.symbol or '', amount_part)

    @api.model
    def n2w_year(self, year=None):
        """Convert a year to Spanish words (e.g. 2026 -> dos mil veintiséis)."""
        if year is None:
            year = fields.Date.context_today(self).year
        year = int(year)
        if 2000 <= year < 2100:
            remainder = year % 100
            if not remainder:
                return _('dos mil')
            return '%s %s' % (_('dos mil'), self.n2w(remainder).lower())
        if 1900 <= year < 2000:
            remainder = year % 100
            if not remainder:
                return _('mil novecientos')
            return '%s %s' % (_('mil novecientos'), self.n2w(remainder).lower())
        return str(year)

    def _check_send_documents_state(self):
        self.ensure_one()
        if self.state not in ('approved_accounting', 'paid'):
            raise UserError(_(
                'Solo puede enviar documentos en estado '
                'Aprobado por contabilidad o Pagado.'
            ))

    def _render_report_attachment(self, report_xmlid, filename):
        self.ensure_one()
        report = self.env.ref(report_xmlid, raise_if_not_found=False)
        if not report:
            raise UserError(_(
                'No se encontró el reporte configurado: %s'
            ) % report_xmlid)
        pdf_content, _report_format = report._render_qweb_pdf(
            report.report_name, res_ids=self.ids,
        )
        if not pdf_content:
            raise UserError(_(
                'No fue posible generar el PDF: %s'
            ) % filename)
        return self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(pdf_content),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/pdf',
        })

    def _get_email_from(self):
        self.ensure_one()
        company = self.employee_id.company_id or self.env.company
        return (
            company.email
            or (company.partner_id and company.partner_id.email)
            or self.env.user.email_formatted
        )

    def _send_mail_with_attachments(self, template_xmlid, attachments, chatter_body, chatter_subject):
        self.ensure_one()
        email_to = self._get_employee_email()
        if not email_to:
            raise UserError(_(
                'El empleado no tiene correo en su contacto '
                '(employee → partner → email).'
            ))
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            raise UserError(_('No se encontró la plantilla de correo configurada.'))
        mail_values = {
            'email_to': email_to,
            'email_from': self._get_email_from(),
            'attachment_ids': [(6, 0, attachments.ids)],
        }
        template.send_mail(
            self.id,
            force_send=True,
            email_values=mail_values,
        )
        self.message_post(
            body=chatter_body % email_to,
            subject=chatter_subject,
            attachment_ids=attachments.ids,
            subtype_xmlid='mail.mt_comment',
        )
        return email_to

    def _prepare_termination_document_attachments(self):
        self.ensure_one()
        employee_name = self._sanitize_filename(self.employee_id.name)
        filename = _('Documentos de retiro - %s.pdf') % employee_name
        return self._render_report_attachment(
            'hr_contract_termination_report.action_report_retirement_documents',
            filename,
        )

    def _prepare_renewal_document_attachments(self):
        self.ensure_one()
        employee_name = self._sanitize_filename(self.employee_id.name)
        certification = self._render_report_attachment(
            'hr_contract_termination_report.action_report_retirement_documents_renewal',
            _('Certificación laboral renovación - %s.pdf') % employee_name,
        )
        payslip = self._render_report_attachment(
            'hr_contract_termination_report.action_report_hr_payslip_format',
            _('Liquidación - %s.pdf') % employee_name,
        )
        return certification | payslip

    def _prepare_docs_without_desistimiento_attachment(self):
        self.ensure_one()
        employee_name = self._sanitize_filename(self.employee_id.name)
        return self._render_report_attachment(
            'hr_contract_termination_report.action_report_retirement_documents_without_desistimiento',
            _('Documentos de retiro sin desistimiento - %s.pdf') % employee_name,
        )

    def _prepare_desistimiento_sign_pdf_attachment(self):
        self.ensure_one()
        employee_name = self._sanitize_filename(self.employee_id.name)
        return self._render_report_attachment(
            'hr_contract_termination_report.action_report_retirement_documents_desistimiento_sign',
            _('Desistimiento examen médico - %s.pdf') % employee_name,
        )

    def _prepare_payslip_pdf_attachment(self):
        self.ensure_one()
        if not self.payslip_ids:
            raise UserError(_(
                'No hay liquidación (payslip) asociada a este registro '
                'para enviar a firma.'
            ))
        employee_name = self._sanitize_filename(self.employee_id.name)
        return self._render_report_attachment(
            'hr_contract_termination_report.action_report_hr_payslip_format',
            _('Liquidación - %s.pdf') % employee_name,
        )

    @api.model
    def _get_pdf_page_count(self, pdf_datas_b64):
        """Return number of pages of a base64 PDF."""
        from io import BytesIO
        try:
            from odoo.tools.pdf import PdfFileReader
        except ImportError:
            from odoo.tools.pdf import PdfReader as PdfFileReader

        pdf_bytes = base64.b64decode(pdf_datas_b64)
        reader = PdfFileReader(BytesIO(pdf_bytes), strict=False)
        try:
            return reader.getNumPages()
        except Exception:
            try:
                return len(reader.pages)
            except Exception:
                return 1

    def _create_sign_request_from_pdf(
        self, pdf_attachment, reference, subject, message,
        sign_field_name=None, page=None, pos_x=0.10, pos_y=0.70,
        width=0.38, height=0.048,
    ):
        """Crea plantilla Sign + solicitud de firma a partir de un PDF."""
        self.ensure_one()
        if 'sign.template' not in self.env:
            raise UserError(_(
                'El módulo Firmas (Sign) no está instalado. '
                'Instálelo para enviar documentos a firmar.'
            ))
        partner = self._get_employee_sign_partner()
        role = self.env.ref('sign.sign_item_role_employee', raise_if_not_found=False) or \
            self.env.ref('sign.sign_item_role_default')
        signature_type = self.env.ref('sign.sign_item_type_signature')

        sign_attachment = self.env['ir.attachment'].create({
            'name': pdf_attachment.name,
            'type': 'binary',
            'datas': pdf_attachment.datas,
            'mimetype': 'application/pdf',
        })
        template = self.env['sign.template'].create({
            'attachment_id': sign_attachment.id,
        })
        if not page:
            page = self._get_pdf_page_count(pdf_attachment.datas) or 1
        self.env['sign.item'].create({
            'template_id': template.id,
            'type_id': signature_type.id,
            'responsible_id': role.id,
            'page': page,
            'posX': pos_x,
            'posY': pos_y,
            'width': width,
            'height': height,
            'name': sign_field_name or _('Firma'),
        })
        sign_request = self.env['sign.request'].create({
            'template_id': template.id,
            'reference': reference,
            'subject': subject,
            'message': message,
            'request_item_ids': [Command.create({
                'partner_id': partner.id,
                'role_id': role.id,
            })],
        })
        return sign_request

    def _create_desistimiento_sign_request(self, pdf_attachment):
        """Crea plantilla Sign + solicitud de firma para el desistimiento.

        El ítem Sign se alinea debajo del rótulo «Firma:» del PDF
        (report_retirement_documents_desistimiento_sign).
        """
        self.ensure_one()
        employee_name = self.employee_id.name
        sign_request = self._create_sign_request_from_pdf(
            pdf_attachment,
            reference=_('Desistimiento examen médico - %s') % employee_name,
            subject=_('Firma desistimiento examen médico - %s') % employee_name,
            message=_(
                '<p>Estimado(a) %s,</p>'
                '<p>Por favor firme el documento de desistimiento del examen '
                'médico ocupacional de retiro.</p>'
            ) % employee_name,
            sign_field_name=' ',
            page=1,
            # Justo debajo de «Firma:» (posY desde arriba de la página).
            pos_x=0.10,
            pos_y=0.655,
            width=0.36,
            height=0.055,
        )
        self.sign_request_id = sign_request.id
        return sign_request

    def _create_payslip_sign_request(self, pdf_attachment):
        """Crea solicitud Sign para la liquidación (firma encima de «Empleado:»)."""
        self.ensure_one()
        employee_name = self.employee_id.name
        last_page = self._get_pdf_page_count(pdf_attachment.datas) or 1
        sign_request = self._create_sign_request_from_pdf(
            pdf_attachment,
            reference=_('Liquidación - %s') % employee_name,
            subject=_('Firma de liquidación - %s') % employee_name,
            message=_(
                '<p>Estimado(a) %s,</p>'
                '<p>Por favor revise y firme el documento de liquidación '
                'de salarios y prestaciones sociales.</p>'
            ) % employee_name,
            sign_field_name=' ',
            page=last_page,
            # Última página de la liquidación, encima de «Empleado:».
            pos_x=0.209,
            pos_y=0.329,
            width=0.36,
            height=0.055,
        )
        self.payslip_sign_request_id = sign_request.id
        return sign_request

    @api.model
    def _parse_termination_sign_notify_emails(self, emails_text):
        """Parse company emails (comma, semicolon or newline separated)."""
        if not emails_text:
            return []
        parts = re.split(r'[\s,;]+', emails_text.strip())
        emails = []
        seen = set()
        for part in parts:
            email = (part or '').strip().lower()
            if not email or '@' not in email or email in seen:
                continue
            seen.add(email)
            emails.append(email)
        return emails

    def _get_termination_sign_document_label(self, sign_request):
        """Human label of the signed document linked to this completion."""
        self.ensure_one()
        if self.sign_request_id and self.sign_request_id == sign_request:
            return _('Desistimiento examen médico')
        if self.payslip_sign_request_id and self.payslip_sign_request_id == sign_request:
            return _('Liquidación')
        return sign_request.reference or _('Documento de terminación')

    def _notify_termination_sign_completed(self, sign_request):
        """Send one email per signed document to configured verifier emails."""
        self.ensure_one()
        company = self.employee_id.company_id or self.env.company
        emails = self._parse_termination_sign_notify_emails(
            company.termination_sign_notify_emails
        )
        if not emails:
            _logger.info(
                'Completion %s: no termination sign notify emails configured '
                'on company %s; skipping notification.',
                self.id,
                company.id,
            )
            return False

        document_label = self._get_termination_sign_document_label(sign_request)
        self.sudo().write({
            'signed_document_notify_label': document_label,
            'signed_document_notify_ref': (
                sign_request.reference or sign_request.display_name or ''
            ),
        })
        template = self.env.ref(
            'hr_contract_termination_report.mail_template_hr_contract_sign_completed',
            raise_if_not_found=False,
        )
        email_to = ','.join(emails)
        subject = _(
            'Documento firmado: %(document)s - %(employee)s'
        ) % {
            'document': document_label,
            'employee': self.employee_id.name,
        }
        if template:
            template.send_mail(
                self.id,
                force_send=True,
                email_values={
                    'email_to': email_to,
                    'email_from': self._get_email_from(),
                    'subject': subject,
                },
            )
        else:
            body = _(
                '<p>El empleado <strong>%(employee)s</strong> firmó el documento '
                '<strong>%(document)s</strong>.</p>'
                '<p><strong>Fecha de retiro:</strong> %(date)s</p>'
                '<p>Solicitud de firma: %(reference)s</p>'
            ) % {
                'employee': self.employee_id.name,
                'document': document_label,
                'date': self.date or '',
                'reference': sign_request.reference or sign_request.display_name,
            }
            self.env['mail.mail'].sudo().create({
                'subject': subject,
                'body_html': body,
                'email_to': email_to,
                'email_from': self._get_email_from(),
                'auto_delete': False,
            }).send()

        self.message_post(
            body=_(
                'Se notificó la firma de <strong>%(document)s</strong> '
                '(solicitud <a href="#" data-oe-model="sign.request" '
                'data-oe-id="%(request_id)s">%(reference)s</a>) a: %(emails)s.'
            ) % {
                'document': document_label,
                'request_id': sign_request.id,
                'reference': sign_request.reference or sign_request.display_name,
                'emails': email_to,
            },
            subject=_('Notificación de firma enviada'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def action_send_termination_documents(self):
        self.ensure_one()
        self._check_send_documents_state()
        attachment = self._prepare_termination_document_attachments()
        self._send_mail_with_attachments(
            'hr_contract_termination_report.mail_template_hr_contract_completion',
            attachment,
            _(
                'Recursos Humanos envió por correo electrónico los documentos '
                'de retiro a <b>%s</b>.'
            ),
            _('Documentos de retiro enviados'),
        )
        return True

    def action_send_renewal_documents(self):
        """Envía certificación laboral por correo y liquidación a firma (renovación)."""
        self.ensure_one()
        self._check_send_documents_state()
        if not self.is_contract_renewal:
            raise UserError(_(
                'Marque la opción "Renovación de contrato" para usar este envío.'
            ))
        employee_name = self._sanitize_filename(self.employee_id.name)
        certification = self._render_report_attachment(
            'hr_contract_termination_report.action_report_retirement_documents_renewal',
            _('Certificación laboral renovación - %s.pdf') % employee_name,
        )
        payslip_attachment = self._prepare_payslip_pdf_attachment()
        payslip_sign = self._create_payslip_sign_request(payslip_attachment)

        email_to = self._send_mail_with_attachments(
            'hr_contract_termination_report.mail_template_hr_contract_renewal',
            certification,
            _(
                'Recursos Humanos envió por correo electrónico la certificación '
                'laboral de renovación a <b>%s</b> y generó la solicitud de firma '
                'electrónica de la liquidación.'
            ),
            _('Documentos de renovación enviados'),
        )
        self.message_post(
            body=_(
                'Se creó la solicitud de firma <a href="#" data-oe-model="sign.request" '
                'data-oe-id="%(payslip_id)s">%(payslip_ref)s</a> para la liquidación '
                '(enviada a %(email)s).'
            ) % {
                'payslip_id': payslip_sign.id,
                'payslip_ref': payslip_sign.reference,
                'email': email_to,
            },
            subject=_('Solicitud de firma de liquidación (renovación)'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def action_send_payslip_for_sign(self):
        """Envía la liquidación a firma electrónica (solicitud Sign separada)."""
        self.ensure_one()
        self._check_send_documents_state()
        payslip_attachment = self._prepare_payslip_pdf_attachment()
        sign_request = self._create_payslip_sign_request(payslip_attachment)

        email_to = self._send_mail_with_attachments(
            'hr_contract_termination_report.mail_template_hr_contract_payslip_sign',
            payslip_attachment,
            _(
                'Recursos Humanos envió por correo electrónico la liquidación '
                'a <b>%s</b> y generó la solicitud de firma electrónica.'
            ),
            _('Liquidación enviada a firma'),
        )
        self.message_post(
            body=_(
                'Se creó la solicitud de firma <a href="#" data-oe-model="sign.request" '
                'data-oe-id="%s">%s</a> para la liquidación (enviada a %s).'
            ) % (sign_request.id, sign_request.reference, email_to),
            subject=_('Solicitud de firma de liquidación'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def action_send_docs_with_sign_desistimiento(self):
        """Envía docs sin última hoja + liquidación + Sign del desistimiento
        y Sign separado de la liquidación.
        """
        self.ensure_one()
        self._check_send_documents_state()
        docs_attachment = self._prepare_docs_without_desistimiento_attachment()
        payslip_attachment = self._prepare_payslip_pdf_attachment()
        sign_pdf_attachment = self._prepare_desistimiento_sign_pdf_attachment()
        desistimiento_sign = self._create_desistimiento_sign_request(sign_pdf_attachment)
        payslip_sign = self._create_payslip_sign_request(payslip_attachment)

        email_to = self._send_mail_with_attachments(
            'hr_contract_termination_report.mail_template_hr_contract_docs_with_sign',
            docs_attachment | payslip_attachment | sign_pdf_attachment,
            _(
                'Recursos Humanos envió por correo electrónico los documentos '
                'de retiro (sin desistimiento firmado) y la liquidación a <b>%s</b> '
                'y generó las solicitudes de firma del desistimiento y de la liquidación.'
            ),
            _('Documentos de retiro y firmas enviados'),
        )
        self.message_post(
            body=_(
                'Se crearon las solicitudes de firma:<br/>'
                '- Desistimiento: <a href="#" data-oe-model="sign.request" '
                'data-oe-id="%(desist_id)s">%(desist_ref)s</a><br/>'
                '- Liquidación: <a href="#" data-oe-model="sign.request" '
                'data-oe-id="%(payslip_id)s">%(payslip_ref)s</a><br/>'
                '(enviadas a %(email)s).'
            ) % {
                'desist_id': desistimiento_sign.id,
                'desist_ref': desistimiento_sign.reference,
                'payslip_id': payslip_sign.id,
                'payslip_ref': payslip_sign.reference,
                'email': email_to,
            },
            subject=_('Solicitudes de firma enviadas'),
            subtype_xmlid='mail.mt_note',
        )
        return True

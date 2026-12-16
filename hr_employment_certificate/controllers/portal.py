# -*- coding: utf-8 -*-

from odoo import http, _, fields
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.exceptions import AccessError
import base64

GROUP_CERTIFICATE_PORTAL = 'hr_employment_certificate.group_hr_employment_certificate_portal'


class PortalEmploymentCertificate(CustomerPortal):

    def _certificate_portal_allowed(self):
        """Usuario interno (HR) o usuario portal con permiso explícito."""
        user = request.env.user
        if user._is_internal():
            return True
        return user.has_group(GROUP_CERTIFICATE_PORTAL)

    def _get_employee_certificates(self, employee):
        """Certificados del empleado ordenados por fecha (más reciente primero)."""
        return request.env['hr.employment.certificate'].sudo().search([
            ('employee_id', '=', employee.id)
        ], order='create_date desc')

    @http.route(['/my/certificado-laboral'], type='http', auth='user', website=True, sitemap=False)
    def portal_certificado_laboral(self, **kw):
        """Página para solicitar certificado laboral y ver historial de solicitudes."""
        if not self._certificate_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder al certificado laboral desde el portal.'))
        values = self._prepare_portal_layout_values()
        employee = request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)
        if not employee:
            values['error'] = _('No se encontró un empleado asociado a tu usuario.')
            return request.render('hr_employment_certificate.portal_certificado_laboral', values)
        certificates = self._get_employee_certificates(employee)
        values.update({
            'employee': employee,
            'certificates': certificates,
            'page_name': 'certificado_laboral',
        })
        return request.render('hr_employment_certificate.portal_certificado_laboral', values)

    def _generate_and_store_pdf(self, certificate):
        """Genera el PDF, lo guarda como adjunto en el certificado y devuelve (pdf_content, filename)."""
        report_xmlid = 'hr_employment_certificate.action_report_employment_certificate'
        report = request.env.ref(report_xmlid).sudo()
        pdf_content, _ = report._render_qweb_pdf(report_xmlid, res_ids=certificate.ids)
        if not pdf_content:
            return None, None
        filename = certificate._get_report_base_filename() + '.pdf'
        # Guardar PDF como adjunto en el registro del certificado
        request.env['ir.attachment'].sudo().create({
            'name': filename,
            'datas': base64.b64encode(pdf_content),
            'res_model': certificate._name,
            'res_id': certificate.id,
            'type': 'binary',
            'mimetype': 'application/pdf',
        })
        certificate.sudo().write({
            'state': 'done',
            'download_date': fields.Datetime.now(),
        })
        return pdf_content, filename

    @http.route(['/my/certificado-laboral/generar'], type='http', auth='user', website=True, sitemap=False)
    def portal_certificado_laboral_generar(self, **kw):
        """Crea una nueva solicitud de certificado, genera el PDF, lo guarda y lo devuelve para descarga."""
        if not self._certificate_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder al certificado laboral desde el portal.'))
        employee = request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)
        if not employee:
            return request.redirect('/my?error=no_employee')
        Certificate = request.env['hr.employment.certificate'].sudo()
        certificate = Certificate.create({'employee_id': employee.id})
        pdf_content, filename = self._generate_and_store_pdf(certificate)
        if not pdf_content:
            return request.redirect('/my/certificado-laboral?error=report')
        return request.make_response(
            pdf_content,
            headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
                ('Content-Length', len(pdf_content)),
            ]
        )

    @http.route(['/my/certificado-laboral/descargar/<int:certificate_id>'], type='http', auth='user', website=True, sitemap=False)
    def portal_certificado_laboral_descargar(self, certificate_id, **kw):
        """Descarga el PDF de una solicitud ya generada (por id). Solo del empleado del usuario."""
        if not self._certificate_portal_allowed():
            raise AccessError(_('No tiene permiso para acceder al certificado laboral desde el portal.'))
        employee = request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id)
        ], limit=1)
        if not employee:
            return request.redirect('/my?error=no_employee')
        certificate = request.env['hr.employment.certificate'].sudo().browse(certificate_id)
        if not certificate.exists() or certificate.employee_id != employee:
            return request.redirect('/my/certificado-laboral?error=access')
        attachment = certificate._get_report_attachment()
        if attachment:
            pdf_content = base64.b64decode(attachment.datas)
            filename = attachment.name or (certificate._get_report_base_filename() + '.pdf')
            return request.make_response(
                pdf_content,
                headers=[
                    ('Content-Type', 'application/pdf'),
                    ('Content-Disposition', 'attachment; filename="%s"' % filename),
                    ('Content-Length', len(pdf_content)),
                ]
            )
        # Si no hay adjunto, generar y guardar ahora
        pdf_content, filename = self._generate_and_store_pdf(certificate)
        if not pdf_content:
            return request.redirect('/my/certificado-laboral?error=report')
        return request.make_response(
            pdf_content,
            headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
                ('Content-Length', len(pdf_content)),
            ]
        )

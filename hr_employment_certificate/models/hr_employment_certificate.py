# -*- coding: utf-8 -*-

import base64
from datetime import date
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

# Días 1-31 en español para certificado laboral
_DAY_WORDS = [
    '', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez',
    'once', 'doce', 'trece', 'catorce', 'quince', 'dieciséis', 'diecisiete', 'dieciocho', 'diecinueve', 'veinte',
    'veintiuno', 'veintidós', 'veintitrés', 'veinticuatro', 'veinticinco', 'veintiséis', 'veintisiete', 'veintiocho', 'veintinueve',
    'treinta', 'treinta y uno',
]
_MONTH_NAMES = [
    '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
]


class HrEmploymentCertificate(models.Model):
    _name = 'hr.employment.certificate'
    _description = 'Certificado Laboral'
    _order = 'create_date desc'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        ondelete='cascade',
    )
    contract_id = fields.Many2one(
        'hr.contract',
        string='Contrato vigente',
        compute='_compute_contract_id',
        store=True,
        readonly=True,
    )
    request_date = fields.Datetime(
        string='Fecha de solicitud',
        default=fields.Datetime.now,
        readonly=True,
    )
    state = fields.Selection(
        [
            ('draft', 'Borrador'),
            ('done', 'Generado'),
        ],
        string='Estado',
        default='draft',
        readonly=True,
    )
    download_date = fields.Datetime(
        string='Fecha de descarga',
        readonly=True,
        help='Fecha en que se generó y descargó el PDF.',
    )
    report_attachment_id = fields.Many2one(
        'ir.attachment',
        string='Archivo PDF',
        compute='_compute_report_attachment_id',
        compute_sudo=True,
        help='Adjunto del certificado en PDF generado.',
    )

    @api.depends()
    def _compute_report_attachment_id(self):
        for rec in self:
            rec.report_attachment_id = rec._get_report_attachment()

    def _get_report_attachment(self):
        """Devuelve el adjunto del PDF del certificado (si existe)."""
        self.ensure_one()
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id),
            ('name', 'ilike', '.pdf'),
        ], limit=1, order='create_date desc')

    def action_download_pdf(self):
        """Abre la descarga del PDF generado (desde el back). Si no existe, genera y guarda."""
        self.ensure_one()
        attachment = self._get_report_attachment()
        if not attachment:
            # Generar PDF y guardarlo como adjunto
            report = self.env.ref('hr_employment_certificate.action_report_employment_certificate')
            pdf_content, _ = report._render_qweb_pdf(
                'hr_employment_certificate.action_report_employment_certificate',
                res_ids=self.ids,
            )
            if not pdf_content:
                raise UserError(_('No se pudo generar el PDF del certificado.'))
            filename = self._get_report_base_filename() + '.pdf'
            attachment = self.env['ir.attachment'].sudo().create({
                'name': filename,
                'datas': base64.b64encode(pdf_content),
                'res_model': self._name,
                'res_id': self.id,
                'type': 'binary',
                'mimetype': 'application/pdf',
            })
            self.sudo().write({'state': 'done', 'download_date': fields.Datetime.now()})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=1' % attachment.id,
            'target': 'self',
        }

    @api.depends('employee_id')
    def _compute_contract_id(self):
        for rec in self:
            if not rec.employee_id:
                rec.contract_id = False
                continue
            contract = self.env['hr.contract'].search([
                ('employee_id', '=', rec.employee_id.id),
                ('state', '=', 'open'),
            ], order='date_start desc', limit=1)
            rec.contract_id = contract[:1]

    def action_generate(self):
        """Marcar como generado (el PDF se genera desde el report)."""
        self.write({'state': 'done'})

    def _get_report_base_filename(self):
        self.ensure_one()
        name = (self.employee_id.name or 'Certificado').replace('/', '_')
        return _('Certificado laboral - %s') % name

    def _year_to_words(self, year):
        """Convierte año (ej. 2026) a palabras en español (ej. dos mil veintiséis)."""
        if not (2000 <= year <= 2099):
            return str(year)
        units = ['', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve']
        teens = ['diez', 'once', 'doce', 'trece', 'catorce', 'quince', 'dieciséis', 'diecisiete', 'dieciocho', 'diecinueve']
        tens = ['', '', 'veinte', 'treinta', 'cuarenta', 'cincuenta', 'sesenta', 'setenta', 'ochenta', 'noventa']
        y = year - 2000  # 0-99
        if y == 0:
            return 'dos mil'
        if y < 10:
            return 'dos mil ' + units[y]
        if y < 20:
            return 'dos mil ' + teens[y - 10]
        ten, unit = divmod(y, 10)
        if unit == 0:
            return 'dos mil ' + tens[ten]
        if ten == 2:
            return 'dos mil ' + ('veinti' + units[unit] if unit != 1 else 'veintiuno')
        return 'dos mil ' + tens[ten] + ' y ' + units[unit]

    def _format_date_spanish(self, d):
        """
        Devuelve un diccionario con la fecha formateada para el certificado:
        day_words, day, month_name, year, year_words.
        """
        if not d:
            return None
        if hasattr(d, 'date') and callable(getattr(d, 'date')):
            d = d.date()
        day = getattr(d, 'day', None) or 1
        month = getattr(d, 'month', None) or 1
        year = getattr(d, 'year', None) or 2000
        day_words = _DAY_WORDS[day] if 1 <= day <= 31 else str(day)
        month_name = _MONTH_NAMES[month] if 1 <= month <= 12 else str(month)
        return {
            'day_words': day_words,
            'day': day,
            'month_name': month_name,
            'year': year,
            'year_words': self._year_to_words(year),
        }

    def get_entry_date_spanish(self):
        """Fecha de ingreso formateada para el certificado (desde employee_id.entry_date)."""
        self.ensure_one()
        entry = self.employee_id and self.employee_id.entry_date
        if not entry:
            return None
        return self._format_date_spanish(entry)

    def get_issue_date_spanish(self):
        """Fecha de expedición del certificado (request_date o hoy)."""
        self.ensure_one()
        d = self.request_date or fields.Datetime.now()
        return self._format_date_spanish(d)

    def get_identification_for_certificate(self):
        """Número de documento para el certificado: solo la parte antes del guion (o completo si no hay guion)."""
        self.ensure_one()
        ident = (self.employee_id and self.employee_id.identification_id) or ''
        if not ident:
            return ''
        return ident.split('-')[0].strip() if '-' in ident else ident.strip()

    def get_formatted_wage(self, amount):
        """Formato colombiano para montos: 6559000 -> 6.559.000,00"""
        self.ensure_one()
        if amount is None:
            amount = 0
        s = f'{float(amount):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
        return s

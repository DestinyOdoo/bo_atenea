# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    certificate_logo = fields.Binary(
        'Logo para certificado laboral',
        attachment=True,
        help='Logo que se muestra en el certificado laboral. Si está vacío se usa el logo de la compañía.',
    )
    certificate_signature = fields.Binary(
        'Imagen de firma para certificado laboral',
        attachment=True,
        help='Imagen de la firma que aparece en el certificado laboral.',
    )
    certificate_signer_name = fields.Char(
        'Nombre firmante certificado laboral',
        help='Nombre de la persona que firma el certificado laboral (ej. Director(a) Administrativo(a)).',
    )
    certificate_signer_job_title = fields.Char(
        'Cargo firmante certificado laboral',
        help='Cargo del firmante (ej. Director(a) Administrativa y Financiera).',
    )
    certificate_city = fields.Char(
        'Ciudad para certificado laboral',
        help='Ciudad que aparece en el certificado (ej. Bogotá D.C). Si está vacío se usa la ciudad de la compañía.',
    )

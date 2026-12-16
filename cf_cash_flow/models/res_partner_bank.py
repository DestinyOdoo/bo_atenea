# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    is_credit_card = fields.Boolean(
        string="Credit card",
        default=False,
        help="If set, payments made from this account are excluded from the week's "
             "'amount paid' total. They remain visible in bank balance lines.",
    )
    cf_payment_priority = fields.Boolean(
        string="Habilitada para pagos en caso de más de una cuenta",
        default=False,
        help="Si el tercero tiene múltiples cuentas bancarias, se seleccionará "
             "prioritariamente esta cuenta para los archivos de pago. "
             "Solo una cuenta por tercero puede tener esta casilla activa.",
    )

    @api.constrains("cf_payment_priority", "partner_id")
    def _check_cf_payment_priority_unique(self):
        for bank in self.filtered("cf_payment_priority"):
            if not bank.partner_id:
                continue
            others = self.search([
                ("partner_id", "=", bank.partner_id.id),
                ("cf_payment_priority", "=", True),
                ("id", "!=", bank.id),
            ], limit=1)
            if others:
                raise ValidationError(_(
                    "El tercero %(partner)s solo puede tener una cuenta marcada como "
                    "'Habilitada para pagos en caso de más de una cuenta'."
                ) % {"partner": bank.partner_id.display_name})

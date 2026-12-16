# -*- coding: utf-8 -*-

import re

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CfBankCode(models.Model):
    """Code a bank uses for another bank in its payment file."""

    _name = "cf.bank.code"
    _description = "Código de banco según quien lo reconoce"
    _order = "recognizer_id, bank_id"
    _rec_name = "code"

    recognizer_id = fields.Many2one(
        comodel_name="res.bank",
        string="Banco que reconoce",
        required=True,
        ondelete="cascade",
        index=True,
    )
    bank_id = fields.Many2one(
        comodel_name="res.bank",
        string="Banco",
        required=True,
        ondelete="cascade",
        index=True,
    )
    code = fields.Char(
        string="Código",
        required=True,
    )

    _sql_constraints = [
        (
            "cf_bank_code_recognizer_bank_uniq",
            "unique(recognizer_id, bank_id)",
            "Ese banco ya tiene un código para esta plantilla.",
        ),
    ]

    @api.constrains("recognizer_id", "code")
    def _check_code_format(self):
        """Validate bank code digits and max length according to the template manual.

        - Itaú (Excel): numeric only, max 3 digits.
        - Davivienda (Excel): numeric only, max 6 digits.
        - Other templates: numeric only (no letters, spaces or special chars).
        """
        week_model = self.env["cf.payment.plan.week"]
        for rec in self:
            code = rec.code or ""
            if not code or not re.fullmatch(r"\d+", code):
                raise ValidationError(_(
                    "El código de banco '%(code)s' solo puede contener dígitos numéricos "
                    "(sin letras, espacios ni caracteres especiales)."
                ) % {"code": code})
            phrase = week_model._cf_davivienda_bank_phrase(rec.recognizer_id)
            if week_model._cf_davivienda_phrase_has(phrase, "itau"):
                if len(code) > 3:
                    raise ValidationError(_(
                        "El código de banco '%(code)s' para la plantilla de Itaú "
                        "debe tener máximo 3 dígitos numéricos."
                    ) % {"code": code})
            elif week_model._cf_davivienda_phrase_has(phrase, "davivienda"):
                if len(code) > 6:
                    raise ValidationError(_(
                        "El código de banco '%(code)s' para la plantilla de Davivienda "
                        "debe tener máximo 6 dígitos numéricos."
                    ) % {"code": code})

    @api.model
    def _cf_load_template_codes(self):
        """Load Davivienda and Itaú template codes for banks that already exist.

        A code already stored is left unchanged, so a later edit is kept.
        """
        week_model = self.env["cf.payment.plan.week"]
        banks = self.env["res.bank"].sudo().search([])
        recognizers = []
        for bank in banks:
            phrase = week_model._cf_davivienda_bank_phrase(bank)
            if week_model._cf_davivienda_phrase_has(phrase, "davivienda"):
                recognizers.append((bank, "davivienda"))
            elif week_model._cf_davivienda_phrase_has(phrase, "itau"):
                recognizers.append((bank, "itau"))
        if not recognizers:
            return True
        Code = self.sudo()
        for recognizer, kind in recognizers:
            code_of = (
                week_model._cf_davivienda_bank_code
                if kind == "davivienda"
                else week_model._cf_itau_bank_code
            )
            already = set(Code.search([
                ("recognizer_id", "=", recognizer.id),
            ]).mapped("bank_id").ids)
            vals_list = []
            for bank in banks:
                if bank.id in already:
                    continue
                code = code_of(bank)
                if not code:
                    continue
                vals_list.append({
                    "recognizer_id": recognizer.id,
                    "bank_id": bank.id,
                    "code": code,
                })
            if vals_list:
                Code.create(vals_list)
        return True

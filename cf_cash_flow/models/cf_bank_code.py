# -*- coding: utf-8 -*-

from odoo import api, fields, models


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

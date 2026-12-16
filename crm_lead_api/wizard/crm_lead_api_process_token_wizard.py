# -*- coding: utf-8 -*-
from odoo import fields, models, _


class CrmLeadApiProcessTokenWizard(models.TransientModel):
    _name = "crm.lead.api.process.token.wizard"
    _description = "Mostrar token API una sola vez"

    process_id = fields.Many2one(
        "crm.lead.api.process",
        string="Proceso",
        readonly=True,
    )
    api_token = fields.Char(
        string="Token API",
        readonly=True,
    )

    def action_close(self):
        self.ensure_one()
        if self.process_id:
            self.process_id.token_reveal_pending = False
        return {"type": "ir.actions.act_window_close"}

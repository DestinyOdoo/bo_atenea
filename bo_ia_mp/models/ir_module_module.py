# -*- coding: utf-8 -*-

from odoo import fields, models
from odoo.addons.bo_license_client.security.security import require_valid_license


class IrModuleModule(models.Model):
    """
    Extend ir.module.module to add model info One2many
    for the BO IA Memory Point application catalog.
    """

    _inherit = "ir.module.module"

    model_info_ids = fields.One2many(
        comodel_name="bo.ia.mp.module.model.info",
        inverse_name="module_id",
        string="Models",
    )

    def action_load_models(self):
        """
        Load models from ir.model.data for this module.
        Creates bo.ia.mp.module.model.info records.
        """
        self.ensure_one()
        if not self.name:
            return True
        ModelData = self.env["ir.model.data"]
        ModelInfo = self.env["bo.ia.mp.module.model.info"]
        IrModel = self.env["ir.model"]

        # Remove existing to avoid duplicates (sudo: user may not have unlink)
        self.model_info_ids.sudo().unlink()

        data_records = ModelData.search([
            ("module", "=", self.name),
            ("model", "=", "ir.model"),
        ])
        for data in data_records:
            try:
                mid = int(data.res_id) if data.res_id else None
                if mid and IrModel.browse(mid).exists():
                    ModelInfo.sudo().create({
                        "module_id": self.id,
                        "model_id": mid,
                    })
            except (ValueError, TypeError):
                continue
        return True

    def action_load_sample_data_all_models(self):
        """Load sample data for all module models."""
        self.ensure_one()
        self.model_info_ids.action_load_sample_data()
        return True

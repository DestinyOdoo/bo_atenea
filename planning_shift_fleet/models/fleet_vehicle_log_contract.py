# -*- coding: utf-8 -*-
from odoo import api, models

_UPCOMING_CONTRACT_FNAMES = (
    "upcoming_contract_expiration",
    "upcoming_contract_cost",
    "upcoming_contract_status",
    "upcoming_contract_delta",
    "upcoming_contract_type",
    "upcoming_contract_status_icon",
)


class FleetVehicleLogContract(models.Model):
    _inherit = "fleet.vehicle.log.contract"

    def _invalidate_fleet_detailed_report_cache(self, vehicle_ids):
        if not vehicle_ids:
            return
        reports = self.env["fleet.detailed.report"].search(
            [("vehicle_id", "in", list(vehicle_ids))]
        )
        if reports:
            reports.invalidate_recordset(list(_UPCOMING_CONTRACT_FNAMES))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._invalidate_fleet_detailed_report_cache(records.mapped("vehicle_id").ids)
        return records

    def write(self, vals):
        before = set(self.mapped("vehicle_id").ids)
        res = super().write(vals)
        after = set(self.mapped("vehicle_id").ids)
        self._invalidate_fleet_detailed_report_cache(before | after)
        return res

    def unlink(self):
        vehicle_ids = set(self.mapped("vehicle_id").ids)
        res = super().unlink()
        self._invalidate_fleet_detailed_report_cache(vehicle_ids)
        return res

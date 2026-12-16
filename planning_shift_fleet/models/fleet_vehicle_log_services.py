# -*- coding: utf-8 -*-
from odoo import api, models

_FLEET_REPORT_SERVICE_FNAMES = (
    "service_ids",
    "last_service_date",
    "last_service_type",
    "last_service_cost",
    "last_service_stage",
)

_FLEET_DETAILED_SERVICE_FNAMES = (
    "service_ids",
    "service_count",
)


class FleetVehicleLogServices(models.Model):
    _inherit = "fleet.vehicle.log.services"

    def _invalidate_fleet_reports_for_vehicles(self, vehicle_ids):
        if not vehicle_ids:
            return
        vid = list(vehicle_ids)
        reports = self.env["fleet.report"].search([("vehicle_id", "in", vid)])
        if reports:
            reports.invalidate_recordset(list(_FLEET_REPORT_SERVICE_FNAMES))
        detailed = self.env["fleet.detailed.report"].search(
            [("vehicle_id", "in", vid)]
        )
        if detailed:
            detailed.invalidate_recordset(list(_FLEET_DETAILED_SERVICE_FNAMES))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._invalidate_fleet_reports_for_vehicles(
            records.mapped("vehicle_id").ids
        )
        return records

    def write(self, vals):
        before = set(self.mapped("vehicle_id").ids)
        res = super().write(vals)
        after = set(self.mapped("vehicle_id").ids)
        self._invalidate_fleet_reports_for_vehicles(before | after)
        return res

    def unlink(self):
        vehicle_ids = set(self.mapped("vehicle_id").ids)
        res = super().unlink()
        self._invalidate_fleet_reports_for_vehicles(vehicle_ids)
        return res

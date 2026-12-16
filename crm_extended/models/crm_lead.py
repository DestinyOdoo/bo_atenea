# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    stage_id = fields.Many2one(
        domain="['&', '|', ('team_id', '=', False), ('team_id', '=', team_id), ('active', '=', True)]",
    )

    @api.model
    def _read_group_stage_ids(self, stages, domain, order):
        """Muestra etapas activas; conserva columnas con oportunidades ya en etapa archivada."""
        result = super()._read_group_stage_ids(stages, domain, order)
        return result.filtered(lambda stage: stage.active or stage.id in stages.ids)

    def _stage_find(self, team_id=False, domain=None, order="sequence, id", limit=1):
        stage_domain = list(domain or [])
        if ("active", "=", True) not in stage_domain:
            stage_domain.append(("active", "=", True))
        return super()._stage_find(
            team_id=team_id, domain=stage_domain, order=order, limit=limit
        )

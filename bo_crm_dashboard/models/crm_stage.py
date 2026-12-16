# -*- coding: utf-8 -*-

from odoo import fields, models


class CrmStage(models.Model):
    _inherit = "crm.stage"

    bo_dashboard_bucket = fields.Selection(
        selection=[
            ("hot", "Hot"),
            ("active", "Active"),
        ],
        string="Dashboard bucket",
        help="How this stage is counted on the commercial dashboard. "
             "Won stages without a bucket count as Approved. "
             "Lost opportunities count as Lost. "
             "Hot is the negotiation pipeline. Active is won work still in execution.",
    )

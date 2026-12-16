# -*- coding: utf-8 -*-
# Based on OCA web_chatter_position (LGPL-3).
# Copyright 2022 Hynsys Technologies
# Copyright 2024 Alitec Pte Ltd / Odoo Community Association (OCA)

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    chatter_position = fields.Selection(
        selection=[
            ("auto", "Automatic"),
            ("bottom", "Bottom"),
            ("sided", "Sided"),
        ],
        string="Chatter Position",
        default="auto",
        help="Automatic: standard Odoo behaviour by screen size.\n"
             "Bottom: chatter below the form.\n"
             "Sided: chatter on the right (large screens).",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["chatter_position"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ["chatter_position"]

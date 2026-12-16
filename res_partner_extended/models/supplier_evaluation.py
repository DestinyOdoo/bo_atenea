# -*- coding: utf-8 -*-
#
# Destiny S.A.S. - Copyright (2019-2022)
#
# This file is part of partner_extended.
#
# partner_extended is free software: you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# partner_extended is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with partner_extended.  If not, see <https://www.gnu.org/licenses/>.
#
# email: info@destiny.com
#

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SupplierEvaluation(models.Model):
    """Supplier evaluation with name, score (max 100) and state."""

    _name = "res.partner.supplier.evaluation"
    _description = "Supplier Evaluation"
    _table = "res_partner_supplier_evaluation"

    # -------------------------------------------------------------------------
    # Default
    # -------------------------------------------------------------------------
    partner_id = fields.Many2one(
        "res.partner",
        string="Partner",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(string="Name", required=True)
    score = fields.Float(
        string="Score",
        help="Numeric score, maximum 100.",
        default=0.0,
    )
    state = fields.Selection(
        [
            ("ok", "OK"),
            ("pending_send", "Pending Send"),
            ("pending_do", "Pending Do"),
        ],
        string="State",
        default="pending_do",
        required=True,
    )

    @api.constrains("score")
    def _check_score_max(self):
        """Ensure score is between 0 and 100."""
        for record in self:
            if record.score < 0 or record.score > 100:
                raise ValidationError(
                    _("Score must be between 0 and 100.")
                )

    @api.constrains("score", "state")
    def _check_score_implies_ok_state(self):
        """If score is filled, state must be OK."""
        for record in self:
            if record.score and record.score > 0 and record.state != "ok":
                raise ValidationError(
                    _("When score is set, state must be OK.")
                )

    @api.onchange("score")
    def _onchange_score_set_state_ok(self):
        """When score is filled, set state to OK."""
        if self.score and self.score > 0:
            self.state = "ok"

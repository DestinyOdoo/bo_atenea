# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class BudgetComparativeWizard(models.TransientModel):
    _name = "budget.comparative.wizard"
    _description = "Budget Comparative Analysis Wizard"

    budget_line_id = fields.Many2one(
        "crossovered.budget.lines", string="Budget Line", required=True
    )
    date_from = fields.Date(string="Start Date", required=True)
    date_to = fields.Date(string="End Date", required=True)

    def action_generate_report(self):
        self.ensure_one()
        budget_line = self.budget_line_id
        company = budget_line.company_id

        # Clear old report lines created by this user for this budget line
        self.env["budget.comparative.report"].search(
            [
                ("budget_line_id", "=", budget_line.id),
                ("create_uid", "=", self.env.uid),
            ]
        ).unlink()

        config_lines = self.env["configuration.budget.lines"].search(
            [
                ("date_start", "<=", self.date_to),
                ("date_end", ">=", self.date_from),
            ]
        )

        if not config_lines:
            raise UserError(
                _("No configuration lines found for the selected date range.")
            )

        aml_model = self.env["account.move.line"]
        report_lines = []

        for config_line in config_lines:
            concept = config_line.concept_id
            if not concept:
                continue

            base_data = {
                "concept_id": concept.id,
                "budgeted_value": config_line.value,
                "budgeted_value_calculated": config_line.value_calculate,
                "currency_id": company.currency_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "budget_line_id": budget_line.id,
                "category_id": config_line.category_id.id,
                "subcategory_id": config_line.subcategory_id.id,
                "configuration_line_id": config_line.id,
            }

            if not concept.account_ids:
                # No accounts defined, create summary line with zero actuals
                report_lines.append(
                    {**base_data, "account_id": False, "actual_value": 0.0}
                )
                continue

            domain = [
                ("account_id", "in", concept.account_ids.ids),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
                ("company_id", "=", company.id),
                ("move_id.state", "=", "posted"),
            ]

            grouped = aml_model.read_group(
                domain, fields=["debit", "credit", "account_id"], groupby=["account_id"]
            )

            total_actual = 0.0
            for group in grouped:
                debit = group.get("debit", 0.0)
                credit = group.get("credit", 0.0)
                account_id = (
                    group.get("account_id")[0] if group.get("account_id") else False
                )
                actual_value = debit - credit

                total_actual += actual_value

                report_lines.append(
                    {
                        **base_data,
                        "account_id": account_id,
                        "actual_value": actual_value,
                    }
                )

            # Summary line per concept (no account_id)
            report_lines.append(
                {
                    **base_data,
                    "account_id": False,
                    "actual_value": total_actual,
                }
            )

        if report_lines:
            self.env["budget.comparative.report"].create(report_lines)

        return {
            "name": _("Budget Comparative Report"),
            "view_mode": "tree,form",
            "res_model": "budget.comparative.report",
            "type": "ir.actions.act_window",
            "target": "current",
            "context": {
                "search_default_group_by_concept": True,
                "default_budget_line_id": budget_line.id,
            },
            "domain": [("budget_line_id", "=", budget_line.id)],
        }

# models/crossovered_budget.py  (extension)
from odoo import api, models


class CrossoveredBudget(models.Model):
    _inherit = "crossovered.budget"

    # -------------------------------------------------------------------------
    # Button helper
    # -------------------------------------------------------------------------
    def action_open_comparative(self):
        self.ensure_one()
        self._generate_comparative_records()

        action = self.env.ref(
            "budget_extended_comparison.action_budget_comparative_report"
        ).read()[0]
        action["domain"] = [("budget_id", "=", self.id)]
        return action

    # -------------------------------------------------------------------------
    # Core generator
    # -------------------------------------------------------------------------
    # inside BudgetComparativeWizard

    def action_generate_report(self):
        self.ensure_one()
        budget_line = self.budget_line_id
        company = budget_line.company_id

        # Remove old lines
        self.env["budget.comparative.report"].search([
            ("budget_line_id", "=", budget_line.id),
            ("create_uid", "=", self.env.uid),
        ]).unlink()

        # Gather all unique relevant configuration lines for the date range
        config_lines = self.env["configuration.budget.lines"].search([
            ("date_start", "<=", self.date_to),
            ("date_end", ">=", self.date_from),
        ])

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
                "budgeted_value": config_line.value or 0.0,
                "budgeted_value_calculated": config_line.value_calculate or 0.0,
                "currency_id": company.currency_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "budget_line_id": budget_line.id,
                "category_id": config_line.category_id.id if config_line.category_id else False,
                "subcategory_id": config_line.subcategory_id.id if config_line.subcategory_id else False,
                "configuration_line_id": config_line.id,
            }

            # Compose digest of relevant accounts to avoid duplicate concepts between config lines
            accounts_set = set(concept.account_ids.ids)
            if not accounts_set:
                # No accounts defined, create summary line with zero actuals
                report_lines.append({**base_data, "account_id": False, "actual_value": 0.0})
                continue

            # Only one summary per concept!
            domain = [
                ("account_id", "in", list(accounts_set)),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
                ("company_id", "=", company.id),
                ("move_id.state", "=", "posted"),
            ]

            # Group by account to get details
            grouped = aml_model.read_group(
                domain, fields=["debit", "credit", "account_id"], groupby=["account_id"]
            )

            total_actual = 0.0
            account_actuals = {}

            for group in grouped:
                account_id = group.get("account_id")[0] if group.get("account_id") else False
                debit = group.get("debit", 0.0)
                credit = group.get("credit", 0.0)
                actual_value = debit - credit
                account_actuals[account_id] = actual_value
                total_actual += actual_value

            # Only add per-account lines if needed!
            for account_id, actual_value in account_actuals.items():
                report_lines.append({**base_data, "account_id": account_id, "actual_value": actual_value})

            # Add one summary per concept (with account_id=False)
            report_lines.append({**base_data, "account_id": False, "actual_value": total_actual})

        # Remove exact duplicates, if any (should not be needed anymore, but for safety)
        unique_report_lines = { (rl['concept_id'], rl['account_id'], rl['configuration_line_id']): rl for rl in report_lines }
        final_lines = [v for v in unique_report_lines.values()]

        if final_lines:
            self.env["budget.comparative.report"].create(final_lines)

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


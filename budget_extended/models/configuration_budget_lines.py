from odoo import api, fields, models, _


class CrossoveredBudgetLines(models.Model):
    _inherit = "crossovered.budget.lines"
    _description = "Budget Line"

    name = fields.Char(compute="_compute_line_name", store=True)
    concept_id = fields.Many2one("budget.concept", string="Budget Concept")

    def _search_line_name(self, operator, value):
        """Search on related fields used in computed 'name'."""
        domain = [
            "|",
            "|",
            ("crossovered_budget_id.name", operator, value),
            ("general_budget_id.name", operator, value),
            ("analytic_account_id.name", operator, value),
        ]
        return domain


class ConfigurationBudgetLines(models.Model):
    _name = "configuration.budget.lines"
    _description = "Configuration Budget Lines"
    _rec_name = "crossovered_budget_lines_id"

    name = fields.Char(compute="_compute_name", store=True)
    crossovered_budget_lines_id = fields.Many2one(
        "crossovered.budget.lines", string="Budget Line"
    )
    concept_id = fields.Many2one("budget.concept", string="Concept")
    category_id = fields.Many2one("budget.category", string="Category")
    subcategory_id = fields.Many2one("budget.subcategory", string="Subcategory")
    date_start = fields.Date(string="Start Date")
    date_end = fields.Date(string="End Date")
    company_id = fields.Many2one(
        comodel_name="res.company", string="Company", readonly=True
    )
    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", readonly=True
    )
    value = fields.Monetary(store=True)
    value_calculate = fields.Monetary(compute="_compute_value_calculate", store=True)

    @api.depends("crossovered_budget_lines_id")
    def _compute_name(self):
        for rec in self:
            if rec.crossovered_budget_lines_id:
                rec.name = rec.crossovered_budget_lines_id.name or ""
            else:
                rec.name = ""

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            budget_line_id = vals.get("crossovered_budget_lines_id")
            if budget_line_id:
                budget_line = self.env["crossovered.budget.lines"].browse(
                    budget_line_id
                )
                if budget_line.exists():
                    vals.setdefault("date_start", budget_line.date_from)
                    vals.setdefault("date_end", budget_line.date_to)
                    vals.setdefault("company_id", budget_line.company_id.id)
        return super().create(vals_list)

    def write(self, vals):
        budget_line_id = vals.get("crossovered_budget_lines_id")
        if budget_line_id:
            budget_line = self.env["crossovered.budget.lines"].browse(budget_line_id)
            if budget_line.exists():
                vals.setdefault("date_start", budget_line.date_from)
                vals.setdefault("date_end", budget_line.date_to)
                vals.setdefault("company_id", budget_line.company_id.id)
        return super().write(vals)

    @api.depends("value", "concept_id.accounting_nature")
    def _compute_value_calculate(self):
        for rec in self:
            if rec.concept_id.accounting_nature == "positive":
                rec.value_calculate = rec.value
            else:
                rec.value_calculate = -rec.value

    '''
    def unlink(self):
        for rec in self:
            if self.env["budget.comparative.report"].search(
                [("configuration_line_id", "=", rec.id)], limit=1
            ):
                raise UserError(
                    _(
                        "You cannot delete this configuration line because it's used in a comparative report."
                    )
                )
        return super().unlink()
    '''

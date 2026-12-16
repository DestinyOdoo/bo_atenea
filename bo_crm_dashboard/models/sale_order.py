# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    bo_proposal_sent_date = fields.Date(
        string="First proposal date",
        copy=False,
        tracking=True,
        help="Date the first version of the proposal was sent. "
             "Used to compute the sales cycle.",
    )
    bo_project_type_id = fields.Many2one(
        comodel_name="bo.crm.project.type",
        string="Project type",
        tracking=True,
        ondelete="restrict",
    )
    bo_capex = fields.Monetary(
        string="Capex",
        currency_field="currency_id",
        tracking=True,
    )
    bo_opex_monthly = fields.Monetary(
        string="Monthly Opex",
        currency_field="currency_id",
        tracking=True,
    )
    bo_opex_months = fields.Integer(
        string="Months",
        tracking=True,
    )
    bo_opex_total = fields.Monetary(
        string="Total Opex",
        currency_field="currency_id",
        compute="_compute_bo_opex_total",
        store=True,
    )
    bo_grand_total = fields.Monetary(
        string="Grand total",
        currency_field="currency_id",
        compute="_compute_bo_grand_total",
        store=True,
    )
    bo_commission_percent = fields.Float(
        string="Commission (%)",
        tracking=True,
        help="Share of the grand total paid as commission. 10% is stored as 0.10.",
    )
    bo_commission_amount = fields.Monetary(
        string="Commission",
        currency_field="currency_id",
        compute="_compute_bo_commission_amount",
        store=True,
    )
    bo_other_commissions = fields.Monetary(
        string="Other commissions",
        currency_field="currency_id",
        tracking=True,
    )
    bo_broker_id = fields.Many2one(
        comodel_name="res.partner",
        string="Broker",
        tracking=True,
        ondelete="restrict",
    )
    bo_project_cost = fields.Monetary(
        string="Project cost",
        currency_field="currency_id",
        tracking=True,
    )
    bo_project_margin = fields.Monetary(
        string="Project margin",
        currency_field="currency_id",
        compute="_compute_bo_project_margin",
        store=True,
        help="Grand total minus project cost, commission and other commissions.",
    )
    bo_sales_cycle_days = fields.Integer(
        string="Sales cycle (days)",
        compute="_compute_bo_sales_cycle_days",
        store=True,
        help="Days between the first proposal date and the opportunity close date.",
    )

    @api.depends("bo_opex_monthly", "bo_opex_months")
    def _compute_bo_opex_total(self):
        for order in self:
            order.bo_opex_total = order.bo_opex_monthly * (order.bo_opex_months or 0)

    @api.depends("bo_capex", "bo_opex_total")
    def _compute_bo_grand_total(self):
        for order in self:
            order.bo_grand_total = order.bo_capex + order.bo_opex_total

    @api.depends("bo_grand_total", "bo_commission_percent")
    def _compute_bo_commission_amount(self):
        for order in self:
            order.bo_commission_amount = order.bo_grand_total * (order.bo_commission_percent or 0.0)

    @api.depends(
        "bo_grand_total",
        "bo_project_cost",
        "bo_commission_amount",
        "bo_other_commissions",
    )
    def _compute_bo_project_margin(self):
        for order in self:
            order.bo_project_margin = (
                order.bo_grand_total
                - order.bo_project_cost
                - order.bo_commission_amount
                - order.bo_other_commissions
            )

    @api.depends("bo_proposal_sent_date", "opportunity_id.date_closed")
    def _compute_bo_sales_cycle_days(self):
        for order in self:
            start = order.bo_proposal_sent_date
            closed = order.opportunity_id.date_closed
            if start and closed:
                end = fields.Datetime.to_datetime(closed).date()
                order.bo_sales_cycle_days = max((end - start).days, 0)
            else:
                order.bo_sales_cycle_days = 0

    def _bo_pipeline_amount(self):
        """Commercial value: Capex + Opex when filled, otherwise the untaxed quotation."""
        self.ensure_one()
        if self.bo_capex or self.bo_opex_monthly:
            return self.bo_grand_total
        return self.amount_untaxed

    def _bo_dashboard_bucket(self):
        """Map the quotation to Approved, Hot, Active or Lost.

        Won stages and confirmed orders are Approved, unless the stage is
        marked Active (execution). Hot stages and sent quotations are Hot.
        Lost opportunities are Lost. Unclassified drafts stay out of the board.
        """
        self.ensure_one()
        opportunity = self.opportunity_id
        stage = opportunity.stage_id if opportunity else self.env["crm.stage"]
        if opportunity and not opportunity.active:
            return "lost"
        if self.state == "cancel":
            return "lost"
        if stage.bo_dashboard_bucket == "active" and (self.state == "sale" or stage.is_won):
            return "active"
        if self.state == "sale" or stage.is_won:
            return "approved"
        if stage.bo_dashboard_bucket == "hot" or self.state == "sent":
            return "hot"
        return False

    def _bo_dashboard_local_date(self):
        """Quotation date in the user's timezone. date_order is stored in UTC."""
        self.ensure_one()
        if not self.date_order:
            return False
        return fields.Datetime.context_timestamp(self, self.date_order).date()

    @api.model
    def _bo_dashboard_int(self, value):
        if value in (None, False, ""):
            return 0
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    @api.model
    def _bo_dashboard_filter_options(self, orders):
        """Choices from the full pipeline, so one filter does not hide the others."""
        years = set()
        partners = {}
        stages = {}
        projects = {}
        for order in orders:
            local_date = order._bo_dashboard_local_date()
            if local_date:
                years.add(local_date.year)
            partner = order.partner_id.commercial_partner_id or order.partner_id
            if partner:
                partners[partner.id] = partner.name or _("No customer")
            stage = order.opportunity_id.stage_id
            if stage:
                stages[stage.id] = (stage.sequence, stage.name)
            project = order.opportunity_id
            if project:
                projects[project.id] = project.name or order.name
        return {
            "years": sorted(years, reverse=True),
            "partners": [
                {"id": partner_id, "name": name}
                for partner_id, name in sorted(partners.items(), key=lambda item: item[1].lower())
            ],
            "stages": [
                {"id": stage_id, "name": name}
                for stage_id, (_sequence, name) in sorted(stages.items(), key=lambda item: (item[1][0], item[1][1]))
            ],
            "projects": [
                {"id": project_id, "name": name}
                for project_id, name in sorted(projects.items(), key=lambda item: item[1].lower())
            ],
        }

    @api.model
    def _bo_dashboard_apply_filters(self, orders, year, month, partner_id, stage_id, project_id):
        year = self._bo_dashboard_int(year)
        month = self._bo_dashboard_int(month)
        partner_id = self._bo_dashboard_int(partner_id)
        stage_id = self._bo_dashboard_int(stage_id)
        project_id = self._bo_dashboard_int(project_id)
        if year or month:
            def _in_period(order):
                local_date = order._bo_dashboard_local_date()
                if not local_date:
                    return False
                if year and local_date.year != year:
                    return False
                if month and local_date.month != month:
                    return False
                return True
            orders = orders.filtered(_in_period)
        if partner_id:
            orders = orders.filtered(
                lambda order: (order.partner_id.commercial_partner_id or order.partner_id).id == partner_id
            )
        if stage_id:
            orders = orders.filtered(lambda order: order.opportunity_id.stage_id.id == stage_id)
        if project_id:
            orders = orders.filtered(lambda order: order.opportunity_id.id == project_id)
        return orders

    @api.model
    def get_bo_crm_dashboard_data(self, year=False, month=False, partner_id=False, stage_id=False, project_id=False):
        """Payload for the commercial dashboard.

        Filters use the quotation date (month/year, user timezone), the
        commercial customer, the CRM stage and the opportunity as project.
        """
        orders = self.search([
            "|", "|", "|",
            ("state", "=", "sale"),
            ("state", "=", "sent"),
            ("opportunity_id.stage_id.bo_dashboard_bucket", "!=", False),
            ("opportunity_id.active", "=", False),
        ])
        filter_options = self._bo_dashboard_filter_options(orders)
        orders = self._bo_dashboard_apply_filters(
            orders, year, month, partner_id, stage_id, project_id,
        )
        buckets = {
            key: {"key": key, "label": label, "amount": 0.0, "count": 0, "percent": 0.0}
            for key, label in (
                ("approved", _("Approved")),
                ("hot", _("Hot")),
                ("active", _("Active")),
                ("lost", _("Lost")),
            )
        }
        classified = self.env["sale.order"]
        for order in orders:
            bucket = order._bo_dashboard_bucket()
            if not bucket:
                continue
            classified |= order
            amount = order._bo_pipeline_amount()
            buckets[bucket]["amount"] += amount
            buckets[bucket]["count"] += 1

        total_amount = sum(item["amount"] for item in buckets.values())
        total_count = sum(item["count"] for item in buckets.values())
        for item in buckets.values():
            item["percent"] = (item["amount"] / total_amount * 100.0) if total_amount else 0.0

        approved_orders = classified.filtered(lambda order: order._bo_dashboard_bucket() == "approved")
        approved_amount = buckets["approved"]["amount"]
        approved_count = buckets["approved"]["count"]
        cycles = [
            order.bo_sales_cycle_days
            for order in approved_orders
            if order.bo_sales_cycle_days
        ]
        commission_total = sum(classified.mapped("bo_commission_amount"))

        return {
            "currency_symbol": self.env.company.currency_id.symbol or "$",
            "total_amount": total_amount,
            "total_count": total_count,
            "buckets": buckets,
            "bar": {
                "approved": buckets["approved"]["percent"],
                "hot": buckets["hot"]["percent"],
                "active": buckets["active"]["percent"],
            },
            "kpis": {
                "approved_amount": approved_amount,
                "approved_count": approved_count,
                "cycle_avg": (sum(cycles) / len(cycles)) if cycles else 0.0,
                "cycle_min": min(cycles) if cycles else 0,
                "cycle_max": max(cycles) if cycles else 0,
                "cycle_count": len(cycles),
                "close_rate_count": (
                    approved_count / total_count * 100.0
                ) if total_count else 0.0,
                "close_rate_value": (
                    approved_amount / total_amount * 100.0
                ) if total_amount else 0.0,
                "hot_amount": buckets["hot"]["amount"],
                "hot_count": buckets["hot"]["count"],
                "active_amount": buckets["active"]["amount"],
                "active_count": buckets["active"]["count"],
                "ticket_avg": (approved_amount / approved_count) if approved_count else 0.0,
                "commission_total": commission_total,
            },
            "top_customers": self._bo_dashboard_top_customers(approved_orders),
            "by_country": self._bo_dashboard_group(classified, "country"),
            "by_type": self._bo_dashboard_group(classified, "type"),
            "lines": self._bo_dashboard_lines(classified),
            "filters": filter_options,
        }

    @api.model
    def _bo_dashboard_top_customers(self, approved_orders):
        totals = {}
        for order in approved_orders:
            partner = order.partner_id.commercial_partner_id or order.partner_id
            key = partner.id or 0
            slot = totals.setdefault(key, {"name": partner.name or _("No customer"), "amount": 0.0})
            slot["amount"] += order._bo_pipeline_amount()
        ranked = sorted(totals.values(), key=lambda item: item["amount"], reverse=True)[:5]
        top = ranked[0]["amount"] if ranked else 0.0
        for item in ranked:
            item["percent"] = (item["amount"] / top * 100.0) if top else 0.0
        return ranked

    @api.model
    def _bo_dashboard_group(self, orders, kind):
        totals = {}
        for order in orders:
            if kind == "country":
                country = order.partner_id.country_id
                key = country.id or 0
                label = country.name or _("No country")
            else:
                project_type = order.bo_project_type_id
                key = project_type.id or 0
                label = project_type.name or _("No type")
            slot = totals.setdefault(key, {"name": label, "amount": 0.0})
            slot["amount"] += order._bo_pipeline_amount()
        ranked = sorted(totals.values(), key=lambda item: item["amount"], reverse=True)
        top = ranked[0]["amount"] if ranked else 0.0
        for item in ranked:
            item["percent"] = (item["amount"] / top * 100.0) if top else 0.0
        return ranked

    @api.model
    def _bo_dashboard_lines(self, orders):
        labels = {
            "approved": _("Approved"),
            "hot": _("Hot"),
            "active": _("Active"),
            "lost": _("Lost"),
        }
        rows = []
        for order in orders:
            bucket = order._bo_dashboard_bucket()
            if not bucket:
                continue
            partner = order.partner_id
            rows.append({
                "id": order.id,
                "client": partner.commercial_partner_id.name or partner.name or _("No customer"),
                "project": order.opportunity_id.name or order.name,
                "country": partner.country_id.name or "",
                "type": order.bo_project_type_id.name or "",
                "bucket": bucket,
                "bucket_label": labels[bucket],
                "amount": order._bo_pipeline_amount(),
                "commission": order.bo_commission_amount,
                "cycle": order.bo_sales_cycle_days or 0,
            })
        rows.sort(key=lambda row: row["amount"], reverse=True)
        return rows[:80]

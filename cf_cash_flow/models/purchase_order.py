# -*- coding: utf-8 -*-

import json
import logging
from datetime import timedelta

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)
from odoo.exceptions import RedirectWarning
from odoo.tools.float_utils import float_compare, float_round


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    cf_client_invoice_ids = fields.Many2many(
        comodel_name="account.move",
        relation="cf_purchase_order_client_invoice_rel",
        column1="purchase_order_id",
        column2="move_id",
        string="Facturas cliente (para pagar)",
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('company_id', '=', company_id)]",
        help="Facturas de cliente publicadas ligadas a esta orden. "
             "Sirven de puente para programar el pago de las facturas de proveedor "
             "de esta orden en el plan de pagos.",
    )
    company_currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="company_id.currency_id",
        string="Moneda compañía",
        readonly=True,
    )
    cf_bridge_order_amount = fields.Monetary(
        string="Valor de la orden",
        currency_field="currency_id",
        related="amount_total",
        help="Total de esta orden de compra.",
    )
    cf_bridge_client_total = fields.Monetary(
        string="Total facturas cliente",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Suma de las facturas cliente vinculadas a esta orden.",
    )
    cf_bridge_client_collected = fields.Monetary(
        string="Ya cobrado",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Dinero ya cobrado de las facturas cliente de esta orden.",
    )
    cf_bridge_collected_surplus = fields.Monetary(
        string="Sobrante",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Cuánto superan las facturas cliente al valor de la orden.",
    )
    cf_bridge_order_shortfall = fields.Monetary(
        string="Faltante",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Cuánto le falta a las facturas cliente para llegar al valor de la orden.",
    )
    cf_bridge_client_residual_company = fields.Monetary(
        string="Pendiente por cobrar",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Lo que aún falta por cobrar en las facturas cliente de esta orden.",
    )
    cf_bridge_vendor_residual_company = fields.Monetary(
        string="Pendiente por pagar",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Lo que aún falta por pagar en las facturas proveedor de esta orden.",
    )
    cf_bridge_coverage_gap_company = fields.Monetary(
        string="Falta para pagar proveedores",
        currency_field="currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Pendiente por pagar menos pendiente por cobrar, "
             "cuando los proveedores superan lo que falta por cobrar.",
    )
    cf_bridge_pool_total = fields.Monetary(
        string="Pendiente por cobrar",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Lo que aún falta por cobrar, sin repetir una factura cliente "
             "usada en varias órdenes.",
    )
    cf_bridge_pool_collected = fields.Monetary(
        string="Ya cobrado",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Dinero ya cobrado, sin repetir una factura cliente "
             "usada en varias órdenes.",
    )
    cf_bridge_pool_claimed = fields.Monetary(
        string="Pendiente por pagar",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Lo que aún falta por pagar en las facturas proveedor vinculadas.",
    )
    cf_bridge_pool_consumed = fields.Monetary(
        string="Ya planeado o ejecutado",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Montos de pagos a proveedor ya planeados o ejecutados.",
    )
    cf_bridge_pool_available = fields.Monetary(
        string="Disponible",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Pendiente por cobrar menos lo ya planeado o ejecutado.",
    )
    cf_bridge_pool_surplus = fields.Monetary(
        string="Sobra",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Pendiente por cobrar menos pendiente por pagar, "
             "cuando las facturas cliente superan a los proveedores.",
    )
    cf_bridge_pool_over = fields.Monetary(
        string="Falta",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_amounts",
        help="Pendiente por pagar menos pendiente por cobrar, "
             "cuando los proveedores superan a las facturas cliente.",
    )
    cf_bridge_quota_html = fields.Html(
        string="Cupo por factura proveedor",
        compute="_compute_cf_bridge_amounts",
        sanitize=False,
    )
    cf_bridge_has_mixed_currencies = fields.Boolean(
        string="Facturas en monedas distintas",
        compute="_compute_cf_bridge_amounts",
    )
    cf_bridge_active = fields.Boolean(
        string="Hay facturas cliente vinculadas",
        compute="_compute_cf_bridge_amounts",
        help="La orden no está cancelada y tiene facturas cliente vinculadas.",
    )

    def _register_hook(self):
        res = super()._register_hook()
        self._cf_sync_bridge_form()
        return res

    @api.model
    def _cf_bridge_field_labels(self):
        """Labels shown on the purchase order form."""
        return {
            "cf_bridge_order_amount": "Valor de la orden",
            "cf_bridge_client_total": "Total facturas cliente",
            "cf_bridge_collected_surplus": "Sobrante",
            "cf_bridge_order_shortfall": "Faltante",
            "cf_bridge_client_collected": "Ya cobrado",
            "cf_bridge_client_residual_company": "Pendiente por cobrar",
            "cf_bridge_vendor_residual_company": "Pendiente por pagar",
            "cf_bridge_coverage_gap_company": "Falta para pagar proveedores",
            "cf_bridge_pool_collected": "Ya cobrado",
            "cf_bridge_pool_total": "Pendiente por cobrar",
            "cf_bridge_pool_claimed": "Pendiente por pagar",
            "cf_bridge_pool_surplus": "Sobra",
            "cf_bridge_pool_over": "Falta",
            "cf_bridge_pool_consumed": "Ya planeado o ejecutado",
            "cf_bridge_pool_available": "Disponible",
            "cf_bridge_active": "Hay facturas cliente vinculadas",
            "cf_bridge_has_mixed_currencies": "Facturas en monedas distintas",
        }

    @api.model
    def _cf_sync_bridge_form(self):
        """Apply the form and its labels saved in the database."""
        try:
            with self.env.cr.savepoint():
                self._cf_sync_bridge_view()
                self._cf_sync_bridge_field_labels()
            self.env.registry.clear_cache()
        except Exception:
            _logger.exception(
                "No se pudo actualizar la pestaña Facturas cliente"
            )

    @api.model
    def _cf_sync_bridge_view(self):
        from lxml import etree
        from odoo.modules.module import get_module_path

        view = self.env.ref(
            "cf_cash_flow.view_purchase_order_form_cf_client_invoices",
            raise_if_not_found=False,
        )
        if not view:
            return
        path = get_module_path("cf_cash_flow")
        if not path:
            return
        tree = etree.parse(
            "%s/views/purchase_order_views.xml" % path
        )
        arch_node = tree.find(".//field[@name='arch']")
        if arch_node is None:
            return
        arch = "".join(
            etree.tostring(child, encoding="unicode") for child in arch_node
        )
        langs = [
            code for code, _name in self.env["res.lang"].get_installed()
        ] or ["en_US"]
        View = view.sudo()
        for code in langs:
            localized = View.with_context(lang=code)
            current = localized.arch_db or ""
            if "prorrateo" in current or "Facturas cliente (CF)" in current or (
                "cf_bridge_client_total" not in current
            ):
                localized.write({"arch_db": arch})

    @api.model
    def _cf_sync_bridge_field_labels(self):
        labels = self._cf_bridge_field_labels()
        Fields = self.env["ir.model.fields"].sudo()
        langs = [
            code for code, _name in self.env["res.lang"].get_installed()
        ] or ["en_US"]
        for name, label in labels.items():
            field = Fields.search([
                ("model", "=", "purchase.order"),
                ("name", "=", name),
            ], limit=1)
            if not field:
                continue
            for code in langs:
                localized = field.with_context(lang=code)
                if (localized.field_description or "") != label:
                    localized.write({"field_description": label})

    def _cf_bridge_company_currency(self):
        self.ensure_one()
        return self.currency_id or self.company_id.currency_id

    def _cf_bridge_amount_company(self, move, amount=None):
        """Convert move residual (or amount) to this PO currency at invoice/today rate."""
        self.ensure_one()
        if not move:
            return 0.0
        company = self.company_id
        company_currency = self._cf_bridge_company_currency()
        src_currency = move.currency_id or company.currency_id
        value = amount if amount is not None else (move.amount_residual or 0.0)
        if src_currency == company_currency:
            return value
        date = move.invoice_date or fields.Date.context_today(self)
        return src_currency._convert(value, company_currency, company, date)

    @api.model
    def _cf_bridge_collected_amount(self, move):
        """Money already collected on a client invoice (total minus residual)."""
        if not move:
            return 0.0
        return max((move.amount_total or 0.0) - (move.amount_residual or 0.0), 0.0)

    @api.model
    def _cf_bridge_to_company_currency(self, move, amount, company):
        """Convert amount in move currency to company currency."""
        if not move or not company:
            return 0.0
        company_currency = company.currency_id
        src_currency = move.currency_id or company_currency
        value = amount if amount is not None else (move.amount_residual or 0.0)
        if src_currency == company_currency:
            return value
        date = move.invoice_date or fields.Date.context_today(self)
        return src_currency._convert(value, company_currency, company, date)

    @api.model
    def _cf_bridge_line_amount_company(self, line, company):
        """Plan line amount in company currency."""
        if not line or not company:
            return 0.0
        amount = line.amount or 0.0
        company_currency = company.currency_id
        src = line.currency_id or company_currency
        if src == company_currency:
            return amount
        date = line.date or fields.Date.context_today(self)
        return src._convert(amount, company_currency, company, date)

    def _cf_linked_vendor_bills(self):
        """Vendor bills already linked to this PO by Odoo (invoice_ids)."""
        self.ensure_one()
        return self.invoice_ids.filtered(
            lambda move: move.move_type == "in_invoice" and move.state == "posted"
        )

    def _cf_bridge_orders_for_search(self):
        """POs that still count for the live bridge (not cancelled)."""
        return self.filtered(lambda order: order.state != "cancel")

    def _cf_posted_client_invoices(self):
        self.ensure_one()
        if self.state == "cancel":
            return self.env["account.move"]
        return self.cf_client_invoice_ids.filtered(
            lambda move: move.state == "posted" and move.move_type == "out_invoice"
        )

    @api.model
    def _cf_bridge_sharing_orders(
        self, clients, company, replace_order=None, replace_client_ids=None
    ):
        """Non-cancelled POs that share any of the given client invoices."""
        clients = clients.filtered(
            lambda move: move.state == "posted" and move.move_type == "out_invoice"
        )
        if not clients and not (replace_order and replace_client_ids):
            return self.env["purchase.order"]
        search_clients = clients
        if replace_client_ids:
            search_clients |= self.env["account.move"].browse(replace_client_ids)
        search_clients = search_clients.filtered(
            lambda move: move.state == "posted" and move.move_type == "out_invoice"
        )
        orders = self.env["purchase.order"]
        if search_clients:
            orders = self.search([
                ("cf_client_invoice_ids", "in", search_clients.ids),
                ("state", "!=", "cancel"),
                ("company_id", "=", company.id),
            ])
        # Only keep replace_order in the pocket if it still has client invoices.
        # Removing the last client must free its claim so the saldo returns.
        if replace_order and replace_order.state != "cancel":
            if replace_client_ids is not None:
                if replace_client_ids:
                    orders |= replace_order
                else:
                    orders -= replace_order
            elif replace_order._cf_posted_client_invoices():
                orders |= replace_order
            else:
                orders -= replace_order
        return orders.filtered(lambda order: order.state != "cancel")

    @api.model
    def _cf_bridge_bill_consumed_company(self, bill, company, exclude_line_ids=None):
        """Amounts already planeados/ejecutados on this vendor bill (company currency)."""
        PlanLine = self.env["cf.payment.plan.line"]
        domain = [
            ("move_id", "=", bill.id),
            ("line_type", "=", "invoice"),
            ("is_omitted", "=", False),
            ("state", "in", ("planeado", "parcialmente_ejecutado", "executed")),
            ("company_id", "=", company.id),
        ]
        if exclude_line_ids:
            domain.append(("id", "not in", list(exclude_line_ids)))
        lines = PlanLine.search(domain)
        return sum(
            self._cf_bridge_line_amount_company(line, company) for line in lines
        )

    @api.model
    def _cf_bridge_distribute_quotas(self, claims, pool_total, rounding):
        """Prorate the pocket across vendor claims without over-assigning.

        - If the pocket covers all claims: each bill gets exactly its claim
          (surplus stays unassigned).
        - If the pocket is short: each bill gets pool * claim / claimed.
        Uses largest-remainder rounding so many invoices still sum exactly
        to the distributable amount (avoids cent drift).
        """
        claimed_total = sum(claims.values())
        if not claims or float_compare(
            claimed_total, 0.0, precision_rounding=rounding
        ) <= 0:
            return {bill_id: 0.0 for bill_id in claims}, 0.0
        target = min(pool_total, claimed_total)
        target = float_round(target, precision_rounding=rounding)
        exact = {
            bill_id: target * (claim / claimed_total)
            for bill_id, claim in claims.items()
        }
        floors = {
            bill_id: float_round(
                value, precision_rounding=rounding, rounding_method="DOWN"
            )
            for bill_id, value in exact.items()
        }
        assigned = float_round(sum(floors.values()), precision_rounding=rounding)
        remainder = float_round(target - assigned, precision_rounding=rounding)
        # Give leftover cents to the largest fractional parts.
        order_ids = sorted(
            claims.keys(),
            key=lambda bill_id: (
                exact[bill_id] - floors[bill_id],
                claims[bill_id],
                str(bill_id),
            ),
            reverse=True,
        )
        step = rounding
        quotas = dict(floors)
        idx = 0
        while (
            float_compare(remainder, 0.0, precision_rounding=rounding) > 0
            and order_ids
        ):
            bill_id = order_ids[idx % len(order_ids)]
            # Never assign more than the bill claims.
            room = float_round(
                claims[bill_id] - quotas[bill_id], precision_rounding=rounding
            )
            if float_compare(room, 0.0, precision_rounding=rounding) > 0:
                add = min(step, room, remainder)
                quotas[bill_id] = float_round(
                    quotas[bill_id] + add, precision_rounding=rounding
                )
                remainder = float_round(
                    remainder - add, precision_rounding=rounding
                )
            idx += 1
            if idx > len(order_ids) * 5:
                break
        return quotas, target

    @api.model
    def _cf_bridge_compute_pool(
        self,
        company,
        clients=None,
        orders=None,
        replace_order=None,
        replace_client_ids=None,
        exclude_line_ids=None,
        include_collected=False,
    ):
        """Shared client pocket + proportional quota per vendor bill.

        Returns a dict with pool totals and per-bill allocations in company currency.
        No multi-OC priority: every vendor residual shares the same pocket by weight.
        """
        company_currency = company.currency_id
        rounding = company_currency.rounding or 0.01
        empty = {
            "currency": company_currency,
            "clients": self.env["account.move"],
            "orders": self.env["purchase.order"],
            "bills": self.env["account.move"],
            "pool_total": 0.0,
            "pool_collected": 0.0,
            "claimed_total": 0.0,
            "consumed_total": 0.0,
            "available": 0.0,
            "over": 0.0,
            "surplus": 0.0,
            "allocations": {},
        }
        if orders is None:
            seed_clients = clients or self.env["account.move"]
            if replace_client_ids:
                seed_clients |= self.env["account.move"].browse(replace_client_ids)
            orders = self._cf_bridge_sharing_orders(
                seed_clients,
                company,
                replace_order=replace_order,
                replace_client_ids=replace_client_ids,
            )
        all_clients = self.env["account.move"]
        for order in orders:
            if replace_order and order.id == replace_order.id and replace_client_ids is not None:
                all_clients |= self.env["account.move"].browse(replace_client_ids).filtered(
                    lambda move: move.state == "posted" and move.move_type == "out_invoice"
                )
            else:
                all_clients |= order._cf_posted_client_invoices()
        all_clients = all_clients.filtered(
            lambda move: move.state == "posted" and move.move_type == "out_invoice"
        )
        if not all_clients:
            return empty

        # Expand to every PO that touches this client set (full shared pocket).
        # Orders without client invoices are excluded so their vendor claim is released.
        orders = self._cf_bridge_sharing_orders(
            all_clients,
            company,
            replace_order=replace_order,
            replace_client_ids=replace_client_ids,
        )
        bills = self.env["account.move"]
        bill_order = {}
        for order in orders:
            if replace_order and order.id == replace_order.id and replace_client_ids is not None:
                order_has_clients = bool(
                    self.env["account.move"].browse(replace_client_ids).filtered(
                        lambda move: move.state == "posted"
                        and move.move_type == "out_invoice"
                    )
                )
            else:
                order_has_clients = bool(order._cf_posted_client_invoices())
            if not order_has_clients:
                continue
            for bill in order._cf_linked_vendor_bills():
                if bill.payment_state in ("paid", "reversed"):
                    continue
                bills |= bill
                bill_order.setdefault(bill.id, order)

        pool_total = float_round(
            sum(
                self._cf_bridge_to_company_currency(inv, None, company)
                for inv in all_clients
            ),
            precision_rounding=rounding,
        )
        pool_collected = float_round(
            sum(
                self._cf_bridge_to_company_currency(
                    inv, self._cf_bridge_collected_amount(inv), company
                )
                for inv in all_clients
            ),
            precision_rounding=rounding,
        )
        claims = {}
        for bill in bills:
            claim = float_round(
                self._cf_bridge_to_company_currency(bill, None, company),
                precision_rounding=rounding,
            )
            if float_compare(claim, 0.0, precision_rounding=rounding) > 0:
                claims[bill.id] = claim
        claimed_total = float_round(
            sum(claims.values()), precision_rounding=rounding
        )
        # Pending collection alone drops to zero once the client invoices are
        # paid. Funding a vendor payment also uses money already collected.
        distributable = pool_total
        if include_collected:
            distributable = float_round(
                pool_total + pool_collected, precision_rounding=rounding
            )
        quotas, _target = self._cf_bridge_distribute_quotas(
            claims, distributable, rounding
        )

        allocations = {}
        consumed_total = 0.0
        for bill in bills:
            claim = claims.get(bill.id, 0.0)
            quota = quotas.get(bill.id, 0.0)
            consumed = float_round(
                self._cf_bridge_bill_consumed_company(
                    bill, company, exclude_line_ids=exclude_line_ids
                ),
                precision_rounding=rounding,
            )
            consumed_total += consumed
            available = float_round(
                max(quota - consumed, 0.0), precision_rounding=rounding
            )
            order = bill_order.get(bill.id)
            allocations[bill.id] = {
                "bill": bill,
                "order": order,
                "claim": claim,
                "quota": quota,
                "consumed": consumed,
                "available": available,
                "short": float_round(
                    max(claim - quota, 0.0), precision_rounding=rounding
                ),
            }

        consumed_total = float_round(consumed_total, precision_rounding=rounding)
        over = float_round(
            max(claimed_total - distributable, 0.0), precision_rounding=rounding
        )
        surplus = float_round(
            max(distributable - claimed_total, 0.0), precision_rounding=rounding
        )
        available = float_round(
            max(distributable - consumed_total, 0.0), precision_rounding=rounding
        )
        return {
            "currency": company_currency,
            "clients": all_clients,
            "orders": orders,
            "bills": bills,
            "pool_total": pool_total,
            "pool_collected": pool_collected,
            "claimed_total": claimed_total,
            "consumed_total": consumed_total,
            "available": available,
            "over": over,
            "surplus": surplus,
            "allocations": allocations,
        }

    def _cf_bridge_pool_for_order(
        self, replace_client_ids=None, exclude_line_ids=None, include_collected=False
    ):
        self.ensure_one()
        clients = (
            self.env["account.move"].browse(replace_client_ids)
            if replace_client_ids is not None
            else self._cf_posted_client_invoices()
        )
        return self._cf_bridge_compute_pool(
            self.company_id,
            clients=clients,
            replace_order=self,
            replace_client_ids=(
                replace_client_ids
                if replace_client_ids is not None
                else self._cf_posted_client_invoices().ids
            ),
            exclude_line_ids=exclude_line_ids,
            include_collected=include_collected,
        )

    def _cf_bridge_invalidate_amounts(self):
        """Refresh bridge totals after plan lines change (consumed/available)."""
        if not self:
            return
        self.invalidate_recordset([
            "cf_bridge_client_residual_company",
            "cf_bridge_vendor_residual_company",
            "cf_bridge_coverage_gap_company",
            "cf_bridge_order_amount",
            "cf_bridge_client_total",
            "cf_bridge_client_collected",
            "cf_bridge_collected_surplus",
            "cf_bridge_order_shortfall",
            "cf_bridge_pool_total",
            "cf_bridge_pool_collected",
            "cf_bridge_pool_claimed",
            "cf_bridge_pool_consumed",
            "cf_bridge_pool_available",
            "cf_bridge_pool_over",
            "cf_bridge_pool_surplus",
            "cf_bridge_quota_html",
            "cf_bridge_has_mixed_currencies",
            "cf_bridge_active",
        ])

    def _cf_bridge_quota_html_from_pool(self, pool):
        currency = pool["currency"]
        if not pool["allocations"]:
            return False
        rows = []
        for alloc in sorted(
            pool["allocations"].values(),
            key=lambda item: (
                item["order"].name if item["order"] else "",
                item["bill"].name or "",
            ),
        ):
            bill = alloc["bill"]
            order = alloc["order"]
            rows.append(
                "<tr>"
                "<td>%s</td>"
                "<td>%s</td>"
                "<td class='text-end'>%s</td>"
                "<td class='text-end'>%s</td>"
                "<td class='text-end'>%s</td>"
                "<td class='text-end'>%s</td>"
                "</tr>"
                % (
                    (order.name or order.display_name) if order else "",
                    bill.name or bill.display_name,
                    currency.format(alloc["claim"]),
                    currency.format(alloc["quota"]),
                    currency.format(alloc["consumed"]),
                    currency.format(alloc["available"]),
                )
            )
        return (
            "<table class='table table-sm table-bordered mb-0'>"
            "<thead><tr>"
            "<th>Orden de compra</th><th>Factura proveedor</th>"
            "<th class='text-end'>Pendiente</th>"
            "<th class='text-end'>Asignado</th>"
            "<th class='text-end'>Usado</th>"
            "<th class='text-end'>Disponible</th>"
            "</tr></thead>"
            "<tbody>%s</tbody></table>"
            % "".join(rows)
        )

    @api.depends(
        "amount_total",
        "cf_client_invoice_ids",
        "cf_client_invoice_ids.amount_total",
        "cf_client_invoice_ids.amount_residual",
        "cf_client_invoice_ids.payment_state",
        "cf_client_invoice_ids.currency_id",
        "cf_client_invoice_ids.state",
        "invoice_ids",
        "invoice_ids.amount_residual",
        "invoice_ids.currency_id",
        "invoice_ids.state",
        "invoice_ids.move_type",
        "invoice_ids.payment_state",
        "currency_id",
        "company_id",
        "state",
    )
    def _compute_cf_bridge_amounts(self):
        for order in self:
            clients = order._cf_posted_client_invoices()
            bills = order._cf_linked_vendor_bills()
            client_total = sum(
                order._cf_bridge_amount_company(inv) for inv in clients
            )
            vendor_total = sum(
                order._cf_bridge_amount_company(bill) for bill in bills
            )
            currencies = set()
            for move in clients | bills:
                if move.currency_id:
                    currencies.add(move.currency_id.id)
            rounding = (order.currency_id or order.company_id.currency_id).rounding or 0.01
            client_total = float_round(client_total, precision_rounding=rounding)
            vendor_total = float_round(vendor_total, precision_rounding=rounding)
            client_invoice_total = float_round(sum(
                order._cf_bridge_amount_company(inv, inv.amount_total or 0.0)
                for inv in clients
            ), precision_rounding=rounding)
            collected_total = float_round(sum(
                order._cf_bridge_amount_company(
                    inv, order._cf_bridge_collected_amount(inv)
                )
                for inv in clients
            ), precision_rounding=rounding)
            order_amount = order.amount_total or 0.0
            order.cf_bridge_client_total = client_invoice_total
            order.cf_bridge_client_collected = collected_total
            # Sobrante / faltante se miden contra el valor de la orden,
            # no contra el saldo del proveedor.
            order.cf_bridge_collected_surplus = float_round(
                max(client_invoice_total - order_amount, 0.0),
                precision_rounding=rounding,
            )
            order.cf_bridge_order_shortfall = float_round(
                max(order_amount - client_invoice_total, 0.0),
                precision_rounding=rounding,
            )
            order.cf_bridge_client_residual_company = client_total
            order.cf_bridge_vendor_residual_company = vendor_total
            order.cf_bridge_coverage_gap_company = float_round(
                max(vendor_total - client_total, 0.0), precision_rounding=rounding
            )
            order.cf_bridge_has_mixed_currencies = len(currencies) > 1
            order.cf_bridge_active = bool(
                clients and order.state not in ("cancel", "done")
            )
            if clients and order.state != "cancel":
                pool = order._cf_bridge_pool_for_order()
                order.cf_bridge_pool_total = pool["pool_total"]
                order.cf_bridge_pool_collected = pool["pool_collected"]
                order.cf_bridge_pool_claimed = pool["claimed_total"]
                order.cf_bridge_pool_consumed = pool["consumed_total"]
                order.cf_bridge_pool_available = pool["available"]
                order.cf_bridge_pool_over = pool["over"]
                order.cf_bridge_pool_surplus = pool["surplus"]
                order.cf_bridge_quota_html = order._cf_bridge_quota_html_from_pool(pool)
            else:
                order.cf_bridge_pool_total = 0.0
                order.cf_bridge_pool_collected = 0.0
                order.cf_bridge_pool_claimed = 0.0
                order.cf_bridge_pool_consumed = 0.0
                order.cf_bridge_pool_available = 0.0
                order.cf_bridge_pool_over = 0.0
                order.cf_bridge_pool_surplus = 0.0
                order.cf_bridge_quota_html = False

    @api.model
    def _cf_client_pay_date_without_terms(self, invoice):
        """Date the client is paid when the invoice has no payment terms.

        The later of the open receivable date and the invoice due date
        (or the invoice date). An earlier plan date must not replace the
        due date.
        """
        lines = self.env["cf.payment.plan.line"].search([
            ("move_id", "=", invoice.id),
            ("line_type", "=", "receivable"),
            ("is_omitted", "=", False),
            ("state", "in", (
                "draft", "pending", "planeado", "parcialmente_ejecutado",
            )),
        ])
        dates = [
            line.scheduled_payment_date or line.date
            for line in lines
            if line.scheduled_payment_date or line.date
        ]
        if invoice.invoice_date_due:
            dates.append(invoice.invoice_date_due)
        elif invoice.invoice_date:
            dates.append(invoice.invoice_date)
        return max(dates) if dates else False

    @api.model
    def _cf_client_invoice_target_date(self, invoice):
        """Vendor target from one client invoice: collection date + 7 days.

        With payment terms: last due from the terms + 7.
        Without payment terms: the date the client is paid + 7.
        """
        if not invoice or invoice.move_type != "out_invoice" or invoice.state != "posted":
            return False
        if invoice.invoice_payment_term_id and invoice.invoice_date:
            currency = invoice.currency_id or invoice.company_id.currency_id
            untaxed = invoice.amount_untaxed or 0.0
            tax = (invoice.amount_total or 0.0) - untaxed
            terms = invoice.invoice_payment_term_id._compute_terms(
                date_ref=invoice.invoice_date,
                currency=currency,
                company=invoice.company_id,
                tax_amount=tax,
                tax_amount_currency=tax,
                sign=1,
                untaxed_amount=untaxed,
                untaxed_amount_currency=untaxed,
            )
            due_dates = [
                fields.Date.to_date(line.get("date"))
                for line in (terms.get("line_ids") or [])
                if line.get("date")
            ]
            if due_dates:
                return max(due_dates) + timedelta(days=7)
        pay_date = self._cf_client_pay_date_without_terms(invoice)
        if not pay_date:
            return False
        return fields.Date.to_date(pay_date) + timedelta(days=7)

    @api.model
    def _cf_vendor_bill_target_date_from_clients(self, client_invoices):
        """Latest target date among client invoices; False if none usable."""
        dates = []
        for invoice in client_invoices:
            target = self._cf_client_invoice_target_date(invoice)
            if target:
                dates.append(target)
        return max(dates) if dates else False

    def _cf_vendor_bill_schedule_target(self, bill):
        """Target payment date for a vendor bill of this PO.

        With client invoices: latest of (invoice_date + terms + 7) and open
        receivable plan dates + 7. Without clients: normal due date.
        """
        self.ensure_one()
        clients = self._cf_posted_client_invoices()
        if clients:
            PlanLine = self.env["cf.payment.plan.line"]
            target = PlanLine._cf_client_bridge_vendor_target_date(self)
            if target:
                return target
        return bill.invoice_date_due or False

    def _cf_resync_vendor_plan_dates_from_clients(self):
        """Refresh open plan lines for this PO's vendor bills after client M2M change."""
        PlanLine = self.env["cf.payment.plan.line"]
        open_states = (
            "draft", "pending", "planeado", "parcialmente_ejecutado"
        )
        for order in self._cf_bridge_orders_for_search():
            bills = order._cf_linked_vendor_bills()
            if not bills:
                continue
            clients = order._cf_posted_client_invoices()
            reason = (
                _("vínculo orden de compra / factura cliente")
                if clients
                else _("sin facturas cliente en la orden (fecha de vencimiento)")
            )
            for bill in bills:
                if bill.payment_state in ("paid", "reversed"):
                    continue
                target = order._cf_vendor_bill_schedule_target(bill)
                if not target:
                    continue
                vendor_lines = PlanLine.search([
                    ("move_id", "=", bill.id),
                    ("line_type", "=", "invoice"),
                    ("is_omitted", "=", False),
                    ("state", "in", open_states),
                    ("company_id", "=", order.company_id.id),
                ])
                vendor_lines._cf_reschedule_to_date(target, reason=reason)

    def _cf_bridge_warning_with_refs(self, message, invoices, orders):
        """Put the client invoice and purchase order under a warning."""
        invoice_names = ", ".join(
            inv.name or inv.display_name
            for inv in invoices
            if inv.name or inv.display_name
        ) or _("sin factura cliente")
        order_names = ", ".join(
            order.name or order.display_name
            for order in orders
            if order.name or order.display_name
        ) or _("sin orden de compra")
        return "%s\n%s" % (
            message,
            _("Factura Cliente: %(invoices)s\nOrden de Compra: %(orders)s") % {
                "invoices": invoice_names,
                "orders": order_names,
            },
        )

    def _cf_bridge_collect_po_warnings(self, new_client_ids=None):
        """Warnings when linking client invoices on this PO (shared pocket)."""
        warnings = []
        for order in self:
            if new_client_ids is None:
                clients = order.cf_client_invoice_ids
                replace_ids = order.cf_client_invoice_ids.ids
            else:
                clients = self.env["account.move"].browse(new_client_ids)
                replace_ids = list(new_client_ids)
            raw_clients = clients.filtered(lambda m: m.move_type == "out_invoice")
            not_posted = raw_clients.filtered(lambda m: m.state != "posted")
            if not_posted:
                warnings.append(order._cf_bridge_warning_with_refs(_(
                    "Hay facturas cliente sin publicar. Solo se tienen en "
                    "cuenta las publicadas para las fechas de pago."
                ), not_posted, order))
            posted = raw_clients.filtered(lambda m: m.state == "posted")
            if not posted:
                continue
            pool = order._cf_bridge_pool_for_order(replace_client_ids=replace_ids)
            currency = pool["currency"]
            rounding = currency.rounding or 0.01
            local_bills = order._cf_linked_vendor_bills()
            currencies = {
                m.currency_id.name
                for m in (posted | local_bills | pool["bills"] | pool["clients"])
                if m.currency_id
            }
            cur_name = currency.name or currency.display_name
            if len(currencies) > 1:
                warnings.append(order._cf_bridge_warning_with_refs(_(
                    "Las facturas están en monedas distintas (%(currencies)s). "
                    "Para compararlas se convierten a %(company_cur)s."
                ) % {
                    "currencies": ", ".join(sorted(currencies)),
                    "company_cur": cur_name,
                }, posted, order))
            sharing = pool["orders"]
            pool_clients = pool["clients"] or posted
            pool_orders = sharing or order
            if float_compare(pool["over"], 0.0, precision_rounding=rounding) > 0:
                warnings.append(order._cf_bridge_warning_with_refs(_(
                    "Para pagar los proveedores necesitas %(claimed)s, pero el "
                    "recaudo de los clientes ligados solo suma %(pool)s. "
                    "No te alcanza (faltan %(over)s %(cur)s)."
                ) % {
                    "pool": currency.format(pool["pool_total"]),
                    "claimed": currency.format(pool["claimed_total"]),
                    "over": currency.format(pool["over"]),
                    "cur": cur_name,
                }, pool_clients, pool_orders))
            else:
                po_cur = order._cf_bridge_company_currency()
                local_vendor = sum(
                    order._cf_bridge_amount_company(bill) for bill in local_bills
                )
                local_client = sum(
                    order._cf_bridge_amount_company(inv) for inv in posted
                )
                if local_bills and float_compare(
                    local_vendor,
                    local_client,
                    precision_rounding=po_cur.rounding or 0.01,
                ) > 0:
                    warnings.append(order._cf_bridge_warning_with_refs(_(
                        "Para pagar los proveedores de esta orden necesitas "
                        "%(vendors)s, pero el recaudo de los clientes ligados "
                        "solo suma %(clients)s. No te alcanza (%(cur)s)."
                    ) % {
                        "vendors": po_cur.format(local_vendor),
                        "clients": po_cur.format(local_client),
                        "cur": po_cur.name or po_cur.display_name,
                    }, posted, order))
        return warnings

    def _cf_bridge_resolve_client_ids(self, commands):
        """Apply M2M commands (SET/LINK/UNLINK/CLEAR) onto current client invoices."""
        self.ensure_one()
        ids = set(self.cf_client_invoice_ids.ids)
        for cmd in commands or []:
            if not isinstance(cmd, (list, tuple)) or not cmd:
                continue
            op = cmd[0]
            if op == 6:  # SET
                ids = set(cmd[2] or [])
            elif op == 5:  # CLEAR
                ids = set()
            elif op == 4:  # LINK
                ids.add(cmd[1])
            elif op == 3:  # UNLINK
                ids.discard(cmd[1])
        return list(ids)

    def _cf_bridge_warning_redirect(self, warnings, vals, client_ids_by_order):
        """Abort write; wizard is committed aside so RedirectWarning can open it."""
        pending = dict(vals)
        if len(self) == 1:
            pending["cf_client_invoice_ids"] = client_ids_by_order.get(
                self.id, list(self.cf_client_invoice_ids.ids)
            )
        else:
            pending["cf_client_invoice_ids"] = client_ids_by_order.get(
                self.ids[0], []
            )
        wizard = self.env["cf.bridge.warning.wizard"]._cf_create_committed({
            "warning_text": "\n\n".join(warnings),
            "action_kind": "po_write",
            "purchase_order_ids": [(6, 0, self.ids)],
            "pending_vals_json": json.dumps(pending, default=str),
        })
        action = self.env["cf.bridge.warning.wizard"]._cf_action_open(wizard)
        raise RedirectWarning(
            _("Hay advertencias al vincular facturas cliente con la orden de "
              "compra. Revíselas; puede cancelar o continuar de todos modos."),
            action,
            _("Ver advertencias"),
        )

    def _cf_bridge_release_removed_clients(self, old_clients_by_order, new_ids_by_order):
        """Free pocket claim when client invoices are unlinked; refresh sibling OCs."""
        Move = self.env["account.move"]
        for order in self:
            old_clients = old_clients_by_order.get(order.id, Move)
            new_ids = set(new_ids_by_order.get(order.id, []))
            removed = old_clients.filtered(lambda move: move.id not in new_ids)
            if not removed:
                continue
            company = order.company_id
            currency = company.currency_id
            released = sum(
                order._cf_bridge_to_company_currency(inv, None, company)
                for inv in removed
            )
            # Sibling OCs that still (or did) share these clients must refresh cupos.
            siblings = self.search([
                ("id", "!=", order.id),
                ("company_id", "=", company.id),
                ("state", "!=", "cancel"),
                ("cf_client_invoice_ids", "in", removed.ids),
            ])
            # Also siblings that share any remaining clients on this order.
            remaining = Move.browse(list(new_ids)).filtered(
                lambda move: move.state == "posted" and move.move_type == "out_invoice"
            )
            if remaining:
                siblings |= self._cf_bridge_sharing_orders(remaining, company)
                siblings -= order
            if siblings:
                siblings.invalidate_recordset([
                    "cf_bridge_pool_total",
                    "cf_bridge_pool_claimed",
                    "cf_bridge_pool_consumed",
                    "cf_bridge_pool_available",
                    "cf_bridge_pool_over",
                    "cf_bridge_quota_html",
                    "cf_bridge_client_residual_company",
                    "cf_bridge_vendor_residual_company",
                    "cf_bridge_coverage_gap_company",
                ])
            order.message_post(
                body=_(
                    "%(user)s quitó la factura cliente %(moves)s de la orden "
                    "%(order)s. Se liberan %(amount)s %(cur)s: ese dinero vuelve "
                    "a estar disponible para otras órdenes o facturas proveedor."
                ) % {
                    "user": self.env.user.display_name,
                    "moves": ", ".join(
                        removed.mapped(lambda m: m.name or m.display_name)
                    ),
                    "order": order.name or order.display_name,
                    "amount": currency.format(released) if currency else released,
                    "cur": (currency.name or currency.display_name) if currency else "",
                },
                subtype_xmlid="mail.mt_note",
            )
            for sibling in siblings:
                sibling.message_post(
                    body=_(
                        "La orden %(order)s liberó %(amount)s %(cur)s al quitar "
                        "la factura cliente %(moves)s. El disponible de "
                        "%(sibling)s se recalcula."
                    ) % {
                        "order": order.name or order.display_name,
                        "sibling": sibling.name or sibling.display_name,
                        "moves": ", ".join(
                            removed.mapped(lambda m: m.name or m.display_name)
                        ),
                        "amount": currency.format(released) if currency else released,
                        "cur": (
                            currency.name or currency.display_name
                        ) if currency else "",
                    },
                    subtype_xmlid="mail.mt_note",
                )

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        to_sync = orders.filtered(
            lambda o: o.cf_client_invoice_ids and o.state != "cancel"
        )
        to_sync._cf_resync_vendor_plan_dates_from_clients()
        return orders

    def write(self, vals):
        old_clients_by_order = {}
        new_ids_by_order = {}
        if "cf_client_invoice_ids" in vals:
            commands = vals.get("cf_client_invoice_ids")
            for order in self:
                old_clients_by_order[order.id] = order.cf_client_invoice_ids
                new_ids_by_order[order.id] = order._cf_bridge_resolve_client_ids(
                    commands
                )
            if (
                not self.env.context.get("cf_bridge_warning_confirmed")
                and not self.env.context.get("cf_from_client_vendor_bridge")
            ):
                link_changed = any(
                    set(new_ids_by_order[order.id])
                    != set(order.cf_client_invoice_ids.ids)
                    for order in self
                )
                if link_changed:
                    warnings = []
                    for order in self:
                        # Removing clients frees saldo: only warn when the new
                        # set still has clients (linking / keeping coverage issues).
                        if new_ids_by_order.get(order.id):
                            warnings.extend(
                                order._cf_bridge_collect_po_warnings(
                                    new_client_ids=new_ids_by_order.get(order.id)
                                )
                            )
                    if warnings:
                        self._cf_bridge_warning_redirect(
                            warnings, vals, new_ids_by_order
                        )
        res = super().write(vals)
        if "cf_client_invoice_ids" in vals:
            self._cf_bridge_release_removed_clients(
                old_clients_by_order, new_ids_by_order
            )
            # Orders without clients fall back to vendor due dates.
            self._cf_resync_vendor_plan_dates_from_clients()
        return res

# -*- coding: utf-8 -*-

from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    cf_bridge_quota_company = fields.Monetary(
        string="Cupo puente CF",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_quota",
        help="Cupo prorrateado del bolsillo de facturas cliente compartido "
             "entre órdenes de compra, en moneda de compañía.",
    )
    cf_bridge_quota_available_company = fields.Monetary(
        string="Cupo disponible CF",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_quota",
        help="Cupo menos montos ya planeados/ejecutados en el plan de pagos.",
    )
    cf_bridge_quota_consumed_company = fields.Monetary(
        string="Cupo usado CF",
        currency_field="company_currency_id",
        compute="_compute_cf_bridge_quota",
    )

    @api.depends(
        "amount_residual",
        "currency_id",
        "state",
        "move_type",
        "payment_state",
        "company_id",
        "line_ids.purchase_line_id.order_id.cf_client_invoice_ids",
        "line_ids.purchase_line_id.order_id.cf_client_invoice_ids.amount_residual",
        "line_ids.purchase_line_id.order_id.invoice_ids.amount_residual",
        "line_ids.purchase_line_id.order_id.state",
    )
    def _compute_cf_bridge_quota(self):
        for move in self:
            move.cf_bridge_quota_company = 0.0
            move.cf_bridge_quota_available_company = 0.0
            move.cf_bridge_quota_consumed_company = 0.0
            if move.move_type != "in_invoice" or move.state != "posted":
                continue
            orders = move.line_ids.purchase_line_id.order_id.filtered(
                lambda order: order.state != "cancel"
                and order._cf_posted_client_invoices()
            )
            if not orders:
                continue
            # Same shared pocket for any of these orders; take the first pool.
            pool = orders[:1]._cf_bridge_pool_for_order()
            alloc = pool["allocations"].get(move.id)
            if not alloc:
                continue
            move.cf_bridge_quota_company = alloc["quota"]
            move.cf_bridge_quota_available_company = alloc["available"]
            move.cf_bridge_quota_consumed_company = alloc["consumed"]

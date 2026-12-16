from odoo import models, fields, api


class SaleOrder(models.Model):
    """
    inherit sle.order for customer credit relation.
    """
    _inherit = "sale.order"

    use_credit_amount_available = fields.Boolean(default=False, string="Use Credit Amount")
    use_debit_amount_available = fields.Boolean(default=False, string="Use Debit Amount")
    is_debit_amount_available = fields.Boolean(default=False, string="Is Debit Amount Sufficient",
        compute="_compute_total_debit_amount")
    debit_ids = fields.Many2many("customer.debit", string="Customer Debit",
        compute="_compute_debit_ids")
    total_debit_amount = fields.Monetary(string="Debit Amount Total",
        currency_field="currency_id", compute="_compute_total_debit_amount",
        help="Total Debit balance available for the customer")

    @api.depends("partner_id")
    def _compute_total_debit_amount(self):
        """
        Compute total_debit_amount for partner in sale.order
        """
        for order in self:
            if order.partner_id:
                order.total_debit_amount = order.partner_id.available_debit_balance
            else:
                order.total_debit_amount = 0
            #order.is_debit_amount_available = (
            #    order.total_debit_amount >= order.amount_untaxed)
            order.is_debit_amount_available = True            
            

    @api.onchange("partner_id")
    def _compute_debit_ids(self):
        """
        Compute debit history for partner in sale.order
        """
        for order in self:
            if order.partner_id:
                order.debit_ids = self.env["customer.debit"].search(
                    [("partner_id", "=", order.partner_id.id)])
            else:
                order.debit_ids = False

    def action_confirm(self):
        """
        Inherit action_confirm to debit sale order amount from customer credit
        when use or debit credit amount available is true
        """
        res = super(SaleOrder, self).action_confirm()
        for order in self:
            if order.use_credit_amount_available and order.is_debit_amount_available:
                vals = {
                    "name": order.name,
                    "debit_amount": 0.0,
                    "credit_amount": order.amount_untaxed,
                    "partner_id": order.partner_id.id,
                    "company_id": order.company_id.id,
                }
                self.env["customer.debit"].create(vals)

            elif order.use_debit_amount_available:
                vals = {
                    "name": order.name,
                    "debit_amount": order.amount_untaxed,
                    "credit_amount": 0.0,
                    "partner_id": order.partner_id.id,
                    "company_id": order.company_id.id,
                }
                self.env["customer.debit"].create(vals)
        return res

    def action_cancel(self):
        """
        Inherit action_cancel to restore credit only if credit was used and order was confirmed.
        Prevent duplicate refund entries.
        """
        for order in self:
            if (
                order.state in ["sale"]  # only refund if previously confirmed
                and order.use_credit_amount_available
            ):
                # Check if a debit entry exists for this order
                credit_entry_exists = self.env["customer.debit"].search_count([
                    ("partner_id", "=", order.partner_id.id),
                    ("credit_amount", "=", order.amount_untaxed),
                    ("name", "=", order.name)
                ]) > 0

                # Check if credit refund was already added to avoid duplication
                refund_exists = self.env["customer.debit"].search_count([
                    ("partner_id", "=", order.partner_id.id),
                    ("debit_amount", "=", order.amount_untaxed),
                    ("name", "=", f"{order.name} (Cancelled - Credit Refund)")
                ]) > 0

                if credit_entry_exists and not refund_exists:
                    vals = {
                        "name": f"{order.name} (Cancelled - Credit Refund)",
                        "debit_amount": order.amount_untaxed,
                        "credit_amount": 0.0,
                        "partner_id": order.partner_id.id,
                        "company_id": order.company_id.id,
                    }
                    self.env["customer.debit"].create(vals)

            elif (
                order.state in ["sale"]  # only refund if previously confirmed
                and order.use_debit_amount_available
            ):
                # Check if a debit entry exists for this order
                credit_entry_exists = self.env["customer.debit"].search_count([
                    ("partner_id", "=", order.partner_id.id),
                    ("debit_amount", "=", order.amount_untaxed),
                    ("name", "=", order.name)
                ]) > 0

                # Check if credit refund was already added to avoid duplication
                refund_exists = self.env["customer.debit"].search_count([
                    ("partner_id", "=", order.partner_id.id),
                    ("credit_amount", "=", order.amount_untaxed),
                    ("name", "=", f"{order.name} (Cancelled - Debit Refund)")
                ]) > 0
                
                if credit_entry_exists and not refund_exists:
                    vals = {
                        "name": f"{order.name} (Cancelled - Debit Refund)",
                        "debit_amount": 0.0,
                        "credit_amount": order.amount_untaxed,
                        "partner_id": order.partner_id.id,
                        "company_id": order.company_id.id,
                    }
                    self.env["customer.debit"].create(vals)


        return super(SaleOrder, self).action_cancel()

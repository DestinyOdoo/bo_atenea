from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfFactoringAgreement(models.Model):
    _name = "cf.factoring.agreement"
    _description = "Factoring Agreement"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        string="Agreement Reference",
        required=True,
        tracking=True,
        default=lambda self: _("New"),
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Financial Entity",
        required=True,
        tracking=True,
    )
    factoring_line_ids = fields.One2many(
        comodel_name="cf.factoring.line",
        inverse_name="agreement_id",
        string="Factoring Lines",
    )
    discount_rate = fields.Float(
        string="Discount Rate (%)",
        help="Nominal discount rate applied by the financial entity.",
        tracking=True,
    )
    commission_rate = fields.Float(
        string="Commission (%)",
        help="Percentage commission charged over the nominal amount.",
        tracking=True,
    )
    reserve_rate = fields.Float(
        string="Reserve Fund (%)",
        help="Percentage of the nominal amount retained until customer payment.",
        tracking=True,
    )
    bank_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Bank Journal",
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help="Journal used to register the advance payment from the financial entity.",
    )
    expense_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Factoring Expense Account",
        domain="[('company_id', '=', company_id)]",
        help="Account used to register interests and commissions from factoring.",
    )
    reserve_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Reserve Fund Account",
        domain="[('company_id', '=', company_id)]",
        help="Account used to register the reserve fund retained by the financial entity.",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("in_progress", "In Progress"),
            ("closed", "Closed"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        tracking=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                seq = self.env["ir.sequence"].next_by_code("cf.factoring.agreement") or _("New")
                vals["name"] = seq
        return super().create(vals_list)


class CfFactoringLine(models.Model):
    _name = "cf.factoring.line"
    _description = "Factoring Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    agreement_id = fields.Many2one(
        comodel_name="cf.factoring.agreement",
        string="Agreement",
        ondelete="cascade",
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Customer Invoice",
        required=True,
        domain="[('move_type', 'in', ('out_invoice', 'out_refund')), "
        "('state', '=', 'posted'), ('payment_state', 'in', ('not_paid', 'partial')), "
        "('company_id', '=', company_id)]",
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        related="move_id.partner_id",
        store=True,
        readonly=True,
    )
    invoice_date = fields.Date(
        string="Invoice Date",
        related="move_id.invoice_date",
        store=True,
        readonly=True,
    )
    invoice_date_due = fields.Date(
        string="Due Date",
        related="move_id.invoice_date_due",
        store=True,
        readonly=True,
    )
    invoice_amount_total = fields.Monetary(
        string="Invoice Total",
        currency_field="currency_id",
        related="move_id.amount_total",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="move_id.currency_id",
        store=True,
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("negotiation", "In Negotiation"),
            ("advanced", "Advanced"),
            ("reconciled", "Reconciled"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="pending",
        tracking=True,
    )
    days_to_due = fields.Integer(
        string="Days to Due",
        compute="_compute_days_to_due",
        store=False,
    )
    discount_rate = fields.Float(
        string="Discount Rate (%)",
        help="Effective discount rate applied to this invoice. "
        "If empty, the agreement rate is used.",
    )
    commission_rate = fields.Float(
        string="Commission (%)",
        help="Commission percentage for this invoice. "
        "If empty, the agreement commission is used.",
    )
    reserve_rate = fields.Float(
        string="Reserve Fund (%)",
        help="Reserve percentage for this invoice. "
        "If empty, the agreement reserve is used.",
    )
    discount_amount = fields.Monetary(
        string="Interests / Discount",
        currency_field="currency_id",
        compute="_compute_financial_amounts",
        store=False,
    )
    commission_amount = fields.Monetary(
        string="Commission Amount",
        currency_field="currency_id",
        compute="_compute_financial_amounts",
        store=False,
    )
    reserve_amount = fields.Monetary(
        string="Reserve Amount",
        currency_field="currency_id",
        compute="_compute_financial_amounts",
        store=False,
    )
    net_amount = fields.Monetary(
        string="Net Amount to Receive",
        currency_field="currency_id",
        compute="_compute_financial_amounts",
        store=False,
        help="Amount effectively received after discount, commissions and reserve.",
    )
    receivable_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Receivable Account",
        domain="[('company_id', '=', company_id)]",
        help="Receivable account used to reclassify the customer invoice for factoring.",
    )
    move_advance_id = fields.Many2one(
        comodel_name="account.move",
        string="Advance Journal Entry",
        readonly=True,
        copy=False,
    )
    move_closing_id = fields.Many2one(
        comodel_name="account.move",
        string="Closing Journal Entry",
        readonly=True,
        copy=False,
        help="Journal entry that releases the reserve fund to bank when reconciling.",
    )

    @api.depends("invoice_date_due")
    def _compute_days_to_due(self):
        today = fields.Date.context_today(self)
        for line in self:
            if line.invoice_date_due:
                line.days_to_due = (line.invoice_date_due - today).days
            else:
                line.days_to_due = 0

    def _get_effective_rates(self):
        self.ensure_one()
        agreement = self.agreement_id
        discount = self.discount_rate or agreement.discount_rate or 0.0
        commission = self.commission_rate or agreement.commission_rate or 0.0
        reserve = self.reserve_rate or agreement.reserve_rate or 0.0
        return discount, commission, reserve

    @api.depends(
        "invoice_amount_total",
        "discount_rate",
        "commission_rate",
        "reserve_rate",
        "agreement_id.discount_rate",
        "agreement_id.commission_rate",
        "agreement_id.reserve_rate",
    )
    def _compute_financial_amounts(self):
        for line in self:
            nominal = line.invoice_amount_total or 0.0
            discount_rate, commission_rate, reserve_rate = line._get_effective_rates()
            discount_amount = nominal * discount_rate / 100.0
            commission_amount = nominal * commission_rate / 100.0
            reserve_amount = nominal * reserve_rate / 100.0
            net_amount = nominal - (discount_amount + commission_amount + reserve_amount)
            line.discount_amount = discount_amount
            line.commission_amount = commission_amount
            line.reserve_amount = reserve_amount
            line.net_amount = net_amount

    @api.constrains("move_id", "state")
    def _check_unique_active_factoring(self):
        """Avoid using the same invoice in more than one active factoring line."""
        for line in self:
            if not line.move_id or line.state in ("rejected", "reconciled"):
                continue
            domain = [
                ("id", "!=", line.id),
                ("move_id", "=", line.move_id.id),
                ("state", "not in", ("rejected", "reconciled")),
            ]
            other = self.search(domain, limit=1)
            if other:
                raise UserError(
                    _(
                        "Invoice %(inv)s is already used in another active factoring operation."
                    )
                    % {"inv": line.move_id.display_name}
                )

    def action_set_negotiation(self):
        for line in self:
            if line.state != "pending":
                continue
            line.state = "negotiation"

    def action_set_rejected(self):
        for line in self:
            if line.state not in ("pending", "negotiation"):
                continue
            line.state = "rejected"

    def action_set_advanced(self):
        """Mark line as advanced and generate accounting entry for the advance."""
        for line in self:
            if line.state not in ("pending", "negotiation"):
                continue
            if not line.agreement_id:
                raise UserError(_("You must link a factoring agreement before advancing."))
            agreement = line.agreement_id
            if not agreement.bank_journal_id:
                raise UserError(_("Please configure a Bank Journal on the agreement."))
            if not agreement.expense_account_id:
                raise UserError(_("Please configure a Factoring Expense Account on the agreement."))
            if line.reserve_amount and not agreement.reserve_account_id:
                raise UserError(_("Please configure a Reserve Fund Account on the agreement."))
            if not line.move_id:
                raise UserError(_("Factoring line must be linked to an invoice."))

            if line.move_advance_id:
                raise UserError(_("An advance entry already exists for this factoring line."))

            line._compute_financial_amounts()
            nominal = line.invoice_amount_total
            discount_amount = line.discount_amount
            commission_amount = line.commission_amount
            reserve_amount = line.reserve_amount
            net_amount = line.net_amount

            if net_amount <= 0.0:
                raise UserError(_("The net amount to receive must be greater than zero."))

            move_vals = {
                "move_type": "entry",
                "date": fields.Date.context_today(self),
                "journal_id": agreement.bank_journal_id.id,
                "ref": _("Factoring advance for %s") % (line.move_id.display_name,),
                "line_ids": [],
                "company_id": line.company_id.id,
            }

            lines_vals = []
            # Debit bank for net amount received
            bank_line_vals = {
                "name": _("Factoring advance"),
                "account_id": agreement.bank_journal_id.default_account_id.id,
                "debit": net_amount,
                "credit": 0.0,
                "partner_id": line.partner_id.id,
            }
            if not bank_line_vals["account_id"]:
                raise UserError(
                    _("The bank journal %s has no default account configured.")
                    % agreement.bank_journal_id.display_name
                )
            lines_vals.append((0, 0, bank_line_vals))

            # Debit factoring expenses (discount + commission)
            expense_total = discount_amount + commission_amount
            if expense_total:
                expense_line_vals = {
                    "name": _("Factoring interests and commissions"),
                    "account_id": agreement.expense_account_id.id,
                    "debit": expense_total,
                    "credit": 0.0,
                    "partner_id": line.partner_id.id,
                }
                lines_vals.append((0, 0, expense_line_vals))

            # Debit reserve fund (retained amount)
            if reserve_amount:
                reserve_line_vals = {
                    "name": _("Factoring reserve fund"),
                    "account_id": agreement.reserve_account_id.id,
                    "debit": reserve_amount,
                    "credit": 0.0,
                    "partner_id": line.partner_id.id,
                }
                lines_vals.append((0, 0, reserve_line_vals))

            # Credit receivable for nominal amount (includes reserve)
            receivable_account = line.receivable_account_id
            if not receivable_account:
                # Fallback: pick an invoice counterpart line account without relying on
                # internal_group classification (some localizations/custom configs may not
                # mark receivable accounts as asset_receivable).
                receivable_account = (
                    line.move_id.line_ids.filtered(
                        lambda aml: not aml.display_type
                        and aml.partner_id == line.move_id.partner_id
                        and (aml.debit > 0.0 or aml.credit > 0.0)
                        and aml.account_id
                    )[:1].account_id
                )

            receivable_line_vals = {
                "name": _("Factoring receivable reclassification"),
                "account_id": receivable_account.id if receivable_account else False,
                "debit": 0.0,
                "credit": nominal,
                "partner_id": line.partner_id.id,
            }
            if not receivable_line_vals["account_id"]:
                raise UserError(
                    _("The invoice %s has no receivable account line.")
                    % line.move_id.display_name
                )
            lines_vals.append((0, 0, receivable_line_vals))

            move_vals["line_ids"] = lines_vals
            move = self.env["account.move"].create(move_vals)
            move.action_post()

            line.move_advance_id = move.id
            line.state = "advanced"

    def action_set_reconciled(self):
        """Set line to reconciled and post closing entry (reserve released to bank)."""
        for line in self:
            if line.state != "advanced":
                continue
            if line.move_closing_id:
                raise UserError(_("A closing entry already exists for this factoring line."))
            if not line.move_advance_id:
                raise UserError(_("The line must have an advance entry before reconciling."))
            agreement = line.agreement_id
            if not agreement:
                raise UserError(_("You must link a factoring agreement before reconciling."))

            line._compute_financial_amounts()
            currency = line.currency_id
            reserve = currency.round(line.reserve_amount) if currency else (line.reserve_amount or 0.0)

            if reserve > 0.0:
                if not agreement.bank_journal_id:
                    raise UserError(_("Please configure a Bank Journal on the agreement."))
                if not agreement.bank_journal_id.default_account_id:
                    raise UserError(
                        _("The bank journal %s has no default account configured.")
                        % agreement.bank_journal_id.display_name
                    )
                if not agreement.reserve_account_id:
                    raise UserError(_("Please configure a Reserve Fund Account on the agreement."))

                move_vals = {
                    "move_type": "entry",
                    "date": fields.Date.context_today(self),
                    "journal_id": agreement.bank_journal_id.id,
                    "ref": _("Factoring closing – reserve release for %s")
                    % (line.move_id.display_name,),
                    "company_id": line.company_id.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "name": _("Factoring reserve released to bank"),
                                "account_id": agreement.bank_journal_id.default_account_id.id,
                                "debit": reserve,
                                "credit": 0.0,
                                "partner_id": line.partner_id.id,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": _("Factoring reserve fund clearance"),
                                "account_id": agreement.reserve_account_id.id,
                                "debit": 0.0,
                                "credit": reserve,
                                "partner_id": line.partner_id.id,
                            },
                        ),
                    ],
                }
                closing = self.env["account.move"].create(move_vals)
                closing.action_post()
                line.move_closing_id = closing.id

            line.write({"state": "reconciled"})


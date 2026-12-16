# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfPaymentPlanLineBankAllocation(models.Model):
    """Allocation of a payment to a bank account (from execute wizard)."""

    _name = "cf.payment.plan.line.bank.allocation"
    _description = "Cash Flow Payment Line Bank Allocation"
    _order = "payment_line_id, schedule_date, bank_account_id"

    payment_line_id = fields.Many2one(
        comodel_name="cf.payment.plan.line",
        string="Payment line",
        required=True,
        ondelete="cascade",
    )
    payment_line_state = fields.Selection(
        related="payment_line_id.state",
        string="Estado de la línea",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="payment_line_id.partner_id",
        string="Proveedor",
        readonly=True,
    )
    week_id = fields.Many2one(
        comodel_name="cf.payment.plan.week",
        related="payment_line_id.week_id",
        string="Week",
        store=True,
    )
    schedule_date = fields.Date(
        string="Fecha de programación",
        help="Se copia de la fecha de programación de la línea de pago y se puede cambiar.",
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank account",
        help="Puede ir vacía en el subpago que se crea al ver una línea que aún no se planeó.",
    )
    state = fields.Selection(
        selection=[
            ("borrador", "Borrador"),
            ("planificado", "Planificado"),
            ("ejecutado", "Ejecutado"),
            ("devuelto", "Devuelto"),
            ("pospuesto", "Pospuesto"),
        ],
        string="Estado",
        default="ejecutado",
        required=True,
        help="Pospuesto solo lo pone el botón Posponer de la línea de pago.",
    )
    return_reason = fields.Text(
        string="Razón",
        copy=False,
        prefetch=False,
        help="Motivo indicado al marcar el subpago como devuelto por el banco.",
    )
    amount = fields.Monetary(
        string="Amount",
        required=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="payment_line_id.currency_id",
        string="Currency",
    )

    file_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.week.file.line",
        inverse_name="allocation_id",
        string="Archivos de pago donde entró",
    )
    payment_file_id = fields.Many2one(
        comodel_name="cf.payment.plan.week.file",
        string="Archivo de pago",
        compute="_compute_payment_file_id",
        store=True,
        help="Último archivo de pago que incluye este subpago. Queda vacío si nunca "
             "entró a un archivo o si el archivo quedó deshabilitado.",
    )

    @api.depends("file_line_ids", "file_line_ids.file_id", "file_line_ids.file_id.state")
    def _compute_payment_file_id(self):
        for alloc in self:
            files = alloc.file_line_ids.mapped("file_id").filtered(
                lambda bank_file: bank_file.state != "deshabilitado"
            )
            alloc.payment_file_id = files.sorted("id")[-1:] if files else False

    @api.constrains("schedule_date", "payment_line_id")
    def _check_schedule_date_in_week_range(self):
        """The scheduled date of a subpayment must fall inside the line's week."""
        if self.env.context.get("cf_skip_week_date_check"):
            return
        for alloc in self:
            week = alloc.payment_line_id.week_id
            if not alloc.schedule_date or not week or not week.date_start or not week.date_end:
                continue
            if alloc.schedule_date < week.date_start or alloc.schedule_date > week.date_end:
                raise UserError(_(
                    "La fecha de programación del subpago (%(value)s) debe estar entre "
                    "%(start)s y %(end)s (días de la semana seleccionada)."
                ) % {
                    "value": alloc.schedule_date,
                    "start": week.date_start,
                    "end": week.date_end,
                })

    def _auto_init(self):
        res = super()._auto_init()
        self._cf_drop_bank_account_not_null()
        return res

    def _cf_drop_bank_account_not_null(self):
        """The account may be empty on the subpayment created for a bare line."""
        self.env.cr.execute("""
            SELECT is_nullable
              FROM information_schema.columns
             WHERE table_name = 'cf_payment_plan_line_bank_allocation'
               AND column_name = 'bank_account_id'
        """)
        row = self.env.cr.fetchone()
        if row and row[0] == "NO":
            self.env.cr.execute("""
                ALTER TABLE cf_payment_plan_line_bank_allocation
                ALTER COLUMN bank_account_id DROP NOT NULL
            """)

    @api.model_create_multi
    def create(self, vals_list):
        if (
            not self.env.context.get("cf_from_line_postpone")
            and any(vals.get("state") == "pospuesto" for vals in vals_list)
        ):
            raise UserError(_(
                "El estado Pospuesto solo se asigna al posponer la línea de pago."
            ))
        if (
            not self.env.context.get("cf_from_bank_return_wizard")
            and any(vals.get("state") == "devuelto" for vals in vals_list)
        ):
            raise UserError(_(
                "Un subpago solo se marca como devuelto con el botón "
                "Devuelto por el banco."
            ))
        records = super().create(vals_list)
        if not self.env.context.get("cf_skip_subpayment_log"):
            records._cf_log_subpayment_created()
        if not self.env.context.get("cf_skip_parent_sync"):
            records._cf_sync_parent_state_from_subpayments()
        return records

    def _cf_is_plan_or_system_write(self):
        """True when the payment plan / system is writing, not a manual UI edit.

        Manual locks (executed, returned, postponed) must not block plan
        generation, the client↔vendor bridge, file execution, postpone, etc.
        """
        ctx = self.env.context
        return bool(
            ctx.get("cf_payment_plan_auto_line")
            or ctx.get("cf_from_client_vendor_bridge")
            or ctx.get("cf_allow_executed_alloc_write")
            or ctx.get("cf_from_file_executed")
            or ctx.get("cf_from_bank_return_wizard")
            or ctx.get("cf_from_line_postpone")
            or ctx.get("cf_allow_postponed_alloc_write")
            or ctx.get("cf_from_reset_draft_wizard")
            or ctx.get("cf_from_executed_button")
        )

    def write(self, vals):
        """The inner state can be changed by hand on any payment line.

        Account, amount and schedule date stay locked once the line left
        draft or pending, except the schedule date while it is still planned.
        Plan/system writes skip those manual locks.
        """
        system_write = self._cf_is_plan_or_system_write()
        if (
            not system_write
            and self.filtered(lambda alloc: alloc.state == "ejecutado")
            and not (
                self.env.context.get("cf_from_bank_return_wizard")
                and vals.get("state") == "devuelto"
            )
        ):
            raise UserError(_(
                "Un subpago ejecutado no se puede modificar. "
                "Únicamente se puede cambiar mediante el botón Devuelto por el banco."
            ))
        if not system_write and self.filtered(lambda alloc: alloc.state == "devuelto"):
            raise UserError(_(
                "Un subpago devuelto por el banco no se puede modificar. "
                "El historial queda como estaba y el pago se programó de nuevo."
            ))
        if (
            not system_write
            and self.filtered(lambda alloc: alloc.state == "pospuesto")
            and not self.env.context.get("cf_allow_postponed_alloc_write")
        ):
            raise UserError(_(
                "Un subpago pospuesto no se puede modificar. "
                "Vuelva la línea a borrador si necesita replanearlo."
            ))
        if (
            not system_write
            and vals.get("state") == "pospuesto"
            and not self.env.context.get("cf_from_line_postpone")
        ):
            raise UserError(_(
                "El estado Pospuesto solo se asigna al posponer la línea de pago."
            ))
        returning = self.browse()
        if vals.get("state") == "devuelto":
            if not self.env.context.get("cf_from_bank_return_wizard"):
                raise UserError(_(
                    "Un subpago solo se marca como devuelto con el botón "
                    "Devuelto por el banco."
                ))
            reason = (vals.get("return_reason") or "").strip()
            if not reason:
                raise UserError(_(
                    "Indique la razón de la devolución con el botón Devuelto por el banco."
                ))
            vals = dict(vals, return_reason=reason)
            returning = self.filtered(lambda alloc: alloc._cf_can_bank_return())
        locked_fields = set(vals) - {"state", "return_reason"}
        if locked_fields and not system_write:
            locked = self.filtered(
                lambda alloc: alloc.payment_line_id
                and not alloc.payment_line_id.is_omitted
                and alloc.payment_line_id.state not in (
                    "draft", "pending", "planeado", "parcialmente_ejecutado"
                )
            )
            if locked and locked_fields - {"schedule_date"}:
                raise UserError(_(
                    "En un pago que ya no está en borrador solo se puede cambiar el estado del reparto."
                ))
            if "schedule_date" in locked_fields:
                not_planned = self.filtered(
                    lambda alloc: alloc.payment_line_id
                    and alloc.payment_line_id.state not in (
                        "draft", "pending", "planeado", "parcialmente_ejecutado"
                    )
                )
                if not_planned:
                    raise UserError(_(
                        "La fecha de programación solo se cambia mientras el pago está planeado."
                    ))
        previous_state = {}
        previous_values = {}
        tracked = {"state", "schedule_date", "bank_account_id", "amount", "return_reason"}
        if tracked.intersection(vals):
            previous_values = {
                alloc.id: {
                    "state": alloc.state,
                    "schedule_date": alloc.schedule_date,
                    "bank_account_id": alloc.bank_account_id,
                    "amount": alloc.amount,
                    "return_reason": alloc.return_reason,
                }
                for alloc in self
            }
        if "state" in vals:
            previous_state = {alloc.id: alloc.state for alloc in self}
        result = super().write(vals)
        if previous_values and not self.env.context.get("cf_skip_subpayment_log"):
            self._cf_log_subpayment_changes(previous_values)
        if "state" in vals:
            changed = self.filtered(
                lambda alloc: previous_state.get(alloc.id) == "planificado"
                and alloc.state != "planificado"
            )
            if changed:
                changed._cf_disable_files_leaving_planificado()
        # Any change on a subpayment recalculates the payment line state.
        # A bank return syncs after its replacement exists, not before.
        if (
            tracked.intersection(vals)
            and not returning
            and not self.env.context.get("cf_skip_parent_sync")
        ):
            self._cf_sync_parent_state_from_subpayments()
        if returning:
            returning._cf_replace_after_bank_return()
        return result

    def _cf_can_bank_return(self):
        self.ensure_one()
        return self.state == "ejecutado"

    def action_bank_return(self):
        """Ask for the return reason, then mark the subpayment as returned."""
        self.ensure_one()
        if not self._cf_can_bank_return():
            raise UserError(_(
                "Solo un subpago ejecutado se puede marcar como devuelto por el banco."
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("Devuelto por el banco"),
            "res_model": "cf.payment.plan.line.bank.return.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_allocation_id": self.id},
        }

    def _cf_replace_after_bank_return(self):
        """A returned subpayment stays as history. The same payment is scheduled again."""
        Allocation = self.env["cf.payment.plan.line.bank.allocation"]
        lines = self.env["cf.payment.plan.line"]
        for alloc in self:
            # Mark the same row in any executed bank-file history as returned.
            file_links = alloc.file_line_ids.filtered(
                lambda fl: fl.state != "devuelto"
            )
            if file_links:
                file_links.with_context(cf_file_line_system_write=True).write({
                    "state": "devuelto",
                })
            Allocation.with_context(
                cf_skip_subpayment_log=True,
                cf_skip_week_date_check=True,
            ).create({
                "payment_line_id": alloc.payment_line_id.id,
                "bank_account_id": alloc.bank_account_id.id,
                "amount": alloc.amount,
                "schedule_date": alloc.schedule_date,
                "state": "borrador",
            })
            lines |= alloc.payment_line_id
            if alloc.payment_line_id:
                account = alloc.bank_account_id.display_name or _("sin cuenta")
                reason = (alloc.return_reason or "").strip() or _("sin razón")
                alloc.payment_line_id._cf_log_line_event(_(
                    "El usuario %(user)s marcó como devuelto por el banco el subpago "
                    "%(account)s (%(amount)s) de %(line)s. Razón: %(reason)s. "
                    "Se creó otro con los mismos datos en borrador."
                ) % {
                    "user": self.env.user.display_name,
                    "account": account,
                    "amount": alloc.amount,
                    "reason": reason,
                    "line": alloc.payment_line_id._cf_line_chatter_label(),
                })
        # The line state follows its subpayments: Planeado, Parcialmente
        # Ejecutado or Ejecutado depending on what is executed and what is open.
        self._cf_sync_lines(lines)

    def _cf_subpayment_state_label(self, value):
        labels = dict(self._fields["state"]._description_selection(self.env))
        return labels.get(value) or value or _("vacío")

    def _cf_subpayment_value_label(self, field_name, value):
        if field_name == "state":
            return self._cf_subpayment_state_label(value)
        if field_name == "schedule_date":
            return value or _("sin fecha")
        if field_name == "bank_account_id":
            return value.display_name if value else _("sin cuenta")
        if field_name == "amount":
            return value if value is not False and value is not None else _("vacío")
        if field_name == "return_reason":
            text = (value or "").strip()
            return text or _("sin razón")
        return value or _("vacío")

    def _cf_log_subpayment_created(self):
        """Record each new subpayment on the payment line chatter."""
        state_labels = dict(self._fields["state"]._description_selection(self.env))
        for alloc in self:
            if not alloc.payment_line_id:
                continue
            account = alloc.bank_account_id.display_name or _("sin cuenta")
            alloc.payment_line_id._cf_log_line_event(_(
                "El usuario %(user)s creó el subpago %(account)s (%(amount)s) "
                "de %(line)s en estado %(state)s con fecha %(date)s."
            ) % {
                "user": self.env.user.display_name,
                "account": account,
                "amount": alloc.amount,
                "line": alloc.payment_line_id._cf_line_chatter_label(),
                "state": state_labels.get(alloc.state, alloc.state or _("vacío")),
                "date": alloc.schedule_date or _("sin fecha"),
            })

    def _cf_log_subpayment_changes(self, previous_values):
        """Record subpayment field changes on the payment line chatter."""
        tracked = ("state", "schedule_date", "bank_account_id", "amount", "return_reason")
        labels = {
            "state": _("estado"),
            "schedule_date": _("fecha"),
            "bank_account_id": _("cuenta"),
            "amount": _("monto"),
            "return_reason": _("razón"),
        }
        for alloc in self:
            previous = previous_values.get(alloc.id) or {}
            changes = []
            for field_name in tracked:
                old = previous.get(field_name)
                new = alloc[field_name]
                if field_name == "return_reason":
                    old_cmp = (old or "").strip()
                    new_cmp = (new or "").strip()
                    if old_cmp == new_cmp:
                        continue
                elif field_name == "amount":
                    if float(old or 0.0) == float(new or 0.0):
                        continue
                elif old == new:
                    continue
                changes.append(_("%s %s → %s") % (
                    labels[field_name],
                    self._cf_subpayment_value_label(field_name, old),
                    self._cf_subpayment_value_label(field_name, new),
                ))
            if not changes or not alloc.payment_line_id:
                continue
            account = alloc.bank_account_id.display_name or _("sin cuenta")
            alloc.payment_line_id._cf_log_line_event(_(
                "El usuario %(user)s cambió el subpago %(account)s (%(amount)s) de %(line)s: %(changes)s."
            ) % {
                "user": self.env.user.display_name,
                "account": account,
                "amount": alloc.amount,
                "line": alloc.payment_line_id._cf_line_chatter_label(),
                "changes": ", ".join(changes),
            })

    def unlink(self):
        if (
            not self.env.context.get("cf_allow_returned_unlink")
            and self.filtered(lambda alloc: alloc.state == "devuelto")
        ):
            raise UserError(_(
                "Un subpago devuelto por el banco no se puede eliminar."
            ))
        if self.filtered(lambda alloc: alloc.state == "pospuesto"):
            raise UserError(_(
                "Un subpago pospuesto no se puede eliminar. "
                "Vuelva la línea a borrador si necesita replanearlo."
            ))
        if not self.env.context.get("cf_skip_subpayment_log"):
            state_labels = dict(self._fields["state"]._description_selection(self.env))
            for alloc in self:
                if not alloc.payment_line_id:
                    continue
                account = alloc.bank_account_id.display_name or _("sin cuenta")
                alloc.payment_line_id._cf_log_line_event(_(
                    "El usuario %(user)s eliminó el subpago %(account)s (%(amount)s) "
                    "de %(line)s en estado %(state)s."
                ) % {
                    "user": self.env.user.display_name,
                    "account": account,
                    "amount": alloc.amount,
                    "line": alloc.payment_line_id._cf_line_chatter_label(),
                    "state": state_labels.get(alloc.state, alloc.state or _("vacío")),
                })
        planned = self.filtered(lambda alloc: alloc.state == "planificado")
        if planned:
            planned._cf_disable_files_leaving_planificado()
        lines = self.mapped("payment_line_id")
        result = super().unlink()
        if not self.env.context.get("cf_skip_parent_sync"):
            self._cf_sync_lines(lines)
        return result

    def _cf_disable_files_leaving_planificado(self, include_executed=False):
        """A bank file is disabled when one of its saved subpayments leaves Planificado.

        An executed bank file is never disabled under any circumstance.
        """
        skipped = ("ejecutado", "deshabilitado")
        links = self.env["cf.payment.plan.week.file.line"].sudo().search([
            ("allocation_id", "in", self.ids),
            ("state", "=", "planificado"),
        ])
        files = links.mapped("file_id").filtered(
            lambda bank_file: bank_file.state not in skipped
        )
        if files:
            files.with_context(cf_file_state_system=True).sudo().write({
                "state": "deshabilitado",
            })

    def _cf_sync_parent_state_from_subpayments(self):
        """Recalculate the payment line state from its subpayments."""
        self._cf_sync_lines(self.mapped("payment_line_id"))

    @api.model
    def _cf_sync_lines(self, lines):
        """Recalculate the state of payable lines from their subpayments.

        - Some Ejecutado and none open (Planificado or Borrador): Ejecutado.
        - Some Ejecutado and some open: Parcialmente Ejecutado.
        - None Ejecutado and some open: Planeado.
        - None Ejecutado, none Planificado, all in Borrador: Borrador (draft).
        Devuelto and Pospuesto are history and never keep a line open.
        Lines in draft, pending, postponed, cancelled or other manual
        states are left alone.
        """
        for line in lines.exists():
            if line.line_type not in ("fixed", "invoice") or line.is_omitted:
                continue
            if line.state not in (
                "draft", "pending", "planeado", "parcialmente_ejecutado", "executed"
            ):
                continue
            allocations = line.bank_allocation_ids
            if not allocations:
                continue
            states = set(allocations.mapped("state"))
            has_executed = "ejecutado" in states
            has_open = bool(states & {"planificado", "borrador"})
            if not has_executed and "planificado" not in states and "borrador" in states:
                # Nothing planned or paid is left: the line goes back to draft.
                new_state = "draft"
            elif has_executed and not has_open:
                new_state = "executed"
            elif has_executed and has_open:
                new_state = "parcialmente_ejecutado"
            elif has_open:
                new_state = "planeado"
            else:
                continue
            if line.state == new_state:
                continue
            line.with_context(
                cf_from_executed_button=True,
                cf_skip_file_disable_on_execute=bool(
                    self.env.context.get("cf_from_file_executed")
                ),
            ).write({"state": new_state})

# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfPaymentPlanPostponeWizard(models.TransientModel):
    """Ask the dates of the replacement line when a payment is postponed."""

    _name = "cf.payment.plan.postpone.wizard"
    _description = "Posponer línea de pago"

    line_ids = fields.Many2many(
        comodel_name="cf.payment.plan.line",
        relation="cf_payment_plan_postpone_wizard_line_rel",
        string="Líneas",
        required=True,
    )
    next_week_start = fields.Date(
        string="Semana siguiente desde",
        compute="_compute_next_week",
    )
    next_week_end = fields.Date(
        string="Semana siguiente hasta",
        compute="_compute_next_week",
    )
    date = fields.Date(
        string="Fecha de pago",
        required=True,
        help="Fecha de pago de la línea de reemplazo. Tiene que estar en la semana siguiente.",
    )
    scheduled_payment_date = fields.Date(
        string="Fecha de programación",
        required=True,
        help="Fecha de programación de la línea de reemplazo. Tiene que estar en la semana siguiente.",
    )

    date_max = fields.Date(
        string="Fecha máxima de pago",
        help="Fecha máxima de pago de la línea de reemplazo (solo pagos a proveedores). "
        "No puede ser anterior a la fecha de pago.",
    )
    has_payable = fields.Boolean(compute="_compute_has_payable")

    @api.depends("line_ids", "line_ids.line_type")
    def _compute_has_payable(self):
        for wizard in self:
            wizard.has_payable = any(
                line.line_type != "receivable" for line in wizard.line_ids
            )

    @api.depends("line_ids")
    def _compute_next_week(self):
        for wizard in self:
            line = wizard.line_ids[:1]
            if line:
                start, end = line._cf_next_week_range()
            else:
                start = end = False
            wizard.next_week_start = start
            wizard.next_week_end = end

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line_ids = self.env.context.get("default_line_ids") or []
        line = self.env["cf.payment.plan.line"].browse(line_ids)[:1]
        if line:
            start, end = line._cf_next_week_range()
            default = line.date + timedelta(days=7)
            if not start <= default <= end:
                default = start
            res.setdefault("date", default)
            res.setdefault("scheduled_payment_date", default)
            if line.date_max:
                res.setdefault("date_max", max(line.date_max, default))
            else:
                res.setdefault("date_max", default)
        return res

    def action_confirm(self):
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda line: not line.is_omitted
            and line.state in ("draft", "pending", "parcialmente_ejecutado")
        )
        if not lines:
            raise UserError(_("No hay líneas para posponer."))
        ranges = {line._cf_next_week_range() for line in lines}
        if len(ranges) > 1:
            raise UserError(_("Las líneas a posponer tienen que ser de la misma semana."))
        start, end = ranges.pop()
        errors = []
        if not start <= self.date <= end:
            errors.append(_(
                "La fecha de pago (%(value)s) debe estar entre %(start)s y %(end)s "
                "(semana siguiente)."
            ) % {"value": self.date, "start": start, "end": end})
        if not start <= self.scheduled_payment_date <= end:
            errors.append(_(
                "La fecha de programación (%(value)s) debe estar entre %(start)s y %(end)s "
                "(semana siguiente)."
            ) % {"value": self.scheduled_payment_date, "start": start, "end": end})
        if any(line.line_type != "receivable" for line in lines):
            if not self.date_max:
                errors.append(_("La fecha máxima de pago es obligatoria."))
            elif self.date and self.date_max < self.date:
                errors.append(_(
                    "La fecha máxima de pago (%(max)s) no puede ser anterior a la "
                    "fecha de pago (%(date)s)."
                ) % {"max": self.date_max, "date": self.date})
        if errors:
            raise UserError("\n".join(errors))
        lines.with_context(
            cf_postpone_date=self.date,
            cf_postpone_scheduled_date=self.scheduled_payment_date,
            cf_postpone_date_max=self.date_max,
        ).action_set_postponed()
        return {"type": "ir.actions.act_window_close"}

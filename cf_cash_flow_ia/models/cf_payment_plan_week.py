# -*- coding: utf-8 -*-

import json
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.translate import _

_logger = logging.getLogger(__name__)

AI_ACTION_MAP = {
    "execute": "execute",
    "collect": "execute",
    "postpone": "postpone",
    "cancel": "cancel",
    "paid_previously": "paid_previously",
    "keep_pending": "keep_pending",
    "pending": "keep_pending",
    "factoring": "factoring",
    "factor": "factoring",
}


class CfPaymentPlanWeek(models.Model):
    _inherit = "cf.payment.plan.week"

    ai_treasury_plan = fields.Text(
        string="AI treasury payment plan",
        copy=False,
        readonly=True,
        help="Detailed explanation from the AI advisor on how to manage payments this week.",
    )
    ai_treasury_summary = fields.Text(
        string="AI treasury summary",
        copy=False,
        readonly=True,
    )
    ai_treasury_last_run = fields.Datetime(
        string="AI treasury review date",
        copy=False,
        readonly=True,
    )
    ai_treasury_response = fields.Text(
        string="AI raw response",
        copy=False,
        readonly=True,
        help="Raw JSON from the last treasury review. Shown in the form only to AI managers.",
    )

    def _ai_reload_form_action(self, title, message, notif_type="success"):
        """Show a notification and reload the week form so the user sees changes."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notif_type,
                "sticky": False,
                "next": {
                    "type": "ir.actions.act_window",
                    "name": self.display_name,
                    "res_model": self._name,
                    "res_id": self.id,
                    "view_mode": "form",
                    "views": [(False, "form")],
                    "target": "current",
                },
            },
        }

    def action_ai_treasury_review(self):
        self.ensure_one()
        if self.state == "complete":
            raise UserError(_("Cannot run AI treasury review on a completed week."))
        service = self.env["cf.cash.flow.ai.service"]
        result = service.review_week_treasury(self)
        treasury_plan = (
            result.get("treasury_plan")
            or result.get("payment_plan_explanation")
            or result.get("summary")
            or ""
        )
        self.write({
            "ai_treasury_summary": result.get("summary") or "",
            "ai_treasury_plan": treasury_plan,
            "ai_treasury_last_run": fields.Datetime.now(),
            "ai_treasury_response": json.dumps(result, ensure_ascii=False, indent=2),
        })
        updated = self._apply_ai_line_actions_from_result(result, persist_only=True)
        self.message_post(
            body=_(
                "AI treasury review generated. Suggested actions stored on "
                "%(count)s line(s); payments recommended to pay were marked as "
                "pre-plan with scheduled payment date on the company payment day."
            ) % {"count": updated},
            subtype_xmlid="mail.mt_note",
        )
        return self._ai_reload_form_action(
            _("Treasury review ready"),
            _(
                "%(count)s line(s) updated. Open the Payments and Cartera tabs to see "
                "AI actions, scheduled payment date and pre-planned lines, or the "
                "AI Treasury tab for the explanation."
            ) % {"count": updated},
        )

    def _apply_ai_line_actions_from_result(self, result, persist_only=True):
        """Write suggested actions on lines. If persist_only=False, also run Odoo actions.

        Lines with action ``execute`` (or explicit preplan=true) get ``preplan=True``
        so they appear in weekly pre-planning totals.
        """
        self.ensure_one()
        line_actions = (
            result.get("line_actions")
            or result.get("recommendations")
            or []
        )
        # Optional dedicated list for cartera; merge into the same processor.
        receivable_actions = result.get("receivable_line_actions") or []
        if receivable_actions:
            line_actions = list(line_actions) + list(receivable_actions)
        if not line_actions:
            return 0

        line_model = self.env["cf.payment.plan.line"]
        updated = 0
        for item in line_actions:
            line_id = item.get("line_id")
            if not line_id:
                continue
            try:
                line_id = int(line_id)
            except (TypeError, ValueError):
                continue
            line = line_model.browse(line_id)
            if not line.exists() or line.week_id != self:
                continue
            raw_action = (item.get("action") or item.get("suggested_action") or "").strip().lower()
            action = AI_ACTION_MAP.get(raw_action)
            if not action:
                continue
            reason = item.get("reason") or item.get("action_reason") or ""
            vals = {
                "ai_suggested_action": action,
                "ai_suggested_action_reason": reason,
            }
            # Visualize agent-named payments/collections as pre-planned.
            explicit_preplan = item.get("preplan")
            if explicit_preplan is True or (
                explicit_preplan is None and action == "execute"
            ):
                vals["preplan"] = True
            elif explicit_preplan is False or action in ("postpone", "cancel", "factoring"):
                vals["preplan"] = False
            # Company payment day: schedule execute lines for configured weekday.
            payment_day = self._get_payment_day_date()
            if action == "execute" and payment_day:
                vals["scheduled_payment_date"] = payment_day
            elif action in ("postpone", "cancel", "factoring", "paid_previously"):
                vals["scheduled_payment_date"] = False
            # Optional date from Gemini payload (must stay inside the week).
            raw_sched = item.get("scheduled_payment_date") or item.get("payment_date")
            if action == "execute" and raw_sched:
                try:
                    parsed = fields.Date.to_date(raw_sched)
                except (TypeError, ValueError):
                    parsed = False
                if (
                    parsed
                    and self.date_start
                    and self.date_end
                    and self.date_start <= parsed <= self.date_end
                ):
                    vals["scheduled_payment_date"] = parsed
            line.write(vals)
            updated += 1
            if not persist_only and action not in ("keep_pending", "factoring"):
                self._run_line_treasury_action(line, action)
        return updated

    def _run_line_treasury_action(self, line, action):
        """Apply treasury actions that do not require a wizard.

        ``execute`` opens a bank-allocation wizard; for AI batch apply we only
        mark pre-plan (already done) and leave the line pending for the user.
        ``factoring`` is advisory only (stored on the line for cartera).
        """
        if line.state not in ("draft", "pending"):
            return
        if action in ("execute", "factoring"):
            return
        if action == "postpone":
            line.action_set_postponed()
        elif action == "cancel":
            line.action_set_cancelled()
        elif action == "paid_previously":
            line.action_set_paid_previously()

    def action_ai_apply_treasury_actions(self):
        """Apply stored AI suggestions: pre-plan execute lines; run postpone/cancel/etc."""
        self.ensure_one()
        if not self.ai_treasury_last_run or not self.ai_treasury_response:
            raise UserError(_("Run AI treasury review first."))
        if self.state == "complete":
            raise UserError(_("Cannot apply AI suggestions on a completed week."))
        try:
            payload = json.loads(self.ai_treasury_response)
        except json.JSONDecodeError as exc:
            raise UserError(_("Stored AI response is invalid JSON.")) from exc

        # Prefer actions already stored on lines (payments + cartera).
        lines_with_suggestion = (self.payable_line_ids | self.receivable_line_ids).filtered(
            lambda line: (
                not line.is_omitted
                and line.state in ("draft", "pending")
                and line.ai_suggested_action
            )
        )
        updated = 0
        if lines_with_suggestion:
            for line in lines_with_suggestion:
                action = line.ai_suggested_action
                vals = {}
                if action == "execute":
                    vals["preplan"] = True
                    payment_day = self._get_payment_day_date()
                    if payment_day and not line.scheduled_payment_date:
                        vals["scheduled_payment_date"] = payment_day
                elif action in ("postpone", "cancel", "factoring"):
                    vals["preplan"] = False
                    vals["scheduled_payment_date"] = False
                if vals:
                    line.write(vals)
                self._run_line_treasury_action(line, action)
                updated += 1
        else:
            updated = self._apply_ai_line_actions_from_result(
                payload, persist_only=False,
            )

        if not updated:
            raise UserError(_("The AI response contains no line actions to apply."))

        self.message_post(
            body=_(
                "Applied AI suggested actions on %(count)s line(s). "
                "Lines marked Execute were set as pre-plan with scheduled payment "
                "date on the company payment day; postpone/cancel/already-paid were "
                "applied. Factoring remains advisory. Execute still requires "
                "confirming each payment/collection with the bank wizard."
            ) % {"count": updated},
            subtype_xmlid="mail.mt_note",
        )
        return self._ai_reload_form_action(
            _("Actions applied"),
            _(
                "%(count)s line(s) updated. Check Pre-plan, scheduled payment date "
                "and AI actions on the Payments and Cartera tabs."
            ) % {"count": updated},
        )

    @api.model
    def _cron_friday_ai_treasury_review(self):
        """Optional daily cron: AI review for weeks whose company payment day is today.

        The scheduled action is inactive by default; enable it in Settings →
        Technical → Scheduled Actions when automatic reviews are desired.
        """
        today = fields.Date.context_today(self)
        weekday_key = str(today.weekday())
        companies = self.env["res.company"].search([]).filtered(
            lambda company: (company.cf_payment_weekday or "4") == weekday_key
        )
        if not companies:
            _logger.info(
                "cf_cash_flow_ia payment-day cron skipped: today=%s weekday=%s "
                "matches no company payment day.",
                today,
                weekday_key,
            )
            return True
        weeks = self.search([
            ("date_start", "<=", today),
            ("date_end", ">=", today),
            ("state", "!=", "complete"),
            ("plan_id.state", "in", ("draft", "confirmed")),
            ("plan_id.company_id", "in", companies.ids),
        ])
        _logger.info(
            "cf_cash_flow_ia payment-day cron: reviewing %s week(s) for %s "
            "(companies=%s).",
            len(weeks),
            today,
            companies.mapped("name"),
        )
        for week in weeks:
            try:
                week.action_ai_treasury_review()
            except Exception:
                _logger.exception(
                    "cf_cash_flow_ia payment-day cron failed for week %s (id=%s).",
                    week.display_name,
                    week.id,
                )
        return True

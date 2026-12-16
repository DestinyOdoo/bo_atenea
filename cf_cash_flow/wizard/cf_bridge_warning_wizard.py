# -*- coding: utf-8 -*-

import json

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfBridgeWarningWizard(models.TransientModel):
    """Non-blocking bridge warning: Continuar logs to chatter, then proceeds."""

    _name = "cf.bridge.warning.wizard"
    _description = "Advertencia vínculo orden de compra / facturas cliente"

    warning_text = fields.Text(
        string="Advertencias",
        readonly=True,
        required=True,
    )
    action_kind = fields.Selection(
        selection=[
            ("plan", "Planear"),
            ("execute", "Ejecutar"),
            ("po_write", "Guardar orden de compra"),
        ],
        required=True,
    )
    line_ids = fields.Many2many(
        comodel_name="cf.payment.plan.line",
        relation="cf_bridge_warning_wizard_line_rel",
        string="Líneas",
    )
    purchase_order_ids = fields.Many2many(
        comodel_name="purchase.order",
        relation="cf_bridge_warning_wizard_po_rel",
        string="Órdenes de compra",
    )
    pending_vals_json = fields.Text(
        string="Vals pendientes",
        help="JSON de write pendiente sobre purchase.order (solo po_write).",
    )

    @api.model
    def _cf_create_committed(self, vals):
        """Create wizard in a separate committed cursor (survives RedirectWarning)."""
        wizard_id = False
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, self.env.uid, dict(self.env.context))
            wizard = env[self._name].create(vals)
            wizard_id = wizard.id
            cr.commit()
        return self.browse(wizard_id)

    @api.model
    def _cf_action_open(self, wizard):
        return {
            "type": "ir.actions.act_window",
            "name": _("Advertencia — vínculo con facturas"),
            "res_model": self._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
            "views": [[False, "form"]],
        }

    def action_continue(self):
        self.ensure_one()
        if not self.action_kind:
            raise UserError(_("Falta el tipo de acción de la advertencia."))

        note = _(
            "%(user)s fue advertido al vincular facturas cliente con la orden "
            "de compra y decidió continuar.\n\n%(warnings)s"
        ) % {
            "user": self.env.user.display_name,
            "warnings": self.warning_text or "",
        }
        for line in self.line_ids:
            line._cf_log_line_event(note)
        for order in self.purchase_order_ids:
            order.message_post(body=note, subtype_xmlid="mail.mt_note")

        if self.action_kind == "po_write":
            if not self.purchase_order_ids:
                raise UserError(_("No hay orden de compra para aplicar los cambios."))
            if not self.pending_vals_json:
                raise UserError(_("No hay cambios pendientes para aplicar."))
            vals = json.loads(self.pending_vals_json)
            if "cf_client_invoice_ids" in vals and isinstance(
                vals["cf_client_invoice_ids"], list
            ):
                ids = vals["cf_client_invoice_ids"]
                if not ids or not isinstance(ids[0], (list, tuple)):
                    vals["cf_client_invoice_ids"] = [(6, 0, ids)]
            orders = self.purchase_order_ids.with_context(
                cf_bridge_warning_confirmed=True,
            )
            orders.write(vals)
            # Full reload clears the dirty PO form that still holds the
            # pre-warning changes and would otherwise re-trigger save.
            return {
                "type": "ir.actions.client",
                "tag": "reload",
            }

        if not self.line_ids:
            raise UserError(_("No hay líneas de plan para continuar."))
        planning = self.action_kind == "plan"
        return self.line_ids.with_context(
            cf_bridge_warning_confirmed=True,
            cf_plan_payment=planning,
        )._cf_open_plan_or_execute_wizard()

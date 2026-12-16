# -*- coding: utf-8 -*-

import base64
import io
import os
import re
import tempfile
import unicodedata
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.modules import get_module_path
from odoo.tools.float_utils import float_is_zero

try:
    import xlwt
except ImportError:
    xlwt = None

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    from PIL import Image
except ImportError:
    Image = None

# The bank file uses planned lines, and only the inner rows marked Planificado.
_CF_BANK_FILE_STATES = ("planeado", "parcialmente_ejecutado")
_CF_BANK_FILE_ALLOC_STATES = ("planificado",)

# Davivienda standard workbook. Headers match the bank template, in order.
_CF_DAVI_HEADERS = (
    "Tipo de Identificación",
    "Número de Identificación",
    "Nombre",
    "Apellido",
    "Código del Banco",
    "Tipo de Producto o Servicio",
    "Número del Producto o Servicio",
    "Valor del pago o de la recarga",
    "Referencia (Opcional)",
    "Correo Electronico (Opcional)",
    "Descripción o Detalle (Opcional)",
)

# l10n_co document code -> Davivienda identification type.
# A natural person with RUT uses 12 (NIT persona natural); a company uses 03.
_CF_DAVI_ID_TYPES = {
    "national_citizen_id": "01",
    "id_document": "01",
    "foreign_resident_card": "02",
    "foreign_colombian_card": "02",
    "foreign_id_card": "02",
    "diplomatic_card": "02",
    "residence_document": "02",
    "external_id": "02",
    "rut": "03",
    "id_card": "04",
    "passport": "05",
    "niup_id": "09",
    "civil_registration": "13",
}

# Phrases matched against the destination bank name, in this order.
# Codes are the ones published by Davivienda (no leading zeros).
_CF_DAVI_BANK_CODES = (
    ("daviplata", "51"),
    ("davivienda", "51"),
    ("bancolombia", "7"),
    ("nequi", "507"),
    ("bogota", "1"),
    ("popular", "2"),
    ("corpbanca", "6"),
    ("itau", "6"),
    ("citibank", "9"),
    ("citi", "9"),
    ("gnb sudameris", "12"),
    ("sudameris", "12"),
    ("bbva", "13"),
    ("helm", "14"),
    ("colpatria", "19"),
    ("scotiabank", "19"),
    ("juriscoop", "21"),
    ("occidente", "23"),
    ("bancoldex", "31"),
    ("caja social", "32"),
    ("bcsc", "32"),
    ("agrario", "40"),
    ("paribas", "42"),
    ("bnp", "42"),
    ("mundo mujer", "47"),
    ("av villas", "52"),
    ("avvillas", "52"),
    ("banco w", "53"),
    ("bancamia", "59"),
    ("pichincha", "60"),
    ("bancoomeva", "61"),
    ("falabella", "62"),
    ("finandina", "63"),
    ("santander consumer", "813"),
    ("santander", "65"),
    ("coopcentral", "66"),
    ("banco cooperativo", "66"),
    ("mi banco", "67"),
    ("serfinanza", "69"),
    ("lulo", "70"),
    ("morgan", "71"),
    ("antioquia", "283"),
    ("jfk", "286"),
    ("cootrafa", "289"),
    ("cofinep", "291"),
    ("confiar", "292"),
    ("union colombiano", ""),
    ("giros y finanzas", "303"),
    ("banco union", "303"),
    ("coltefinanciera", "370"),
    ("coltefinaciera", "370"),
    ("coltefin", "370"),
    ("credifinanciera", "558"),
    ("ban 100", "558"),
    ("ban100", "558"),
    ("pibank", "560"),
    ("dann", "637"),
    ("iris", "637"),
    ("movii", "801"),
    ("tecnipagos", "802"),
    ("ding", "802"),
    ("powwi", "803"),
    ("uala", "804"),
    ("pactual", "805"),
    ("btg", "805"),
    ("bold", "808"),
    ("nubank", "809"),
    ("rappipay", "811"),
    ("rappi", "811"),
    ("coink", "812"),
    ("global 66", "814"),
    ("global66", "814"),
)

# Destination banks that Davivienda pays as depósitos electrónicos.
_CF_DAVI_ELECTRONIC = (
    "nequi",
    "movii",
    "powwi",
    "tecnipagos",
    "ding",
    "rappipay",
    "rappi",
    "uala",
    "bold",
    "coink",
    "global66",
    "global 66",
)

# Itaú Excel. Headers match the bank template, including the missing accents.
_CF_ITAU_HEADERS = (
    "Fecha de envio",
    "Tipo de Identificacion",
    "Numero de Identificacion del Proveedor/tercero",
    "Nombre del tercero",
    "Codigo del banco del tercero",
    "Tipo de cuenta del tercero",
    "Numero de cuenta del tercero",
    "Valor",
    "Referencia",
    "Observacion",
    "E-mail del tercero",
    "Tipo de Cuenta Origen del cliente",
    "Numero de Cuenta Origen del cliente",
)

# l10n_co document code -> Itaú identification type (Excel, without a leading zero).
_CF_ITAU_ID_TYPES = {
    "national_citizen_id": 1,
    "id_document": 1,
    "foreign_resident_card": 2,
    "foreign_colombian_card": 2,
    "foreign_id_card": 2,
    "residence_document": 2,
    "external_id": 2,
    "rut": 3,
    "id_card": 4,
    "passport": 5,
    "diplomatic_card": 17,
    "niup_id": 24,
    "civil_registration": 24,
}

# Maximum length of the identification number for each Itaú type.
# NIT is only valid with 9 or 10 digits.
_CF_ITAU_ID_MAX = {
    1: 10,
    2: 7,
    3: 10,
    4: 11,
    5: 12,
    7: 13,
    17: 10,
    24: 11,
    26: 7,
}

# Phrases matched against the destination bank name, in this order.
# Codes are Itaú's table, stored with three digits so the leading zero survives.
_CF_ITAU_BANK_CODES = (
    ("corpbanca", "014"),
    ("daviplata", "051"),
    ("davivienda", "051"),
    ("bancolombia", "007"),
    ("nequi", "507"),
    ("bogota", "001"),
    ("popular", "002"),
    ("itau", "006"),
    ("citibank", "009"),
    ("citi", "009"),
    ("sudameris", "012"),
    ("gnb colombia", "010"),
    ("gnb", "010"),
    ("bbva", "013"),
    ("colpatria", "019"),
    ("scotiabank", "019"),
    ("scotia", "008"),
    ("union colombiano", "022"),
    ("giros", "303"),
    ("banco union", "303"),
    ("occidente", "023"),
    ("bancoldex", "031"),
    ("caja social", "032"),
    ("bcsc", "032"),
    ("superior", "034"),
    ("megabanco", "036"),
    ("agrario", "040"),
    ("bancafe", "050"),
    ("av villas", "052"),
    ("avvillas", "052"),
    ("banco w", "053"),
    ("granahorrar", "054"),
    ("conavi", "055"),
    ("colmena", "057"),
    ("procredit", "058"),
    ("bancamia", "059"),
    ("pichincha", "060"),
    ("bancoomeva", "061"),
    ("banco coomeva", "061"),
    ("falabella", "062"),
    ("santander consumer", ""),
    ("santander", "065"),
    ("coopcentral", "066"),
    ("serfinanza", "069"),
    ("lulo", "070"),
    ("morgan", "071"),
    ("paycard", "077"),
    ("pse", "101"),
    ("rappipay", "151"),
    ("rappi", "151"),
    ("coltefinanciera", "370"),
    ("coltefinaciera", "370"),
    ("coltefin", "370"),
    ("skandia", "502"),
    ("credifinanciera", "558"),
    ("ban 100", "558"),
    ("ban100", "558"),
    ("pibank", "560"),
    ("dann", "637"),
    ("iris", "637"),
    ("movii", "801"),
    ("tecnipagos", "802"),
    ("ding", "802"),
    ("powwi", "803"),
    ("uala", "804"),
    ("pactual", "805"),
    ("btg", "805"),
    ("coomeva", "810"),
    ("dale", "897"),
)

# Destination banks that Itaú pays as depósito electrónico (DEP).
_CF_ITAU_ELECTRONIC = (
    "nequi",
    "movii",
    "powwi",
    "tecnipagos",
    "ding",
    "rappipay",
    "rappi",
    "uala",
    "dale",
    "daviplata",
)


class CfPaymentPlanWeekBankFile(models.Model):
    _name = "cf.payment.plan.week.file"
    _description = "Historial de archivos de pago de la semana"
    _order = "date_generated desc, id desc"

    week_id = fields.Many2one(
        comodel_name="cf.payment.plan.week",
        string="Semana",
        required=True,
        ondelete="cascade",
        index=True,
    )
    bank_id = fields.Many2one(
        comodel_name="res.bank",
        string="Banco",
        readonly=True,
    )
    name = fields.Char(
        string="Nombre del archivo",
        required=True,
        readonly=True,
    )
    date_generated = fields.Datetime(
        string="Fecha de generación",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Generado por",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    file_data = fields.Binary(
        string="Archivo",
        required=True,
        readonly=True,
        attachment=True,
    )
    file_name = fields.Char(
        string="Nombre",
        readonly=True,
    )
    line_count = fields.Integer(
        string="Cantidad de líneas",
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="week_id.currency_id",
        string="Moneda",
    )
    total_amount = fields.Monetary(
        string="Monto total",
        readonly=True,
        currency_field="currency_id",
    )
    schedule_date = fields.Date(
        string="Fecha de programación",
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ("deshabilitado", "Deshabilitado"),
            ("generado", "Generado"),
            ("ejecutado", "Ejecutado"),
        ],
        string="Estado",
        default="generado",
        required=True,
        readonly=True,
    )
    file_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.week.file.line",
        inverse_name="file_id",
        string="Subpagos del archivo",
        readonly=True,
    )

    def init(self):
        super().init()
        self.env.cr.execute(
            "UPDATE cf_payment_plan_week_file SET state = 'generado' WHERE state = 'en_proceso'"
        )

    def write(self, vals):
        if vals.get("state"):
            self._cf_check_file_state_change(vals["state"])
        return super().write(vals)

    def _cf_check_file_state_change(self, new_state):
        """Deshabilitado solo lo pone el sistema. Generado solo pasa a Ejecutado."""
        allowed = {
            ("generado", "ejecutado"),
        }
        for record in self:
            if record.state == new_state:
                continue
            if record.state == "ejecutado" and new_state == "deshabilitado":
                raise UserError(_(
                    "Un archivo de pago ejecutado no se puede deshabilitar."
                ))
            if record.state == "deshabilitado" or new_state == "deshabilitado":
                if not self.env.context.get("cf_file_state_system"):
                    raise UserError(_(
                        "El estado Deshabilitado no se puede poner ni quitar a mano."
                    ))
                if record.state == "deshabilitado" and new_state != "deshabilitado":
                    raise UserError(_(
                        "El estado Deshabilitado no se puede poner ni quitar a mano."
                    ))
                continue
            if (record.state, new_state) not in allowed:
                raise UserError(_(
                    "Desde %(current)s solo se puede pasar al estado siguiente o al anterior."
                ) % {"current": dict(record._fields["state"].selection).get(record.state)})

    def action_download_file(self):
        self.ensure_one()
        if self.state == "deshabilitado":
            raise UserError(_("Este archivo está deshabilitado y no se puede descargar."))
        filename = self.file_name or self.name or "pagos.xls"
        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/cf.payment.plan.week.file/%s/file_data/%s?download=true"
                % (self.id, filename)
            ),
            "target": "self",
        }

    def action_set_ejecutado(self):
        """Mark the file executed and move its saved subpayments to Ejecutado."""
        for record in self:
            if record.state != "generado":
                continue
            record.write({"state": "ejecutado"})
            allocations = record.file_line_ids.mapped("allocation_id").filtered(
                lambda alloc: alloc.state == "planificado"
            )
            if allocations:
                allocations.sudo().with_context(cf_from_file_executed=True).write({
                    "state": "ejecutado",
                })
            # Snapshot on the file line follows the execution of the file.
            to_mark = record.file_line_ids.filtered(
                lambda fl: fl.state == "planificado"
            )
            if to_mark:
                to_mark.with_context(cf_file_line_system_write=True).write({
                    "state": "ejecutado",
                })
        return True

    def action_view_file_subpayments_to_return(self):
        """Open the subpayments of an executed file to return them by bank."""
        self.ensure_one()
        if self.state != "ejecutado":
            raise UserError(_(
                "Solo se pueden devolver subpagos de un archivo ejecutado."
            ))
        allocations = self.file_line_ids.mapped("allocation_id")
        if not allocations:
            raise UserError(_("Este archivo no tiene subpagos guardados."))
        self.env["cf.payment.plan.week"]._cf_ensure_file_return_allocation_view()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "cf_cash_flow.action_cf_bank_allocation_file_return"
        )
        action["name"] = _("Devolver subpagos — %s") % (self.name or _("Archivo"))
        action["domain"] = [("id", "in", allocations.ids)]
        tree = self.env.ref("cf_cash_flow.view_cf_bank_allocation_file_return_tree")
        action["view_id"] = tree.id
        action["views"] = [(tree.id, "tree")]
        return action


class CfPaymentPlanWeekFileLine(models.Model):
    """Subpayment saved on a bank file, with the state it had when generated."""

    _name = "cf.payment.plan.week.file.line"
    _description = "Subpago guardado en un archivo de pago"
    _order = "file_id, id"

    file_id = fields.Many2one(
        comodel_name="cf.payment.plan.week.file",
        string="Archivo",
        required=True,
        ondelete="cascade",
        index=True,
    )
    allocation_id = fields.Many2one(
        comodel_name="cf.payment.plan.line.bank.allocation",
        string="Subpago",
        required=True,
        ondelete="cascade",
        index=True,
    )
    state = fields.Selection(
        selection=[
            ("planificado", "Planificado"),
            ("ejecutado", "Ejecutado"),
            ("devuelto", "Devuelto"),
        ],
        string="Estado guardado",
        required=True,
        readonly=True,
        default="planificado",
    )
    payment_line_id = fields.Many2one(
        comodel_name="cf.payment.plan.line",
        related="allocation_id.payment_line_id",
        string="Línea de pago",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="allocation_id.payment_line_id.partner_id",
        string="Proveedor",
        readonly=True,
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        related="allocation_id.bank_account_id",
        string="Cuenta",
        readonly=True,
    )
    schedule_date = fields.Date(
        related="allocation_id.schedule_date",
        string="Fecha de programación",
        readonly=True,
    )
    amount = fields.Monetary(
        related="allocation_id.amount",
        string="Monto",
        readonly=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="allocation_id.currency_id",
        string="Moneda",
        readonly=True,
    )
    allocation_state = fields.Selection(
        related="allocation_id.state",
        string="Estado del subpago",
        readonly=True,
    )
    return_reason = fields.Text(
        related="allocation_id.return_reason",
        string="Razón",
        readonly=True,
    )

    def write(self, vals):
        """This list is read-only: only system updates (estado) are allowed."""
        if self.env.context.get("cf_file_line_system_write"):
            return super().write(vals)
        raise UserError(_(
            "Los subpagos del historial de archivos no se pueden modificar. "
            "Use el botón Devolver."
        ))

    def action_bank_return(self):
        """Reuse the existing bank-return wizard on the linked subpayment."""
        self.ensure_one()
        if not self.allocation_id or self.allocation_id.state != "ejecutado":
            raise UserError(_(
                "Solo un subpago ejecutado se puede marcar como devuelto por el banco."
            ))
        return self.allocation_id.action_bank_return()


class IrBinary(models.AbstractModel):
    _inherit = "ir.binary"

    def _record_to_stream(self, record, field_name):
        if (
            record._name == "cf.payment.plan.week.file"
            and field_name == "file_data"
            and record.state == "deshabilitado"
        ):
            raise AccessError(_("Este archivo está deshabilitado y no se puede descargar."))
        return super()._record_to_stream(record, field_name)


class CfPaymentPlanWeek(models.Model):
    _inherit = "cf.payment.plan.week"

    bank_file_ids = fields.One2many(
        comodel_name="cf.payment.plan.week.file",
        inverse_name="week_id",
        string="Historial de archivos",
    )
    bank_file_count = fields.Integer(
        string="Archivos generados",
        compute="_compute_bank_file_count",
    )

    def _register_hook(self):
        res = super()._register_hook()
        self._cf_ensure_file_return_button()
        self._cf_ensure_file_return_allocation_view()
        return res

    @api.model
    def _cf_ensure_file_return_allocation_view(self):
        """Guarantee the return list view exists with the Devolver button."""
        View = self.env["ir.ui.view"].sudo()
        Data = self.env["ir.model.data"].sudo()
        arch = """
            <tree string="Subpagos del archivo" create="0" delete="0" edit="0">
                <field name="payment_line_id" string="Línea de pago" readonly="1"/>
                <field name="partner_id" string="Proveedor" optional="show" readonly="1"/>
                <field name="bank_account_id" string="Cuenta" readonly="1"/>
                <field name="schedule_date" string="Fecha" optional="show" readonly="1"/>
                <field name="amount" string="Monto" widget="monetary" readonly="1"/>
                <field name="currency_id" column_invisible="1"/>
                <field name="state" string="Estado" widget="cf_state_badge" readonly="1"/>
                <field name="return_reason" string="Razón" optional="hide" readonly="1"/>
                <button name="action_bank_return" type="object"
                        string="Devolver" icon="fa-reply" class="btn-link"
                        invisible="state != 'ejecutado'"/>
            </tree>
        """
        view = self.env.ref(
            "cf_cash_flow.view_cf_bank_allocation_file_return_tree",
            raise_if_not_found=False,
        )
        if not view:
            view = View.create({
                "name": "cf.payment.plan.line.bank.allocation.file.return.tree",
                "model": "cf.payment.plan.line.bank.allocation",
                "type": "tree",
                "priority": 1,
                "arch": arch,
            })
            if not Data.search([
                ("module", "=", "cf_cash_flow"),
                ("name", "=", "view_cf_bank_allocation_file_return_tree"),
            ], limit=1):
                Data.create({
                    "module": "cf_cash_flow",
                    "name": "view_cf_bank_allocation_file_return_tree",
                    "model": "ir.ui.view",
                    "res_id": view.id,
                    "noupdate": False,
                })
        elif "action_bank_return" not in (view.arch_db or ""):
            view.write({"arch_db": arch, "priority": 1})

        action = self.env.ref(
            "cf_cash_flow.action_cf_bank_allocation_file_return",
            raise_if_not_found=False,
        )
        if not action:
            action = self.env["ir.actions.act_window"].sudo().create({
                "name": "Devolver subpagos",
                "res_model": "cf.payment.plan.line.bank.allocation",
                "view_mode": "tree",
                "view_id": view.id,
                "target": "current",
                "context": str({
                    "create": False,
                    "edit": False,
                    "delete": False,
                    "cf_from_file_return_list": True,
                }),
            })
            if not Data.search([
                ("module", "=", "cf_cash_flow"),
                ("name", "=", "action_cf_bank_allocation_file_return"),
            ], limit=1):
                Data.create({
                    "module": "cf_cash_flow",
                    "name": "action_cf_bank_allocation_file_return",
                    "model": "ir.actions.act_window",
                    "res_id": action.id,
                    "noupdate": False,
                })
        elif action.view_id != view:
            action.sudo().write({"view_id": view.id})

    def _cf_ensure_file_return_button(self):
        """Insert Devolver on Historial de Archivos if the stored view is stale."""
        button = (
            '<button name="action_view_file_subpayments_to_return" type="object" '
            'string="Devolver" icon="fa-reply" class="btn-link" '
            'invisible="state != \'ejecutado\'"/>'
        )
        views = self.env["ir.ui.view"].sudo().search([
            ("model", "=", "cf.payment.plan.week"),
            ("type", "=", "form"),
        ])
        for view in views:
            arch = view.arch_db or ""
            if "bank_file_ids" not in arch:
                continue
            updated = arch
            # Con readonly=1 en el One2many Odoo no muestra bien los botones.
            updated = updated.replace(
                'name="bank_file_ids" readonly="1"',
                'name="bank_file_ids"',
            )
            if "action_view_file_subpayments_to_return" not in updated:
                exec_idx = updated.find('name="action_set_ejecutado"')
                if exec_idx >= 0:
                    close = updated.find("/>", exec_idx)
                    if close >= 0:
                        updated = (
                            updated[: close + 2]
                            + button
                            + updated[close + 2 :]
                        )
                elif 'name="action_download_file"' in updated:
                    updated = updated.replace(
                        '<button name="action_download_file"',
                        button + '<button name="action_download_file"',
                        1,
                    )
            if updated != arch:
                view.sudo().write({"arch_db": updated})

    @api.depends("bank_file_ids")
    def _compute_bank_file_count(self):
        for week in self:
            week.bank_file_count = len(week.bank_file_ids)

    def action_generate_bank_files(self):
        """One workbook per origin bank, stored on the week.

        Each planned allocation marked Planificado keeps its account, amount
        and schedule date. Alianza, Davivienda and Itaú each get their own
        template, and each programmed date gets its own file. A payment split
        across banks contributes only its own amount to each file. Rows marked
        Ejecutado or Devuelto stay out.
        """
        self.ensure_one()
        slices, missing, undated = self._cf_bank_file_slices()
        if undated:
            details = []
            for alloc in undated:
                line = alloc.payment_line_id
                details.append(_(
                    "%(partner)s desde %(account)s por %(amount)s"
                ) % {
                    "partner": line.partner_id.display_name or line.name or str(line.id),
                    "account": alloc.bank_account_id.display_name or _("sin cuenta"),
                    "amount": alloc.amount,
                })
            raise UserError(_(
                "No se generó el archivo. Estos subpagos de líneas planeadas "
                "no tienen fecha de programación: %s"
            ) % "; ".join(details))
        if missing:
            labels = ", ".join(missing.mapped(
                lambda line: line.partner_id.display_name or line.name or str(line.id)
            ))
            raise UserError(_(
                "Estos pagos planeados no tienen la cuenta y el valor con los que se van a pagar: %s"
            ) % labels)
        if not slices:
            raise UserError(_(
                "No hay pagos planificados con cuenta y valor para generar el archivo."
            ))
        grouped = {}
        unknown = []
        for line, account, amount, schedule_date, allocation in slices:
            bank = account.bank_id
            kind = self._cf_bank_file_kind(bank, account)
            if not kind:
                unknown.append((line, account, amount, schedule_date))
                continue
            key = (
                kind,
                bank.id if bank else ("account", account.id),
                schedule_date,
            )
            bucket = grouped.setdefault(key, {
                "kind": kind,
                "bank": bank,
                "account": account,
                "schedule_date": schedule_date,
                "rows": [],
                "allocation_ids": [],
            })
            bucket["rows"].append((line, account, amount, schedule_date))
            bucket["allocation_ids"].append(allocation.id)
        if unknown:
            detail = "; ".join(
                _("%(amount)s desde %(account)s (%(partner)s)") % {
                    "amount": amount,
                    "account": account.display_name or account.acc_number or _("sin cuenta"),
                    "partner": line.partner_id.display_name or line.name or str(line.id),
                }
                for line, account, amount, schedule_date in unknown
            )
            raise UserError(_(
                "Estos pagos no entraron a ningún archivo porque la cuenta de origen "
                "no se reconoció como Alianza, Davivienda o Itaú: %s"
            ) % detail)

        alianza = []
        davivienda = []
        itau = []
        for bucket in grouped.values():
            if bucket["kind"] == "alianza":
                alianza.append(bucket)
            elif bucket["kind"] == "davivienda":
                davivienda.append(bucket)
            elif bucket["kind"] == "itau":
                itau.append(bucket)

        if not alianza and not davivienda and not itau:
            raise UserError(_(
                "Por ahora solo se genera el archivo con la plantilla de Alianza, "
                "Davivienda o Itaú. Ningún pago de esta semana sale de esos bancos."
            ))
        if alianza and not xlwt:
            raise UserError(_(
                "La librería xlwt no está instalada. Instálela con: pip install xlwt"
            ))
        if (davivienda or itau) and not openpyxl:
            raise UserError(_(
                "La librería openpyxl no está instalada. Instálela con: pip install openpyxl"
            ))

        pending = []
        for bucket in alianza:
            rows = self._cf_bank_file_rows(bucket["rows"])
            pending.append(("alianza", bucket, rows))
        for bucket in davivienda:
            rows = self._cf_davivienda_rows(bucket["rows"])
            pending.append(("davivienda", bucket, rows))
        for bucket in itau:
            rows = self._cf_itau_rows(bucket["rows"])
            pending.append(("itau", bucket, rows))

        created = self.env["cf.payment.plan.week.file"]
        used_names = set(self.bank_file_ids.mapped("file_name"))
        for kind, bucket, rows in pending:
            if kind == "alianza":
                file_name, file_data = self._cf_build_alianza_workbook(
                    rows, bucket["bank"], bucket.get("schedule_date"),
                )
            elif kind == "davivienda":
                file_name, file_data = self._cf_build_davivienda_workbook(
                    rows, bucket["bank"], bucket.get("schedule_date"),
                )
            else:
                file_name, file_data = self._cf_build_itau_workbook(
                    rows, bucket["bank"], bucket.get("schedule_date"),
                )
            file_name = self._cf_unique_bank_file_name(file_name, used_names)
            used_names.add(file_name)
            bank = bucket["bank"]
            schedule_date = bucket.get("schedule_date")
            bank_file = self.env["cf.payment.plan.week.file"].create({
                "week_id": self.id,
                "bank_id": bank.id if bank else False,
                "schedule_date": schedule_date,
                "name": file_name,
                "file_name": file_name,
                "file_data": file_data,
                "line_count": len(rows),
                "total_amount": sum(row["amount"] for row in rows),
                "state": "generado",
            })
            if bucket.get("allocation_ids"):
                self.env["cf.payment.plan.week.file.line"].create([
                    {
                        "file_id": bank_file.id,
                        "allocation_id": allocation_id,
                        "state": "planificado",
                    }
                    for allocation_id in bucket["allocation_ids"]
                ])
            created |= bank_file

        note = _(
            "Archivo de pago generado: %s"
        ) % ", ".join(created.mapped("name"))
        self.message_post(body=note)
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def _cf_bank_file_name(self, bank, default_bank_name, schedule_date, extension):
        """Short name: BANCO_AAAA-MM-DD_semana-AAAA-MM-DD.ext

        The date is the scheduled payment date, the week date is the
        Monday that starts the week of the plan.
        """
        bank_name = bank.name if bank else default_bank_name
        bank_part = unicodedata.normalize("NFKD", bank_name).encode("ascii", "ignore").decode()
        bank_part = re.sub(r"[^A-Za-z0-9]+", "_", bank_part).strip("_").upper() or "BANCO"
        date_part = schedule_date.strftime("%Y-%m-%d") if schedule_date else "sin-fecha"
        week_part = self.date_start.strftime("%Y-%m-%d") if self.date_start else "sin-semana"
        return "%s_%s_semana-%s.%s" % (bank_part, date_part, week_part, extension)

    def _cf_unique_bank_file_name(self, file_name, used_names):
        """Add _2, _3... when a file with the same name already exists in the week."""
        if file_name not in used_names:
            return file_name
        stem, extension = file_name.rsplit(".", 1)
        counter = 2
        while "%s_%d.%s" % (stem, counter, extension) in used_names:
            counter += 1
        return "%s_%d.%s" % (stem, counter, extension)

    def _cf_bank_file_slices(self):
        """One row per account and amount already stored when the line was paid.

        A payment split across banks keeps every allocation. Each amount goes
        to the file of that origin account, not to a single bank for the line.
        """
        self.ensure_one()
        lines = self.payable_line_ids.filtered(
            lambda line: line.state in _CF_BANK_FILE_STATES
        )
        # Subpagos ya guardados en un archivo Generado o En proceso no se
        # vuelven a incluir. Un archivo Deshabilitado no los retiene.
        filed_allocation_ids = set(self.env["cf.payment.plan.week.file.line"].sudo().search([
            ("allocation_id", "in", lines.mapped("bank_allocation_ids").ids),
            ("file_id.state", "=", "generado"),
        ]).mapped("allocation_id").ids)
        missing = self.env["cf.payment.plan.line"]
        undated = self.env["cf.payment.plan.line.bank.allocation"]
        slices = []
        for line in lines:
            rounding = line.currency_id.rounding or 0.01
            # Only Planificado subpayments matter. Borrador, Ejecutado,
            # Devuelto and Pospuesto are ignored: no validation, no row.
            considered = line.bank_allocation_ids.filtered(
                lambda alloc: alloc.state in _CF_BANK_FILE_ALLOC_STATES
                and alloc.id not in filed_allocation_ids
            )
            undated |= considered.filtered(lambda alloc: not alloc.schedule_date)
            if considered.filtered(lambda alloc: not alloc.bank_account_id):
                missing |= line
            parts = considered.filtered(
                lambda alloc: alloc.bank_account_id
                and alloc.schedule_date
                and not float_is_zero(
                    alloc.amount, precision_rounding=rounding
                )
            )
            if not parts:
                if not line.bank_allocation_ids:
                    missing |= line
                continue
            for alloc in parts:
                slices.append((
                    line,
                    alloc.bank_account_id,
                    alloc.amount,
                    alloc.schedule_date,
                    alloc,
                ))
        return slices, missing, undated

    @api.model
    def _cf_origin_bank_text(self, bank, account):
        journals = []
        if account and "journal_id" in account._fields:
            journals = account.journal_id.mapped("name")
        bank_code = ""
        if bank and "bank_code" in bank._fields:
            bank_code = bank.bank_code or ""
        chunks = [
            bank.name if bank else "",
            bank.bic if bank else "",
            bank_code,
            account.display_name if account else "",
            account.acc_number if account else "",
            " ".join(name or "" for name in journals),
        ]
        return self._cf_fold_bank_name(" ".join(chunk or "" for chunk in chunks))

    @api.model
    def _cf_origin_bank_digits(self, bank):
        if not bank or "bank_code" not in bank._fields:
            return ""
        return re.sub(r"\D", "", bank.bank_code or "").lstrip("0")

    @api.model
    def _cf_bank_file_kind(self, bank, account):
        """Which template this origin account uses. Empty when none applies."""
        text = self._cf_origin_bank_text(bank, account)
        digits = self._cf_origin_bank_digits(bank)
        if "alianza" in text:
            return "alianza"
        if "davivienda" in text or "daviplata" in text or digits == "51":
            return "davivienda"
        if "itau" in text or digits in ("6", "14"):
            return "itau"
        return ""

    @api.model
    def _cf_fold_bank_name(self, text):
        normalized = unicodedata.normalize("NFKD", text or "")
        return "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).lower()

    @api.model
    def _cf_bank_is_alianza(self, bank, account):
        return self._cf_bank_file_kind(bank, account) == "alianza"

    @api.model
    def _cf_bank_is_davivienda(self, bank, account):
        return self._cf_bank_file_kind(bank, account) == "davivienda"

    @api.model
    def _cf_bank_is_itau(self, bank, account):
        return self._cf_bank_file_kind(bank, account) == "itau"

    def _cf_bank_file_rows(self, slices):
        rows = []
        errors = []
        for line, source_account, amount, schedule_date in slices:
            partner = line.partner_id
            label = partner.display_name or line.name or str(line.id)
            if not partner:
                errors.append(_("%s no tiene beneficiario.") % label)
                continue
            dest = self._cf_partner_destination_account(line)
            if not dest:
                errors.append(_("%s no tiene cuenta bancaria de destino.") % label)
                continue
            try:
                bank_code = self._cf_template_bank_code(source_account, dest.bank_id, "alianza")
            except UserError as error:
                errors.append("%s: %s" % (label, error.args[0]))
                continue
            identification = self._cf_partner_identification(partner)
            if not identification:
                errors.append(_("%s no tiene número de identificación.") % label)
                continue
            rows.append({
                "source_account": (source_account.acc_number or "").replace(" ", ""),
                "identification": identification,
                "beneficiary_name": partner.name or partner.display_name or "",
                "account_type": "CH",
                "account_number": (dest.acc_number or "").replace(" ", ""),
                "bank_code": bank_code,
                "amount": amount,
                "concept": line.name or _("Pago"),
                "email": partner.email or "",
            })
        if errors:
            raise UserError("\n".join(errors))
        return rows

    @api.model
    def _cf_partner_destination_account(self, line):
        banks = line.partner_id.bank_ids
        if len(banks) <= 1:
            return banks[:1]
        company_banks = banks.filtered(
            lambda bank: not bank.company_id or bank.company_id == line.company_id
        )
        candidates = company_banks or banks
        preferred = candidates.filtered("cf_payment_priority")
        if preferred:
            return preferred[:1]
        preferred_any = banks.filtered("cf_payment_priority")
        if preferred_any:
            return preferred_any[:1]
        return candidates[:1]

    @api.model
    def _cf_partner_identification(self, partner):
        if "number_wo_digit" in partner._fields and partner.number_wo_digit:
            return partner.number_wo_digit
        vat = (partner.vat or "").strip()
        return vat.split("-")[0].strip()

    def _cf_davivienda_rows(self, slices):
        """Rows for the Davivienda standard workbook."""
        rows = []
        errors = []
        for line, source_account, amount, schedule_date in slices:
            partner = line.partner_id
            label = partner.display_name or line.name or str(line.id)
            if not partner:
                errors.append(_("%s no tiene beneficiario.") % label)
                continue
            dest = self._cf_partner_destination_account(line)
            if not dest:
                errors.append(_("%s no tiene cuenta bancaria de destino.") % label)
                continue
            try:
                id_type = self._cf_davivienda_id_type(partner)
                identification = self._cf_davivienda_identification(partner, id_type)
                nombre, apellido = self._cf_davivienda_names(partner)
                bank_code = self._cf_template_bank_code(
                    source_account, dest.bank_id, "davivienda"
                )
                product_type = self._cf_davivienda_product_type(dest)
                product_number = self._cf_davivienda_product_number(dest)
            except UserError as error:
                errors.append("%s: %s" % (label, error.args[0]))
                continue
            if not identification:
                errors.append(_("%s no tiene número de identificación.") % label)
                continue
            if not nombre or not apellido:
                errors.append(_("%s no tiene nombre y apellido para el archivo.") % label)
                continue
            if not bank_code:
                errors.append(_(
                    "El banco \"%s\" de %s no está en la tabla de códigos de Davivienda."
                ) % (dest.bank_id.name if dest.bank_id else _("sin banco"), label))
                continue
            rows.append({
                "id_type": id_type,
                "identification": identification,
                "nombre": nombre,
                "apellido": apellido,
                "bank_code": bank_code,
                "product_type": product_type,
                "product_number": product_number,
                "amount": amount,
                "reference": self._cf_davivienda_reference(line),
                "email": self._cf_davivienda_plain(partner.email or "", 50, email=True),
                "description": self._cf_davivienda_plain(line.name or _("Pago"), 40),
            })
        if errors:
            raise UserError("\n".join(errors))
        return rows

    @api.model
    def _cf_davivienda_id_type(self, partner):
        code = ""
        id_type = partner.l10n_latam_identification_type_id if (
            "l10n_latam_identification_type_id" in partner._fields
        ) else False
        if id_type and "l10n_co_document_code" in id_type._fields:
            code = id_type.l10n_co_document_code or ""
        if code == "rut":
            return "03" if partner.is_company else "12"
        if code in _CF_DAVI_ID_TYPES:
            return _CF_DAVI_ID_TYPES[code]
        if code:
            raise UserError(_(
                "el tipo de identificación \"%s\" no tiene código Davivienda."
            ) % (id_type.display_name or code))
        return "03" if partner.is_company else "01"

    @api.model
    def _cf_davivienda_identification(self, partner, id_type):
        """NIT keeps the check digit and drops the hyphen. Other types do not."""
        number_wo = ""
        check = ""
        if "number_wo_digit" in partner._fields and partner.number_wo_digit:
            number_wo = re.sub(r"\D", "", partner.number_wo_digit)
        if "digit" in partner._fields and partner.digit:
            check = re.sub(r"\D", "", partner.digit or "")
        vat = partner.vat or ""
        digits = re.sub(r"\D", "", vat)
        if id_type in ("03", "12"):
            if "-" in vat and digits:
                number = digits
            elif number_wo and check and not number_wo.endswith(check):
                number = "%s%s" % (number_wo, check)
            else:
                number = number_wo or digits
        else:
            number = number_wo or digits
        if len(number) > 16:
            raise UserError(_("el número de identificación supera 16 dígitos."))
        return number

    @api.model
    def _cf_davivienda_names(self, partner):
        nombre = ""
        apellido = ""
        if "first_name" in partner._fields or "surname" in partner._fields:
            nombre = " ".join(
                part for part in (
                    partner.first_name if "first_name" in partner._fields else "",
                    partner.other_names if "other_names" in partner._fields else "",
                ) if part
            )
            apellido = " ".join(
                part for part in (
                    partner.surname if "surname" in partner._fields else "",
                    partner.second_surname if "second_surname" in partner._fields else "",
                ) if part
            )
        if not nombre and not apellido:
            parts = (partner.name or "").split()
            if partner.is_company:
                nombre = parts[0] if parts else ""
                apellido = " ".join(parts[1:]) if len(parts) > 1 else nombre
            elif len(parts) >= 4:
                nombre = " ".join(parts[:2])
                apellido = " ".join(parts[2:])
            elif len(parts) == 3:
                nombre = parts[0]
                apellido = " ".join(parts[1:])
            elif len(parts) == 2:
                nombre, apellido = parts
            elif parts:
                nombre = apellido = parts[0]
        nombre = self._cf_davivienda_plain(nombre, 40)
        apellido = self._cf_davivienda_plain(apellido, 40)
        if nombre and not apellido:
            apellido = nombre
        return nombre, apellido

    @api.model
    def _cf_davivienda_plain(self, text, limit, email=False):
        """Drop accents and the characters Davivienda rejects in data rows."""
        normalized = unicodedata.normalize("NFKD", text or "")
        plain = "".join(char for char in normalized if not unicodedata.combining(char))
        if email:
            cleaned = re.sub(r"[^A-Za-z0-9@._+-]", "", plain)
        else:
            cleaned = re.sub(r"[^A-Za-z0-9 ]+", "", plain)
            cleaned = re.sub(r" +", " ", cleaned).strip()
        return cleaned[:limit]

    @api.model
    def _cf_davivienda_bank_phrase(self, bank):
        folded = self._cf_fold_bank_name(bank.name if bank else "")
        return re.sub(r"[^a-z0-9]+", " ", folded).strip()

    @api.model
    def _cf_davivienda_phrase_has(self, phrase, key):
        return (" %s " % key) in (" %s " % phrase)

    def _cf_template_bank_code(self, origin_account, dest_bank, kind):
        """Code the origin bank's template uses for the destination bank.

        A code typed on the origin bank wins. Otherwise the official table
        of that template is used. If the destination is in neither, the file
        is not generated: the payroll bank code is never used as a guess.
        """
        origin_bank = origin_account.bank_id if origin_account else False
        if origin_bank and dest_bank:
            found = self.env["cf.bank.code"].sudo().search([
                ("recognizer_id", "=", origin_bank.id),
                ("bank_id", "=", dest_bank.id),
            ], limit=1)
            code = (found.code or "").strip() if found else ""
            if code:
                return code
        if kind == "davivienda":
            code = self._cf_davivienda_bank_code(dest_bank)
        elif kind == "itau":
            code = self._cf_itau_bank_code(dest_bank)
        else:
            code = ""
        if code:
            return code
        origin_name = origin_bank.name if origin_bank else _("sin banco de origen")
        dest_name = dest_bank.name if dest_bank else _("sin banco")
        template_name = {
            "davivienda": _("Davivienda"),
            "itau": _("Itaú"),
            "alianza": _("Alianza"),
        }.get(kind, kind or _("esta plantilla"))
        raise UserError(_(
            "\"%(dest)s\" no tiene código en la tabla de %(template)s "
            "ni en %(origin)s. No se genera el archivo, para no enviar "
            "el pago a otro banco. Si debe pagarse, cargue el código en "
            "%(origin)s, en Códigos que usa en su plantilla."
        ) % {
            "dest": dest_name,
            "template": template_name,
            "origin": origin_name,
        })

    @api.model
    def _cf_listed_bank_code(self, bank, table):
        """First official code whose name is in the destination bank.

        An empty code in the table means the name is known but this
        template must not guess a nearby code.
        """
        phrase = self._cf_davivienda_bank_phrase(bank)
        for key, code in table:
            if key and self._cf_davivienda_phrase_has(phrase, key):
                return code or ""
        return ""

    @api.model
    def _cf_davivienda_bank_code(self, bank):
        return self._cf_listed_bank_code(bank, _CF_DAVI_BANK_CODES)

    @api.model
    def _cf_davivienda_product_type(self, dest):
        phrase = self._cf_davivienda_bank_phrase(dest.bank_id)
        number = re.sub(r"\D", "", dest.acc_number or "")
        acc_type = dest.type if "type" in dest._fields else False
        if self._cf_davivienda_phrase_has(phrase, "daviplata"):
            return "DP"
        if (
            self._cf_davivienda_phrase_has(phrase, "davivienda")
            and acc_type not in ("savings", "current", "afc")
            and len(number) == 10
            and number.startswith("3")
        ):
            return "DP"
        if "prepago" in phrase or self._cf_davivienda_phrase_has(phrase, "tarjeta pagos"):
            return "TP"
        for key in _CF_DAVI_ELECTRONIC:
            if self._cf_davivienda_phrase_has(phrase, key):
                return "DE"
        if acc_type == "current":
            return "CC"
        if acc_type in ("savings", "afc"):
            return "CA"
        raise UserError(_(
            "la cuenta %s no tiene tipo (ahorros o corriente) para el archivo Davivienda."
        ) % (dest.acc_number or dest.display_name))

    @api.model
    def _cf_davivienda_product_number(self, dest):
        number = re.sub(r"\D", "", dest.acc_number or "")
        if not number:
            raise UserError(_("la cuenta de destino no tiene número."))
        if len(number) > 16:
            raise UserError(_(
                "el número de producto %s supera 16 dígitos."
            ) % number)
        return number

    @api.model
    def _cf_davivienda_reference(self, line):
        source = ""
        move = line.move_id
        if move:
            source = move.ref or move.name or ""
        digits = re.sub(r"\D", "", source)[:16]
        return digits

    def _cf_build_davivienda_workbook(self, rows, bank, schedule_date=None):
        """Davivienda standard workbook: one sheet, text product numbers.

        Visual layout follows the Alianza file (header band, borders, zebra
        rows and fitted columns). Row 1 stays the bank header and the amount
        keeps no thousands separator, as the Davivienda manual requires.
        """
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Hoja1"

        header_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
        header_fill = PatternFill(fill_type="solid", fgColor="ED1C24")
        even_fill = PatternFill(fill_type="solid", fgColor="FDECEC")
        data_font = Font(name="Calibri", size=11)
        thin = Border(
            left=Side(style="thin", color="BFBFBF"),
            right=Side(style="thin", color="BFBFBF"),
            top=Side(style="thin", color="BFBFBF"),
            bottom=Side(style="thin", color="BFBFBF"),
        )
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        text_align = Alignment(horizontal="left", vertical="center")
        number_align = Alignment(horizontal="right", vertical="center")
        text_columns = {1, 2, 5, 7}
        number_columns = {8, 9}

        for col, header in enumerate(_CF_DAVI_HEADERS, start=1):
            cell = worksheet.cell(1, col, header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin
        worksheet.row_dimensions[1].height = 32

        for row_number, row in enumerate(rows, start=2):
            values = (
                row["id_type"],
                row["identification"],
                row["nombre"],
                row["apellido"],
                row["bank_code"],
                row["product_type"],
                row["product_number"],
                row["amount"],
                row["reference"] or None,
                row["email"] or None,
                row["description"] or None,
            )
            is_even = row_number % 2 == 0
            for col, value in enumerate(values, start=1):
                cell = worksheet.cell(row_number, col, None if value is None else value)
                cell.font = data_font
                cell.border = thin
                cell.alignment = number_align if col in number_columns else text_align
                if is_even:
                    cell.fill = even_fill
                if col in text_columns:
                    cell.number_format = "@"
                    cell.value = "" if value is None else str(value)
                elif col == 8:
                    cell.number_format = "0.00"
                    cell.value = round(float(value or 0.0), 2)
                elif col == 9 and value:
                    cell.number_format = "0"
                    cell.value = int(value)
            worksheet.row_dimensions[row_number].height = 18

        # Wide enough for the full header and for amounts, so Excel does not
        # show "###" or clip the account number. Text columns stay text.
        widths = (24, 28, 32, 32, 20, 30, 34, 32, 24, 38, 42)
        for index, width in enumerate(widths, start=1):
            column = get_column_letter(index)
            worksheet.column_dimensions[column].width = width
            if index in text_columns:
                worksheet.column_dimensions[column].number_format = "@"
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = "A1:K%d" % (1 + len(rows))
        worksheet.page_setup.orientation = "landscape"
        worksheet.page_setup.fitToWidth = 1
        worksheet.page_setup.fitToHeight = 0
        worksheet.sheet_properties.pageSetUpPr.fitToPage = True
        worksheet.sheet_view.showGridLines = False
        worksheet.sheet_properties.tabColor = "ED1C24"

        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)
        file_data = base64.b64encode(output.read())
        output.close()

        file_name = self._cf_bank_file_name(
            bank, "Davivienda", schedule_date, "xlsx",
        )
        return file_name, file_data

    def _cf_itau_rows(self, slices):
        """Rows for the Itaú third-party payment workbook."""
        rows = []
        errors = []
        for line, source_account, amount, schedule_date in slices:
            partner = line.partner_id
            label = partner.display_name or line.name or str(line.id)
            if not partner:
                errors.append(_("%s no tiene beneficiario.") % label)
                continue
            dest = self._cf_partner_destination_account(line)
            if not dest:
                errors.append(_("%s no tiene cuenta bancaria de destino.") % label)
                continue
            try:
                id_type = self._cf_itau_id_type(partner)
                identification = self._cf_itau_identification(partner, id_type)
                nombre = self._cf_itau_name(partner)
                bank_code = self._cf_template_bank_code(
                    source_account, dest.bank_id, "itau"
                )
                account_type = self._cf_itau_account_type(dest, bank_code)
                account_number = self._cf_itau_account_number(dest, bank_code)
                origin_type = self._cf_itau_origin_type(source_account)
                origin_number = self._cf_itau_origin_number(source_account)
                send_date = self._cf_itau_send_date(schedule_date)
                self._cf_itau_check_amount(amount)
            except UserError as error:
                errors.append("%s: %s" % (label, error.args[0]))
                continue
            if not identification:
                errors.append(_("%s no tiene número de identificación.") % label)
                continue
            if not nombre:
                errors.append(_("%s no tiene nombre para el archivo de Itaú.") % label)
                continue
            if not bank_code:
                errors.append(_(
                    "El banco \"%s\" de %s no está en la tabla de códigos de Itaú."
                ) % (dest.bank_id.name if dest.bank_id else _("sin banco"), label))
                continue
            reference = self._cf_itau_plain(self._cf_itau_reference(line), 20)
            observation = self._cf_itau_plain(line.name or "", 80)
            email = self._cf_itau_email(partner)
            rows.append({
                "send_date": send_date,
                "id_type": id_type,
                "identification": identification,
                "nombre": nombre,
                "bank_code": bank_code,
                "account_type": account_type,
                "account_number": account_number,
                "amount": amount,
                "reference": reference,
                "observation": observation,
                "email": email,
                "origin_type": origin_type,
                "origin_number": origin_number,
            })
        if errors:
            raise UserError("\n".join(errors))
        rows.sort(key=lambda row: row["send_date"], reverse=True)
        return rows

    @api.model
    def _cf_itau_id_type(self, partner):
        code = ""
        id_type = partner.l10n_latam_identification_type_id if (
            "l10n_latam_identification_type_id" in partner._fields
        ) else False
        if id_type and "l10n_co_document_code" in id_type._fields:
            code = id_type.l10n_co_document_code or ""
        if code in _CF_ITAU_ID_TYPES:
            return _CF_ITAU_ID_TYPES[code]
        if code:
            raise UserError(_(
                "el tipo de identificación \"%s\" no tiene código Itaú."
            ) % (id_type.display_name or code))
        return 3 if partner.is_company else 1

    @api.model
    def _cf_itau_identification(self, partner, id_type):
        """NIT keeps the check digit and drops the hyphen. Digits only."""
        number_wo = ""
        check = ""
        if "number_wo_digit" in partner._fields and partner.number_wo_digit:
            number_wo = re.sub(r"\D", "", partner.number_wo_digit)
        if "digit" in partner._fields and partner.digit:
            check = re.sub(r"\D", "", partner.digit or "")
        vat = partner.vat or ""
        digits = re.sub(r"\D", "", vat)
        if id_type == 3:
            if "-" in vat and digits:
                number = digits
            elif number_wo and check and not number_wo.endswith(check):
                number = "%s%s" % (number_wo, check)
            else:
                number = number_wo or digits
            if len(number) not in (9, 10):
                raise UserError(_(
                    "el NIT debe tener 9 o 10 dígitos para Itaú."
                ))
        else:
            number = number_wo or digits
            limit = _CF_ITAU_ID_MAX.get(id_type, 15)
            if not number or len(number) > limit:
                raise UserError(_(
                    "la identificación debe tener máximo %s dígitos para ese tipo."
                ) % limit)
        if len(number) > 15:
            raise UserError(_("el número de identificación supera 15 dígitos."))
        return number

    @api.model
    def _cf_itau_name(self, partner):
        parts = []
        if "first_name" in partner._fields or "surname" in partner._fields:
            parts = [
                partner.first_name if "first_name" in partner._fields else "",
                partner.other_names if "other_names" in partner._fields else "",
                partner.surname if "surname" in partner._fields else "",
                partner.second_surname if "second_surname" in partner._fields else "",
            ]
        nombre = " ".join(part for part in parts if part) or (partner.name or "")
        return self._cf_itau_plain(nombre, 22)

    @api.model
    def _cf_itau_plain(self, text, limit, email=False):
        """Drop accents. Itaú keeps ñ and the characters from its allowed list."""
        accents = {
            "á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u",
            "Á": "A", "É": "E", "Í": "I", "Ó": "O", "Ú": "U", "Ü": "U",
        }
        plain = "".join(accents.get(char, char) for char in (text or ""))
        if email:
            cleaned = re.sub(r"[^A-Za-z0-9@._+-]", "", plain)
        else:
            cleaned = re.sub(r"[^0-9A-Za-zÑñ .,;:\-*&$]+", " ", plain)
            cleaned = re.sub(r" +", " ", cleaned).strip()
        return cleaned[:limit]

    @api.model
    def _cf_itau_email(self, partner):
        email = self._cf_itau_plain(partner.email or "", 100, email=True)
        if re.match(r"^[^@]+@[^@]+\.[^@]+$", email or ""):
            return email
        return ""

    @api.model
    def _cf_itau_bank_code(self, bank):
        return self._cf_listed_bank_code(bank, _CF_ITAU_BANK_CODES)

    @api.model
    def _cf_itau_account_type(self, dest, bank_code):
        phrase = self._cf_davivienda_bank_phrase(dest.bank_id)
        number = re.sub(r"\D", "", dest.acc_number or "")
        acc_type = dest.type if "type" in dest._fields else False
        for key in _CF_ITAU_ELECTRONIC:
            if self._cf_davivienda_phrase_has(phrase, key):
                return "DEP"
        if (
            bank_code == "051"
            and acc_type not in ("savings", "current", "afc")
            and len(number) == 10
            and number.startswith("3")
        ):
            return "DEP"
        if acc_type == "current":
            return "CTE"
        if acc_type in ("savings", "afc"):
            return "AHO"
        raise UserError(_(
            "la cuenta %s no tiene tipo (ahorros o corriente) para el archivo Itaú."
        ) % (dest.acc_number or dest.display_name))

    @api.model
    def _cf_itau_account_number(self, dest, bank_code):
        number = re.sub(r"\D", "", dest.acc_number or "")
        if not number:
            raise UserError(_("la cuenta de destino no tiene número."))
        if len(number) > 17:
            raise UserError(_(
                "el número de cuenta %s supera 17 dígitos."
            ) % number)
        phrase = self._cf_davivienda_bank_phrase(dest.bank_id)
        if (bank_code == "006" or self._cf_davivienda_phrase_has(phrase, "itau")) and len(number) != 9:
            raise UserError(_(
                "la cuenta Itaú %s debe tener 9 dígitos."
            ) % number)
        return number

    @api.model
    def _cf_itau_origin_type(self, account):
        acc_type = account.type if "type" in account._fields else False
        if acc_type == "current":
            return "CTE"
        if acc_type in ("savings", "afc"):
            return "AHO"
        raise UserError(_(
            "la cuenta de origen %s no tiene tipo (ahorros o corriente)."
        ) % (account.acc_number or account.display_name))

    @api.model
    def _cf_itau_origin_number(self, account):
        number = re.sub(r"\D", "", account.acc_number or "")
        if not number:
            raise UserError(_("la cuenta de origen no tiene número."))
        if len(number) > 17:
            raise UserError(_(
                "la cuenta de origen %s supera 17 dígitos."
            ) % number)
        return number

    @api.model
    def _cf_itau_check_amount(self, amount):
        integer_part = ("%.2f" % round(float(amount or 0.0), 2)).split(".")[0]
        if len(integer_part.lstrip("-")) > 12:
            raise UserError(_("el valor supera los 12 enteros que permite Itaú."))

    def _cf_itau_send_date(self, schedule_date):
        """Itaú rejects the whole file when a send date is in the past.

        The date is the subpayment schedule date. It is not the payment line date.
        """
        if not schedule_date:
            raise UserError(_("falta la fecha de programación del subpago."))
        today = fields.Date.context_today(self)
        candidate = schedule_date
        if candidate < today:
            candidate = today
        if candidate > today + timedelta(days=180):
            raise UserError(_(
                "la fecha de envío %s supera los 180 días que permite Itaú."
            ) % candidate)
        return candidate

    @api.model
    def _cf_itau_reference(self, line):
        move = line.move_id
        if move:
            return move.ref or move.name or ""
        return ""

    def _cf_build_itau_workbook(self, rows, bank, schedule_date=None):
        """Itaú workbook: one sheet, text account numbers, orange header."""
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        workbook = openpyxl.Workbook()
        worksheet = workbook.active
        worksheet.title = "Hoja1"

        header_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
        header_fill = PatternFill(fill_type="solid", fgColor="FF6200")
        even_fill = PatternFill(fill_type="solid", fgColor="FFF1E6")
        data_font = Font(name="Calibri", size=11)
        thin = Border(
            left=Side(style="thin", color="BFBFBF"),
            right=Side(style="thin", color="BFBFBF"),
            top=Side(style="thin", color="BFBFBF"),
            bottom=Side(style="thin", color="BFBFBF"),
        )
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        text_align = Alignment(horizontal="left", vertical="center")
        number_align = Alignment(horizontal="right", vertical="center")
        text_columns = {5, 7, 13}

        for col, header in enumerate(_CF_ITAU_HEADERS, start=1):
            cell = worksheet.cell(1, col, header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin
        worksheet.row_dimensions[1].height = 36

        for row_number, row in enumerate(rows, start=2):
            values = (
                row["send_date"],
                row["id_type"],
                int(row["identification"]),
                row["nombre"],
                row["bank_code"],
                row["account_type"],
                row["account_number"],
                row["amount"],
                row["reference"] or None,
                row["observation"] or None,
                row["email"] or None,
                row["origin_type"],
                row["origin_number"],
            )
            is_even = row_number % 2 == 0
            for col, value in enumerate(values, start=1):
                cell = worksheet.cell(row_number, col, None if value is None else value)
                cell.font = data_font
                cell.border = thin
                cell.alignment = number_align if col in (1, 8) else text_align
                if is_even:
                    cell.fill = even_fill
                if col == 1:
                    cell.number_format = "dd/mm/yyyy"
                elif col in (2, 3):
                    cell.number_format = "0"
                elif col in text_columns:
                    cell.number_format = "@"
                    cell.value = "" if value is None else str(value)
                elif col == 8:
                    cell.number_format = "#,##0.00"
                    cell.value = round(float(value or 0.0), 2)
            worksheet.row_dimensions[row_number].height = 18

        widths = (16, 22, 42, 26, 28, 26, 30, 18, 16, 28, 32, 32, 36)
        for index, width in enumerate(widths, start=1):
            column = get_column_letter(index)
            worksheet.column_dimensions[column].width = width
            if index in text_columns:
                worksheet.column_dimensions[column].number_format = "@"
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = "A1:M%d" % (1 + len(rows))
        worksheet.page_setup.orientation = "landscape"
        worksheet.page_setup.fitToWidth = 1
        worksheet.page_setup.fitToHeight = 0
        worksheet.sheet_properties.pageSetUpPr.fitToPage = True
        worksheet.sheet_view.showGridLines = False
        worksheet.sheet_properties.tabColor = "FF6200"

        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)
        file_data = base64.b64encode(output.read())
        output.close()

        file_name = self._cf_bank_file_name(
            bank, "Itau", schedule_date, "xlsx",
        )
        return file_name, file_data

    def _cf_build_alianza_workbook(self, rows, bank, schedule_date=None):
        """Same Alianza ACH workbook used by the payroll payment extract."""
        output = io.BytesIO()
        workbook = xlwt.Workbook(encoding="utf-8")
        worksheet = workbook.add_sheet("Pagos")
        xlwt.add_palette_colour("light_grey_cert", 0x21)
        workbook.set_colour_RGB(0x21, 238, 237, 238)

        title_format = xlwt.easyxf(
            "font: name Calibri, height 560, bold on, color dark_blue;"
            "align: horiz left, vert center;"
        )
        header_format = xlwt.easyxf(
            "font: bold on, color dark_blue;"
            "pattern: pattern solid, fore_colour pale_blue;"
            "borders: left thin, right thin, top thin, bottom thin;"
            "align: horiz center, vert center, wrap on;"
        )
        cell_format_even = xlwt.easyxf(
            "pattern: pattern solid, fore_colour light_grey_cert;"
            "borders: left thin, right thin, top thin, bottom thin;"
            "align: horiz left, vert center;"
        )
        cell_format_odd = xlwt.easyxf(
            "borders: left thin, right thin, top thin, bottom thin;"
            "align: horiz left, vert center;"
        )
        number_format_even = xlwt.easyxf(
            "pattern: pattern solid, fore_colour light_grey_cert;"
            "borders: left thin, right thin, top thin, bottom thin;"
            "align: horiz right, vert center;",
            num_format_str="$#,##0",
        )
        number_format_odd = xlwt.easyxf(
            "borders: left thin, right thin, top thin, bottom thin;"
            "align: horiz right, vert center;",
            num_format_str="$#,##0",
        )

        worksheet.write_merge(0, 8, 0, 1, "Masivo ACH", title_format)
        self._cf_insert_alianza_logo(worksheet)

        widths = (18, 15, 30, 13, 18, 16, 15, 15, 15, 30)
        for index, width in enumerate(widths):
            worksheet.col(index).width = 256 * width
        for row_index in range(0, 9):
            worksheet.row(row_index).height_mismatch = True
            worksheet.row(row_index).height = 20 * 20

        headers = [
            "Cuenta Origen",
            "Subcuenta",
            "Id Destino",
            "Beneficiario",
            "Tipo Cuenta",
            "Cuenta Destino",
            "Código Entidad",
            "Valor",
            "Concepto",
            "Correo",
        ]
        for col, header in enumerate(headers):
            worksheet.write(9, col, header, header_format)
        worksheet.row(9).height_mismatch = True
        worksheet.row(9).height = 30 * 20

        for row_number, row in enumerate(rows):
            sheet_row = 10 + row_number
            is_even = row_number % 2 == 0
            cell_fmt = cell_format_even if is_even else cell_format_odd
            number_fmt = number_format_even if is_even else number_format_odd
            worksheet.write(sheet_row, 0, row["source_account"], cell_fmt)
            worksheet.write(sheet_row, 1, "", cell_fmt)
            worksheet.write(sheet_row, 2, row["identification"], cell_fmt)
            worksheet.write(sheet_row, 3, row["beneficiary_name"], cell_fmt)
            worksheet.write(sheet_row, 4, row["account_type"], cell_fmt)
            worksheet.write(sheet_row, 5, row["account_number"], cell_fmt)
            worksheet.write(sheet_row, 6, row["bank_code"], cell_fmt)
            worksheet.write(sheet_row, 7, row["amount"], number_fmt)
            worksheet.write(sheet_row, 8, row["concept"], cell_fmt)
            worksheet.write(sheet_row, 9, row["email"], cell_fmt)

        workbook.save(output)
        output.seek(0)
        file_data = base64.b64encode(output.read())
        output.close()

        file_name = self._cf_bank_file_name(
            bank, "Alianza", schedule_date, "xls",
        )
        return file_name, file_data

    @api.model
    def _cf_insert_alianza_logo(self, worksheet):
        """Read the Alianza logo already shipped with the payroll extract."""
        temp_bmp_path = None
        try:
            module_path = get_module_path("payroll_bank_export")
            if not module_path:
                return
            logo_path = os.path.join(module_path, "static", "description", "logo_alianza.png")
            if not os.path.exists(logo_path):
                return
            if Image is not None:
                with Image.open(logo_path) as img:
                    if img.mode in ("RGBA", "LA", "P"):
                        background = Image.new("RGB", img.size, (255, 255, 255))
                        if img.mode == "P":
                            img = img.convert("RGBA")
                        if img.mode in ("RGBA", "LA"):
                            background.paste(img, mask=img.split()[-1])
                            img_rgb = background
                        else:
                            img_rgb = img.convert("RGB")
                    else:
                        img_rgb = img.convert("RGB")
                    fd, temp_bmp_path = tempfile.mkstemp(suffix=".bmp")
                    os.close(fd)
                    img_rgb.save(temp_bmp_path, "BMP")
                worksheet.insert_bitmap(temp_bmp_path, 1, 5, scale_x=0.4, scale_y=0.4)
        except Exception:
            return
        finally:
            if temp_bmp_path and os.path.exists(temp_bmp_path):
                try:
                    os.unlink(temp_bmp_path)
                except OSError:
                    pass

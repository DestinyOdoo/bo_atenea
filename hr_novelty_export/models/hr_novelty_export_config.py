# -*- coding: utf-8 -*-
import base64
import io
import json
from calendar import monthrange
from datetime import datetime

from odoo import api, fields, models, _
from odoo.exceptions import UserError

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None

MONTH_SELECTION = [
    ("1", "Enero"),
    ("2", "Febrero"),
    ("3", "Marzo"),
    ("4", "Abril"),
    ("5", "Mayo"),
    ("6", "Junio"),
    ("7", "Julio"),
    ("8", "Agosto"),
    ("9", "Septiembre"),
    ("10", "Octubre"),
    ("11", "Noviembre"),
    ("12", "Diciembre"),
]

FIXED_HEADERS = [
    "N° Documento",
    "Nombre del Empleado",
    "Nombre del evento",
    "Valor del evento",
    "Horas totales",
    "Fecha inicio contrato",
    "Fecha inicio",
    "Fecha Finalizacion",
    "Salario basico",
]


class HrNoveltyExportConfig(models.Model):
    _name = "hr.novelty.export.config"
    _description = "Configuración exportación reporte de novedades"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc"

    name = fields.Char(
        string="Número",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("Nuevo"),
        tracking=True,
    )
    month = fields.Selection(
        MONTH_SELECTION,
        string="Mes",
        required=True,
        default=lambda self: str(fields.Date.today().month),
        tracking=True,
    )
    year = fields.Integer(
        string="Año",
        required=True,
        default=lambda self: fields.Date.today().year,
        tracking=True,
    )
    event_ids = fields.Many2many(
        "hr.novelty.event",
        "hr_novelty_export_config_event_rel",
        "config_id",
        "event_id",
        string="Eventos",
        help="Si no selecciona eventos, se exportan todos los del período.",
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Compañía",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
        index=True,
        help="Compañía activa al crear el registro. Las novedades y contratos se filtran por esta compañía.",
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("preview", "Previsualizado"),
            ("done", "Generado"),
        ],
        string="Estado",
        default="draft",
        required=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        "hr.novelty.export.line",
        "config_id",
        string="Líneas de previsualización",
        readonly=True,
    )
    record_ids = fields.One2many(
        "hr.novelty.export.record",
        "config_id",
        string="Historial de archivos generados",
    )
    aux_column_names = fields.Text(
        string="Columnas de auxilios",
        readonly=True,
        help="Lista JSON de nombres de columnas dinámicas (auxilios).",
    )
    line_count = fields.Integer(string="Total de líneas", compute="_compute_counts", store=True)
    total_amount = fields.Float(
        string="Total valor eventos",
        compute="_compute_counts",
        store=True,
        digits=(16, 2),
    )
    record_count = fields.Integer(string="Archivos generados", compute="_compute_record_count")

    @api.depends("line_ids", "line_ids.amount")
    def _compute_counts(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)
            rec.total_amount = sum(rec.line_ids.mapped("amount"))

    @api.depends("record_ids")
    def _compute_record_count(self):
        for rec in self:
            rec.record_count = len(rec.record_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("company_id"):
                vals["company_id"] = self.env.company.id
            company = self.env["res.company"].browse(vals["company_id"])
            if vals.get("name", _("Nuevo")) == _("Nuevo"):
                vals["name"] = (
                    self.env["ir.sequence"]
                    .with_company(company)
                    .next_by_code("hr.novelty.export.config")
                    or _("Nuevo")
                )
        return super().create(vals_list)

    def _get_period_bounds(self):
        self.ensure_one()
        month = int(self.month)
        year = int(self.year)
        if month < 1 or month > 12:
            raise UserError(_("El mes seleccionado no es válido."))
        if year < 1900 or year > 2100:
            raise UserError(_("El año seleccionado no es válido."))
        last_day = monthrange(year, month)[1]
        period_start = datetime(year, month, 1, 0, 0, 0)
        period_end = datetime(year, month, last_day, 23, 59, 59)
        return period_start, period_end

    def _get_novelty_domain(self):
        self.ensure_one()
        if not self.company_id:
            raise UserError(_("Debe indicar la compañía del reporte."))
        period_start, period_end = self._get_period_bounds()
        period_start_s = fields.Datetime.to_string(period_start)
        period_end_s = fields.Datetime.to_string(period_end)
        domain = [
            "&",
            "&",
            "|",
            "&",
            ("start_date", ">=", period_start_s),
            ("start_date", "<=", period_end_s),
            "&",
            ("end_date", ">=", period_start_s),
            ("end_date", "<=", period_end_s),
            ("company_id", "=", self.company_id.id),
            ("state", "not in", ("cancel", "rejected")),
        ]
        if self.event_ids:
            domain.append(("event_id", "in", self.event_ids.ids))
        return domain

    @api.model
    def _format_datetime_display(self, dt_value):
        if not dt_value:
            return ""
        if isinstance(dt_value, str):
            dt_value = fields.Datetime.from_string(dt_value)
        local_dt = fields.Datetime.context_timestamp(self, dt_value)
        return self._format_date_display(local_dt.date())

    @api.model
    def _format_date_display(self, date_value):
        if not date_value:
            return ""
        if isinstance(date_value, str):
            date_value = fields.Date.from_string(date_value)
        return f"{date_value.day}-{date_value.month}-{date_value.year}"

    def _get_contract_domain(self, employee):
        self.ensure_one()
        return [
            ("employee_id", "=", employee.id),
            ("company_id", "=", self.company_id.id),
        ]

    def _get_employee_contract(self, employee):
        """Contrato open de la compañía; si no existe, el más reciente por fecha inicio."""
        self.ensure_one()
        if not employee:
            return self.env["hr.contract"]
        Contract = self.env["hr.contract"].with_company(self.company_id)
        domain = self._get_contract_domain(employee)
        order = "date_start desc, id desc"
        contract = Contract.search(domain + [("state", "=", "open")], order=order, limit=1)
        if not contract:
            contract = Contract.search(domain, order=order, limit=1)
        return contract

    @api.model
    def _contract_aux_map(self, contract):
        """Return {salary_rule_name: amount} from flex wages on the employee contract."""
        aux_map = {}
        if not contract:
            return aux_map
        for flex in contract.flex_wage_ids:
            rule_name = flex.salary_rule_id.name if flex.salary_rule_id else False
            if rule_name:
                aux_map[rule_name] = flex.amount or 0.0
        return aux_map

    def _collect_aux_column_names(self, novelties):
        self.ensure_one()
        names = set()
        for employee in novelties.mapped("employee_id"):
            contract = self._get_employee_contract(employee)
            for flex in contract.flex_wage_ids:
                if flex.salary_rule_id and flex.salary_rule_id.name:
                    names.add(flex.salary_rule_id.name)
        return sorted(names)

    def _get_aux_columns(self):
        self.ensure_one()
        if not self.aux_column_names:
            return []
        try:
            columns = json.loads(self.aux_column_names)
            return columns if isinstance(columns, list) else []
        except (json.JSONDecodeError, TypeError):
            return []

    def action_preview_novelties(self):
        self.ensure_one()
        if self.state == "done":
            raise UserError(_("Vuelva a borrador para generar una nueva previsualización."))

        self.line_ids.unlink()
        if self.company_id not in self.env.companies:
            raise UserError(
                _(
                    "La compañía «%(company)s» no está entre las compañías "
                    "permitidas de su usuario. Cambie la compañía activa e intente de nuevo."
                )
                % {"company": self.company_id.name}
            )

        Novelty = self.env["hr.novelty"].with_company(self.company_id)
        novelties = Novelty.search(
            self._get_novelty_domain(),
            order="employee_id, start_date, id",
        )
        state_selection = dict(Novelty.fields_get(["state"])["state"]["selection"])
        if not novelties:
            raise UserError(
                _(
                    "No hay novedades para %(company)s en el mes %(month)s/%(year)s "
                    "con los filtros indicados."
                )
                % {
                    "company": self.company_id.name,
                    "month": self.month,
                    "year": self.year,
                }
            )

        aux_columns = self._collect_aux_column_names(novelties)
        self.aux_column_names = json.dumps(aux_columns, ensure_ascii=False)

        lines_vals = []
        for novelty in novelties:
            employee = novelty.employee_id
            contract = self._get_employee_contract(employee)
            aux_map = self._contract_aux_map(contract)
            identification = novelty.identification_id or (
                employee.identification_id if employee else ""
            )
            lines_vals.append(
                {
                    "config_id": self.id,
                    "novelty_id": novelty.id,
                    "identification": identification or "",
                    "employee_name": employee.name if employee else "",
                    "event_name": novelty.event_id.name if novelty.event_id else "",
                    "amount": novelty.amount or 0.0,
                    "total_fix_hours": novelty.total_fix_hours or 0.0,
                    "employee_entry_date_display": self._format_date_display(
                        employee.entry_date if employee else False
                    ),
                    "start_date": novelty.start_date,
                    "start_date_display": self._format_datetime_display(novelty.start_date),
                    "end_date_display": self._format_datetime_display(novelty.end_date),
                    "novelty_state_label": state_selection.get(
                        novelty.state, novelty.state or ""
                    ),
                    "basic_wage": contract.fix_wage_amount if contract else 0.0,
                    "total_wage": contract.wage if contract else 0.0,
                    "aux_amounts_json": json.dumps(aux_map, ensure_ascii=False),
                }
            )

        self.env["hr.novelty.export.line"].create(lines_vals)
        self.state = "preview"
        self.message_post(
            body=_(
                "Previsualización generada: %(lines)s novedades, %(aux)s columnas de auxilios."
            )
            % {"lines": len(lines_vals), "aux": len(aux_columns)}
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_generate_excel_file(self):
        self.ensure_one()
        if not xlsxwriter:
            raise UserError(
                _("La librería xlsxwriter no está instalada. Ejecute: pip install xlsxwriter")
            )
        if not self.line_ids:
            raise UserError(
                _("No hay líneas de previsualización. Ejecute «Previsualizar novedades» primero.")
            )

        aux_columns = self._get_aux_columns()
        headers = FIXED_HEADERS + aux_columns + ["Valor total del salario", "Estado"]

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {"in_memory": True})
        worksheet = workbook.add_worksheet("Novedades")

        header_fmt = workbook.add_format(
            {
                "bold": True,
                "align": "center",
                "valign": "vcenter",
                "border": 1,
                "bg_color": "#D9E1F2",
            }
        )
        text_fmt = workbook.add_format({"border": 1, "align": "left", "valign": "vcenter"})
        number_fmt = workbook.add_format(
            {"border": 1, "align": "right", "valign": "vcenter", "num_format": "#,##0"}
        )

        for col, title in enumerate(headers):
            worksheet.write(0, col, title, header_fmt)

        row_idx = 1
        for line in self.line_ids:
            aux_map = line.get_aux_amounts()
            row = [
                line.identification or "",
                line.employee_name or "",
                line.event_name or "",
                line.amount or 0.0,
                line.total_fix_hours or 0.0,
                line.employee_entry_date_display or "",
                line.start_date_display or "",
                line.end_date_display or "",
                line.basic_wage or 0.0,
            ]
            for col_name in aux_columns:
                row.append(aux_map.get(col_name, 0.0))
            row.append(line.total_wage or 0.0)
            row.append(line.novelty_state_label or "")

            basic_idx = 8
            total_wage_idx = basic_idx + len(aux_columns) + 1
            numeric_cols = {3, 4, basic_idx, total_wage_idx} | set(
                range(basic_idx + 1, basic_idx + 1 + len(aux_columns))
            )

            for col_idx, value in enumerate(row):
                if col_idx in numeric_cols:
                    worksheet.write(row_idx, col_idx, value, number_fmt)
                else:
                    worksheet.write(row_idx, col_idx, value, text_fmt)
            row_idx += 1

        for col_idx in range(len(headers)):
            worksheet.set_column(col_idx, col_idx, 18)

        workbook.close()
        output.seek(0)
        file_data = base64.b64encode(output.read())

        timestamp = fields.Datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"Reporte_Novedades_{self.year}_{int(self.month):02d}_{timestamp}.xlsx"

        record = self.env["hr.novelty.export.record"].create(
            {
                "config_id": self.id,
                "name": file_name,
                "date_generated": fields.Datetime.now(),
                "user_id": self.env.user.id,
                "file_data": file_data,
                "file_name": file_name,
                "line_count": len(self.line_ids),
                "total_amount": self.total_amount,
            }
        )
        self.state = "done"
        self.message_post(body=_("Archivo generado: %s") % file_name)

        return {
            "type": "ir.actions.act_url",
            "url": (
                f"/web/content/hr.novelty.export.record/{record.id}/"
                f"file_data/{file_name}?download=true"
            ),
            "target": "new",
        }

    def action_reset_to_draft(self):
        self.ensure_one()
        self.state = "draft"
        self.line_ids.unlink()
        self.aux_column_names = False
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

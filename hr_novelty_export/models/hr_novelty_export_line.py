# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class HrNoveltyExportLine(models.Model):
    _name = "hr.novelty.export.line"
    _description = "Línea de previsualización reporte de novedades"
    _order = "employee_name, start_date, id"

    config_id = fields.Many2one(
        "hr.novelty.export.config",
        string="Configuración",
        required=True,
        ondelete="cascade",
        index=True,
    )
    novelty_id = fields.Many2one("hr.novelty", string="Novedad", readonly=True)
    identification = fields.Char(string="N° Documento", readonly=True)
    employee_name = fields.Char(string="Nombre del empleado", readonly=True)
    event_name = fields.Char(string="Nombre del evento", readonly=True)
    amount = fields.Float(string="Valor del evento", readonly=True, digits=(16, 2))
    total_fix_hours = fields.Float(
        string="Horas totales",
        readonly=True,
        digits=(16, 2),
        help="Corresponde a total_fix_hours en la novedad.",
    )
    employee_entry_date_display = fields.Char(
        string="Fecha inicio contrato",
        readonly=True,
        help="Fecha de ingreso del empleado (hr.employee.entry_date).",
    )
    start_date = fields.Datetime(string="Fecha inicio", readonly=True)
    start_date_display = fields.Char(string="Fecha inicio (texto)", readonly=True)
    end_date_display = fields.Char(string="Fecha finalización", readonly=True)
    basic_wage = fields.Float(string="Salario básico", readonly=True, digits=(16, 2))
    total_wage = fields.Float(string="Valor total del salario", readonly=True, digits=(16, 2))
    aux_amounts_json = fields.Text(string="Auxilios (JSON)", readonly=True)
    novelty_state_label = fields.Char(string="Estado", readonly=True)

    def get_aux_amounts(self):
        self.ensure_one()
        if not self.aux_amounts_json:
            return {}
        try:
            data = json.loads(self.aux_amounts_json)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

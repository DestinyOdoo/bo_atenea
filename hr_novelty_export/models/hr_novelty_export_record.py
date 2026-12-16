# -*- coding: utf-8 -*-
from odoo import fields, models


class HrNoveltyExportRecord(models.Model):
    _name = "hr.novelty.export.record"
    _description = "Historial de archivos de reporte de novedades"
    _order = "date_generated desc"

    config_id = fields.Many2one(
        "hr.novelty.export.config",
        string="Configuración",
        required=True,
        ondelete="cascade",
        index=True,
    )
    name = fields.Char(string="Nombre del archivo", required=True, readonly=True)
    date_generated = fields.Datetime(
        string="Fecha de generación",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Generado por",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    file_data = fields.Binary(string="Archivo", required=True, readonly=True, attachment=True)
    file_name = fields.Char(string="Nombre", readonly=True)
    line_count = fields.Integer(string="Cantidad de líneas", readonly=True)
    total_amount = fields.Float(string="Total valor eventos", readonly=True, digits=(16, 2))

    def action_download_file(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": (
                f"/web/content/hr.novelty.export.record/{self.id}/"
                f"file_data/{self.file_name}?download=true"
            ),
            "target": "self",
        }

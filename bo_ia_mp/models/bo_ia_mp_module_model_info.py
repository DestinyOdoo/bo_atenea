# -*- coding: utf-8 -*-

import json
import re

from psycopg2 import sql

from odoo import api, fields, models
from odoo.addons.bo_license_client.security.security import require_valid_license


class BoIaMpModuleModelInfo(models.Model):
    """
    Model metadata per module: links ir.module.module to ir.model
    and exposes model technical name, table name, and field list.
    """

    _name = "bo.ia.mp.module.model.info"
    _description = "BO IA Memory Point - Module Model Info"
    _order = "model_name"

    module_id = fields.Many2one(
        comodel_name="ir.module.module",
        string="Application",
        required=True,
        ondelete="cascade",
        index=True,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Odoo Model",
        required=True,
        ondelete="cascade",
        index=True,
    )
    model_name = fields.Char(
        string="Technical Name",
        related="model_id.model",
        store=True,
        readonly=True,
    )
    table_name = fields.Char(
        string="Table Name",
        compute="_compute_table_name",
        store=True,
    )
    field_names = fields.Text(
        string="Fields",
        compute="_compute_field_names",
        store=True,
    )
    sample_data_json = fields.Text(
        string="Sample Data (JSON)",
        help="JSON with sample records from the table for AI. "
             "Quantity configurable via system parameters.",
        readonly=True,
    )

    def _get_sample_record_limit(self):
        """Sample record limit (configurable). Default: 100."""
        return int(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("bo_ia_mp.sample_record_limit", "100")
        )

    def action_load_sample_data(self):
        """
        Load sample records into sample_data_json using a simple SQL SELECT.
        No ORM, no model loading - avoids triggers, computed fields, and
        cross-module dependencies.
        """
        # Valid table name: only alphanumeric and underscores
        _valid_table = re.compile(r"^[a-zA-Z0-9_]+$").match
        for rec in self:
            if not rec.table_name:
                rec.sample_data_json = "[]"
                continue
            if not _valid_table(rec.table_name):
                rec.sample_data_json = "[]"
                continue
            try:
                with self.env.cr.savepoint():
                    limit = rec._get_sample_record_limit()
                    query = sql.SQL("SELECT * FROM {} LIMIT %s").format(
                        sql.Identifier(rec.table_name)
                    )
                    self.env.cr.execute(query, [limit])
                    columns = [d[0] for d in self.env.cr.description]
                    rows = self.env.cr.fetchall()
                    data = [dict(zip(columns, row)) for row in rows]
                    rec.sample_data_json = json.dumps(data, default=str, indent=2)
            except Exception:
                rec.sample_data_json = "[]"

    @api.depends("model_id", "model_id.model")
    def _compute_table_name(self):
        """
        Get database table name from model technical name.
        Odoo convention: model 'x.y.z' -> table 'x_y_z'.
        """
        for rec in self:
            if not rec.model_id or not rec.model_id.model:
                rec.table_name = ""
                continue
            rec.table_name = rec.model_id.model.replace(".", "_")

    @api.depends("model_id")
    def _compute_field_names(self):
        """List all field names for the model (from ir.model.fields)."""
        for rec in self:
            if not rec.model_id:
                rec.field_names = ""
                continue
            fields_domain = [("model_id", "=", rec.model_id.id)]
            field_records = self.env["ir.model.fields"].search(
                fields_domain, order="name"
            )
            rec.field_names = ", ".join(field_records.mapped("name"))

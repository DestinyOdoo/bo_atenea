# -*- coding: utf-8 -*-

import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.addons.bo_license_client.security.security import require_valid_license


class BoIaMpSavedQuery(models.Model):
    """
    Stores SQL queries for AI consumption. Only SELECT queries are allowed.
    """

    _name = "bo.ia.mp.saved.query"
    _description = "BO IA MP - Saved Query (SELECT only)"
    _order = "name"

    name = fields.Char(
        string="Name",
        required=True,
        help="Identifier or short description for the query.",
    )
    query = fields.Text(
        string="Query",
        required=True,
        help="SQL query. Only SELECT allowed. Use placeholders: "
             "{{date_from}}, {{date_to}}, {{datetime_from}}, {{datetime_to}}",
    )
    description = fields.Text(string="Description")
    active = fields.Boolean(default=True)

    # Forbidden SQL keywords (write operations)
    _FORBIDDEN_KEYWORDS = (
        "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER",
        "TRUNCATE", "REPLACE", "GRANT", "REVOKE", "EXECUTE",
        "EXEC", "CALL", "MERGE", "COPY",
    )

    @api.model
    def create(self, vals):
        return super().create(vals)

    def write(self, vals):
        return super().write(vals)

    def unlink(self):
        return super().unlink()

    def _is_select_only(self, sql):
        """Check that the query is SELECT-only (no write operations)."""
        if not sql or not sql.strip():
            return False
        # Remove comments (-- and /* */) for safer check
        sql_clean = re.sub(r"--[^\n]*", "", sql)
        sql_clean = re.sub(r"/\*.*?\*/", "", sql_clean, flags=re.DOTALL)
        sql_upper = sql_clean.upper().strip()
        # Must start with SELECT or WITH (for CTEs)
        if not (sql_upper.startswith("SELECT") or sql_upper.startswith("WITH")):
            return False
        # Check for forbidden keywords
        for kw in self._FORBIDDEN_KEYWORDS:
            # Word boundary to avoid false positives (e.g. "SELECT" in "selected")
            pattern = r"\b" + re.escape(kw) + r"\b"
            if re.search(pattern, sql_upper):
                return False
        return True

    @api.constrains("query")
    def _check_query_select_only(self):
        for rec in self:
            if rec.query and not rec._is_select_only(rec.query):
                raise ValidationError(
                    "Only SELECT queries are allowed. "
                    "UPDATE, INSERT, DELETE and other write operations are forbidden."
                )

# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT
from odoo.addons.bo_license_client.security.security import require_valid_license

_logger = logging.getLogger(__name__)


class BoIaMpQueryExecution(models.Model):
    """
    Stores results of saved query executions by period (hourly, daily, weekly, monthly).
    """

    _name = "bo.ia.mp.query.execution"
    _description = "BO IA MP - Query Execution Result"
    _order = "execution_date desc, query_id, period_type"
    _rec_name = "display_name"

    query_id = fields.Many2one(
        "bo.ia.mp.saved.query",
        string="Query",
        required=True,
        ondelete="cascade",
        index=True,
    )
    period_type = fields.Selection(
        [
            ("hourly", "Hourly"),
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
        ],
        string="Period Type",
        required=True,
        index=True,
    )
    period_start = fields.Datetime(string="Period Start", required=True)
    period_end = fields.Datetime(string="Period End", required=True)
    result_json = fields.Text(string="Result JSON", readonly=True)
    record_count = fields.Integer(string="Record Count", readonly=True)
    execution_date = fields.Datetime(
        string="Execution Date",
        default=fields.Datetime.now,
        readonly=True,
    )

    display_name = fields.Char(
        string="Display Name",
        compute="_compute_display_name",
        store=True,
    )

    @api.depends("query_id.name", "period_type", "period_start", "period_end")
    def _compute_display_name(self):
        for rec in self:
            if rec.query_id and rec.period_start:
                rec.display_name = (
                    f"{rec.query_id.name} | {rec.period_type} | "
                    f"{rec.period_start.strftime('%Y-%m-%d %H:%M')} - "
                    f"{rec.period_end.strftime('%Y-%m-%d %H:%M')}"
                )
            else:
                rec.display_name = "Query Execution"

    def _inject_date_placeholders(self, query_text, period_start, period_end):
        """Replace placeholders with actual date/datetime values."""
        dt_fmt = DEFAULT_SERVER_DATETIME_FORMAT
        date_fmt = "%Y-%m-%d"
        replacements = {
            "{{date_from}}": period_start.strftime(date_fmt),
            "{{date_to}}": period_end.strftime(date_fmt),
            "{{datetime_from}}": period_start.strftime(dt_fmt),
            "{{datetime_to}}": period_end.strftime(dt_fmt),
        }
        result = query_text
        for placeholder, value in replacements.items():
            result = result.replace(placeholder, value)
        return result

    def _execute_query_safe(self, query_text):
        """
        Execute raw SQL SELECT and return list of dicts.
        Uses simple SQL execution (no ORM).
        """
        if not query_text or not query_text.strip():
            return []
        try:
            self.env.cr.execute(query_text)
            columns = [d[0] for d in self.env.cr.description]
            rows = self.env.cr.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            _logger.warning(
                "bo_ia_mp: Query execution failed: %s. Query: %s",
                e,
                query_text[:200],
            )
            raise

    @require_valid_license
    def _run_query_for_period(self, query_rec, period_start, period_end):
        """Execute a saved query for the given period and create execution record."""
        query_text = self._inject_date_placeholders(
            query_rec.query, period_start, period_end
        )
        data = self._execute_query_safe(query_text)
        return {
            "query_id": query_rec.id,
            "period_start": period_start,
            "period_end": period_end,
            "result_json": json.dumps(data, default=str, indent=2),
            "record_count": len(data),
        }


class BoIaMpSavedQuery(models.Model):
    _inherit = "bo.ia.mp.saved.query"

    execution_ids = fields.One2many(
        "bo.ia.mp.query.execution",
        "query_id",
        string="Executions",
        readonly=True,
    )
    execution_count = fields.Integer(
        string="Execution Count",
        compute="_compute_execution_count",
        store=True,
    )

    @api.depends("execution_ids")
    def _compute_execution_count(self):
        for rec in self:
            rec.execution_count = len(rec.execution_ids)

    @require_valid_license
    def action_execute_queries(self):
        """
        Execute all active saved queries (hourly/daily/weekly/monthly per schedule).
        Can be called manually or from cron.
        """
        return self._run_cron_logic(datetime.now())

    @require_valid_license
    def _run_cron_logic(self, now):
        """
        Run queries for: hourly (current day to now), daily (yesterday if midnight),
        weekly (last week if Monday), monthly (last month if 1st).
        """
        Execution = self.env["bo.ia.mp.query.execution"]
        queries = self.search([("active", "=", True)])
        if not queries:
            return True

        created = 0

        # 5.1 Hourly: current hour window (incremental, one record per hour)
        period_start = now.replace(minute=0, second=0, microsecond=0)
        period_end = period_start + timedelta(hours=1) - timedelta(seconds=1)
        if period_end > now:
            period_end = now

        for q in queries:
            try:
                vals = Execution._run_query_for_period(
                    q, period_start, period_end
                )
                vals["period_type"] = "hourly"
                # Avoid duplicates: same query, same hour
                existing = Execution.search([
                    ("query_id", "=", q.id),
                    ("period_type", "=", "hourly"),
                    ("period_start", "=", period_start),
                ], limit=1)
                if not existing:
                    Execution.sudo().create(vals)
                    created += 1
            except Exception as e:
                _logger.warning(
                    "bo_ia_mp: Hourly execution failed for query %s: %s",
                    q.name,
                    e,
                )

        # 5.2 Daily: when we passed midnight, run for full previous day
        if now.hour == 0:
            yesterday = (now.date() - timedelta(days=1))
            day_start = datetime.combine(
                yesterday, datetime.min.time()
            )
            day_end = datetime.combine(
                yesterday, datetime.max.time()
            )
            for q in queries:
                try:
                    vals = Execution._run_query_for_period(
                        q, day_start, day_end
                    )
                    vals["period_type"] = "daily"
                    existing = Execution.search([
                        ("query_id", "=", q.id),
                        ("period_type", "=", "daily"),
                        ("period_start", "=", day_start),
                    ], limit=1)
                    if not existing:
                        Execution.sudo().create(vals)
                        created += 1
                except Exception as e:
                    _logger.warning(
                        "bo_ia_mp: Daily execution failed for query %s: %s",
                        q.name,
                        e,
                    )

        # 5.3 Weekly: when Monday 00:xx, run for full previous week
        if now.weekday() == 0 and now.hour == 0:
            last_sunday = now.date() - timedelta(days=1)
            last_monday = last_sunday - timedelta(days=6)
            week_start = datetime.combine(
                last_monday, datetime.min.time()
            )
            week_end = datetime.combine(
                last_sunday, datetime.max.time()
            )
            for q in queries:
                try:
                    vals = Execution._run_query_for_period(
                        q, week_start, week_end
                    )
                    vals["period_type"] = "weekly"
                    existing = Execution.search([
                        ("query_id", "=", q.id),
                        ("period_type", "=", "weekly"),
                        ("period_start", "=", week_start),
                    ], limit=1)
                    if not existing:
                        Execution.sudo().create(vals)
                        created += 1
                except Exception as e:
                    _logger.warning(
                        "bo_ia_mp: Weekly execution failed for query %s: %s",
                        q.name,
                        e,
                    )

        # 5.4 Monthly: when day 1 and hour 0, run for full previous month
        if now.day == 1 and now.hour == 0:
            last_day = now.date() - timedelta(days=1)
            first_day = last_day.replace(day=1)
            month_start = datetime.combine(
                first_day, datetime.min.time()
            )
            month_end = datetime.combine(
                last_day, datetime.max.time()
            )
            for q in queries:
                try:
                    vals = Execution._run_query_for_period(
                        q, month_start, month_end
                    )
                    vals["period_type"] = "monthly"
                    existing = Execution.search([
                        ("query_id", "=", q.id),
                        ("period_type", "=", "monthly"),
                        ("period_start", "=", month_start),
                    ], limit=1)
                    if not existing:
                        Execution.sudo().create(vals)
                        created += 1
                except Exception as e:
                    _logger.warning(
                        "bo_ia_mp: Monthly execution failed for query %s: %s",
                        q.name,
                        e,
                    )

        _logger.info("bo_ia_mp: Cron created %s execution records", created)
        return True

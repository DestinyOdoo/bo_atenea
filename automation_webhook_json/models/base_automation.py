# -*- coding: utf-8 -*-
from odoo import api, fields, models


class BaseAutomation(models.Model):
    _inherit = 'base.automation'

    # no store, se calcula cada vez que se muestra
    webhook_log_count = fields.Integer(
        string='Logs',
        compute='_compute_webhook_log_count',
        compute_sudo=True,
    )

    def _compute_webhook_log_count(self):
        # agrupa por regla y arma un dict {rule_id: count}
        ids = self.ids
        counts = {}
        if ids:
            data = self.env['ir.logging'].read_group(
                [('webhook_rule_id', 'in', ids)],
                ['webhook_rule_id'],
                ['webhook_rule_id'],
            )
            counts = {d['webhook_rule_id'][0]: d['webhook_rule_id_count'] for d in data}

        for rec in self:
            rec.webhook_log_count = counts.get(rec.id, 0)

    def action_view_webhook_logs(self):
        self.ensure_one()
        action = self.env.ref('automation_webhook_json.action_ir_logging_webhook').read()[0]
        action['domain'] = [('webhook_rule_id', '=', self.id)]
        action['context'] = {'default_webhook_rule_id': self.id}
        return action

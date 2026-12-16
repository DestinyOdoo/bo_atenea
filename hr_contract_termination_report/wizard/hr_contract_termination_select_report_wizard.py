
import base64
from odoo import api, fields, models
from odoo.exceptions import UserError


class HrContractTerminationSelectReportWizard(models.TransientModel):

    _name = 'hr.contract.termination.select.report.wizard'

    ir_actions_report_id = fields.Many2one(
        'ir.actions.report',
        domain=[("model", "=", "hr.contract.completion")],
        string="Select Report to Donwload")


    def confirm(self):
        self.ensure_one()
        if not self.ir_actions_report_id:
            raise UserError("You must select a report.")
        report = self.ir_actions_report_id
        active_id = self._context.get('active_id')
        return {
            'type': 'ir.actions.report',
            'report_type': 'qweb-pdf',
            'report_name': report.report_name,
            'name': report.name,
            'context': {
                'active_model': 'hr.contract.completion',
                'active_ids': [active_id],
            }
        }

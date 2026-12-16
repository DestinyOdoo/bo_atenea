from datetime import datetime
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
import threading
import logging
_logger = logging.getLogger(__name__)


class HrPayslipEmployees(models.TransientModel):
    """Hr Payslip Employees."""

    _inherit = "hr.payslip.employees"


    def compute_sheet_1(self):
        message = 'The process finish in (%s) seconds!' % (
            3 * len(self.employee_ids))
        view_id = self.env.ref(
            'hr_payroll_destiny.hr_payslip_employees_confirm_wizard').id
        thread = threading.Thread(target=self.compute_sheet_thread)
        thread.daemon = True
        thread.start()
        active_id = self.env.context.get('active_id')
        hr_payslip_run_id = self.env['hr.payslip.run'].browse(active_id)
        hr_payslip_run_id.message_post(
            subject="Compute Sheet Process.",
            body=_(
                "The Compute Sheet process is generating in this moment "
                "please wait Process:- %s Date:- %s" % (
                    threading.get_ident(), fields.Date.today())))
        res = {
            'name': _('Confirm'),
            'type': 'ir.actions.act_window',
            'view_type': 'form',
            'view_mode': 'form',
            'res_model': 'hr.payslip.employees.confirm.wizard',
            'view_id': view_id,
            'target': 'new',
            'context': {'message': message},
        }
        return res


    def compute_sheet_thread(self):
        try:
            employee_ids = self.employee_ids.ids
            active_id = self.env.context.get('active_id')

            with self.pool.cursor() as new_cr:

                new_env = api.Environment(new_cr, self.env.uid, self.env.context)
                new_self = new_env['hr.payslip.employees'].create({
                    'employee_ids': [(6, 0, employee_ids)]
                })
                new_self = new_self.with_context(active_id=active_id)
                new_self.compute_sheet()
                new_cr.commit()
                payslip_run = new_env['hr.payslip.run'].browse(active_id)
                payslip_run.message_post(
                    subject="Compute Sheet Process Completed",
                    body=_("The Compute Sheet process has completed successfully."))
                new_cr.commit()
        except Exception as error:
            _logger.error("Error in compute_sheet_thread: %s", error, exc_info=True)
            try:
                with self.pool.cursor() as error_cr:
                    error_env = api.Environment(error_cr, self.env.uid, self.env.context)
                    active_id = self.env.context.get('active_id')
                    if active_id:
                        payslip_run = error_env['hr.payslip.run'].browse(active_id)
                        if hasattr(payslip_run, 'result_process'):
                            payslip_run.result_process = str(error)
                        payslip_run.message_post(
                            subject="Compute Sheet Process Failed",
                            body=_("The Compute Sheet process failed with error: %s") % str(error))
                        error_cr.commit()
            except Exception as nested_error:
                _logger.error("Error updating payslip run: %s", nested_error, exc_info=True)

    def compute_sheet(self):
        """Overwrite compute sheet for check contract date."""
        payslips = self.env['hr.payslip']

        if hasattr(self, 'employee_ids') and self.employee_ids:
            employee_ids = self.employee_ids.ids
        else:
            data = self.read(['employee_ids'])[0]
            employee_ids = data.get('employee_ids', [])
        active_id = self.env.context.get('active_id')
        if not active_id:
            raise UserError(_("No active payslip run found."))
        payslip_run = self.env['hr.payslip.run'].browse(active_id)
        run_data = payslip_run.read(['date_start', 'date_end',
                                   'pay_annual', 'pay_biannual', 'rule_ids',
                                   'pay_contributions'])[0]
        from_date = run_data.get('date_start')
        to_date = run_data.get('date_end')

        if not employee_ids:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))
        for employee in self.env['hr.employee'].browse(employee_ids):
            employee_from_date = from_date
            employee_to_date = to_date
            contracts = employee._get_contracts(employee_from_date, employee_to_date, states=['open', 'close'])
            if not contracts:
                contracts = self.env['hr.contract'].search([
                    ('employee_id', '=', employee.id),
                    ('state', 'in', ['open', 'close']),
                    '|',
                    ('date_end', '=', False),
                    ('date_end', '>=', employee_from_date),
                    ('date_start', '<=', employee_to_date),
                ], limit=1)
            if not contracts:
                _logger.warning("No contract found for employee %s", employee.name)
                continue
            contract = contracts[0]
            if contract.date_start and\
                    contract.date_start.month == from_date.month and\
                    contract.date_start.year == from_date.year:
                employee_from_date = contract.date_start
            if contract.date_end and\
                    contract.date_end.month == to_date.month and\
                    contract.date_end.year == to_date.year:

                employee_to_date = contract.date_end
            struct_id = False
            if hasattr(contract, 'structure_type_id') and contract.structure_type_id:
                if hasattr(contract.structure_type_id, 'default_struct_id') and contract.structure_type_id.default_struct_id:
                    struct_id = contract.structure_type_id.default_struct_id.id
            if not struct_id and hasattr(contract, 'struct_id') and contract.struct_id:
                struct_id = contract.struct_id.id
            if not struct_id:
                default_struct = self.env['hr.payroll.structure'].search([
                    ('company_id', '=', employee.company_id.id)
                ], limit=1)
                if default_struct:
                    struct_id = default_struct.id
            if not struct_id:
                _logger.warning("No payroll structure found for employee %s", employee.name)
                continue
            payslip_name = _('Salary Slip of %s for %s') % (employee.name, employee_from_date.strftime('%B-%Y'))
            worked_days_lines = []
            try:
                temp_payslip = self.env['hr.payslip'].new({
                    'employee_id': employee.id,
                    'contract_id': contract.id,
                    'date_from': employee_from_date,
                    'date_to': employee_to_date,
                    'struct_id': struct_id,
                })
                worked_days_lines = temp_payslip._get_worked_day_lines()
            except Exception as e:
                _logger.warning("Error getting worked days for employee %s: %s", employee.name, e)
                worked_days_lines = [{
                    'name': 'Regular Working Days',
                    'sequence': 1,
                    'code': 'WORK100',
                    'number_of_days': 30,  # Default, should be calculated properly
                    'number_of_hours': 240,  # Default, should be calculated properly
                    'contract_id': contract.id,
                }]
            input_lines = []
            try:
                # You can add specific input lines here if needed
                pass
            except Exception as e:
                _logger.warning("Error getting input lines for employee %s: %s", employee.name, e)
            res = {
                'employee_id': employee.id,
                'name': payslip_name,
                'struct_id': contract.struct_id.id,
                'contract_id': contract.id,
                'payslip_run_id': active_id,
                'input_line_ids': [(0, 0, x) for x in input_lines],
                'worked_days_line_ids': [(0, 0, x) for x in worked_days_lines],
                'date_from': employee_from_date,
                'date_to': employee_to_date,
                'pay_annual': run_data.get('pay_annual'),
                'pay_biannual': run_data.get('pay_biannual'),
                'pay_contributions': run_data.get('pay_contributions'),
                'rule_ids': [(6, 0, run_data.get('rule_ids', []))],
                'company_id': employee.company_id.id,
            }
            try:
                payslip = self.env['hr.payslip'].create(res)
                if not payslip.worked_days_line_ids:
                    try:
                        payslip._onchange_employee()
                    except:
                        try:
                            worked_days = payslip._get_worked_day_lines()
                            for wd in worked_days:
                                payslip.worked_days_line_ids.create(dict(wd, payslip_id=payslip.id))
                        except Exception as wd_error:
                            _logger.warning("Could not generate worked days for %s: %s", employee.name, wd_error)
                payslip.compute_sheet()
                _logger.info("Payslip created successfully for employee %s", employee.name)
            except Exception as e:
                _logger.error("Error creating payslip for employee %s: %s", employee.name, e, exc_info=True)
                continue
        return {'type': 'ir.actions.act_window_close'}


class UpdateLeavesDetails(models.TransientModel):

    _name = "update.leaves.details.wizard"
    _description = "Update Leaves Details"

    employee_ids = fields.Many2many(
        'hr.employee', string='Employees', copy=False)


    def default_get(self, fields):
        res = super(UpdateLeavesDetails, self).default_get(fields)
        active_ids = self._context.get('active_ids')
        employees = self.env['hr.employee'].browse(active_ids)
        res.update({'employee_ids': [(6, 0, employees.ids)]})
        return res


    def update_leaves_details(self):
        for employee_id in self.employee_ids:
            employee_id.calculate_leaves_details()


class HrPayslipEmployeesConfirmWizard(models.TransientModel):
    _name = 'hr.payslip.employees.confirm.wizard'
    _description = 'Hr Payslip Employees Confirm Wizard'


    def get_message(self):
        if self.env.context.get("message", False):
            return self.env.context.get("message")
        return False

    message = fields.Text(
        string="Message",
        readonly=True,
        default=get_message)


class MultiActionAccumulate(models.TransientModel):
    _name = 'multi.action.accumulate'
    _description = 'Multi Action Accumulate'


    def default_get(self, fields):
        res = super(MultiActionAccumulate, self).default_get(fields)
        active_ids = self._context.get('active_ids')
        hr_payslip_ids = self.env['hr.payslip'].browse(active_ids)
        res.update({'hr_payslip_ids': [(6, 0, hr_payslip_ids.ids)]})
        return res


    def action_acumulate(self):
        for hr_payslip_id in self.hr_payslip_ids:
            if hr_payslip_id.state == 'done':
                hr_payslip_id.action_acumulate()

    hr_payslip_ids = fields.Many2many('hr.payslip', string='Payslips')

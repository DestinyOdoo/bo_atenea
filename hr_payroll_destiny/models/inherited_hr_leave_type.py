
from odoo import fields, models, api


class HrLeaveType(models.Model):
    """Hr Leave Type."""

    _name = 'hr.leave.type'
    _inherit = ['hr.leave.type', 'mail.thread', 'mail.activity.mixin']

    vacation_pay_31 = fields.Boolean("Vacation Pay 31")
    is_sumar_en_nomina = fields.Boolean("Sumar en Nomina")
    no_count_in_payroll = fields.Boolean("No Count In Payroll")
    autocalculate_leave = fields.Boolean('Auto Calculate Leave', default=False)
    no_count_rent = fields.Boolean('No Count Rent', default=False)
    exclude_calculate_payslip = fields.Boolean(
        'Exclude Calculate Payslip', default=False)
    valid = fields.Boolean("Valid")


class HrLeave(models.Model):
    _inherit = "hr.leave"

    description = fields.Text('Description Details')
    


    def write(self, vals):
        res = super(HrLeave, self).write(vals)
        self.employee_id.calculate_leaves_details()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        res = super(HrLeave, self).create(vals_list)
        for rec in res:
            if rec.employee_id:
                rec.employee_id.calculate_leaves_details()
        return res



class HolidaysAllocation(models.Model):
    _inherit = "hr.leave.allocation"

    payslip_id = fields.Many2one('hr.payslip', string='Pay Slip')
    description = fields.Text('Description Details')


    def write(self, vals):
        res = super(HolidaysAllocation, self).write(vals)
        self.employee_id.calculate_leaves_details()
        return res


    def create(self, vals):
        res = super(HolidaysAllocation, self).create(vals)
        res.employee_id.calculate_leaves_details()
        return res

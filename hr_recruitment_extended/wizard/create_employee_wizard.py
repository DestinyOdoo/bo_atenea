from odoo import api, fields, models
from odoo.exceptions import ValidationError



class CreateEmployeeWizard(models.TransientModel):
    _name = 'hr.create.employee.wizard'
    _description = 'HR Create Employee'

    partner_id = fields.Many2one('res.partner', string='Partner', required=True)
    work_email = fields.Text(string="Work Mail")
    department_id = fields.Many2one(
        'hr.department', string='Department')
    job_id = fields.Many2one(
        'hr.job', string='Job')
    macro_area_id = fields.Many2one(
        'macro.area', string='Macro Area')
    work_group_id = fields.Many2one(
        'work.group', string='Work Group')
    function_execute_id = fields.Many2one(
        'function.executed', string='Function Executed')
    parent_id = fields.Many2one(
        'hr.employee', string='Responsable')
    gender = fields.Selection(related="partner_id.gender")
    birthday = fields.Date(string='Birthday')
    bank_account_id = fields.Many2one(
        'res.partner.bank', string='Bank Account')
    country_id = fields.Many2one(
        'res.country', string='Country')
    document_type = fields.Char()
    identification_number = fields.Char(related="partner_id.vat")

    def confirm(self):
        self.ensure_one()   
        # Check if partner already has an employee
        existing_employee = self.env['hr.employee'].search([
            '|',
            ('address_home_id', '=', self.partner_id.id),
            ('partner_id', '=', self.partner_id.id)
        ])
        
        # Create the employee record
        employee_vals = {
                'name': self.partner_id.name,
                'work_email': self.work_email,
                'department_id': self.department_id.id if self.department_id else False,
                'job_id': self.job_id.id if self.job_id else False,
                'macro_area_id': self.macro_area_id.id if self.macro_area_id else False,
                'work_group_id': self.work_group_id.id if self.work_group_id else False,
                'function_executed_id': self.function_execute_id.id if self.function_execute_id else False,
                'job_title': self.job_id.name if self.job_id else False,
                'parent_id': self.parent_id.id if self.parent_id else False,
                'partner_id': self.partner_id.id,  
                'gender': self.gender,
                'birthday': self.birthday,
                'bank_account_id': self.bank_account_id.id if self.bank_account_id else False,
                'country_id': self.country_id.id if self.country_id else False,
                'work_contact_id': self.partner_id.id,
            }

        employee = self.env['hr.employee'].create(employee_vals)
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hr.employee',
            'res_id': employee.id,
            'view_mode': 'form',
            'view_type': 'form',
            'target': 'current',
        }

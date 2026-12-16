from odoo import models, api, fields
import logging
_logger = logging.getLogger(__name__)


class HrEmployeeBase(models.AbstractModel):
    _inherit = 'hr.employee.base'

    work_email = fields.Char('Work Email', compute='_compute_work_contact_details', inverse='_inverse_work_contact_details', store=True, readonly=False)

    @api.depends('work_contact_id', 'work_contact_id.mobile', 'work_contact_id.email')
    def _compute_work_contact_details(self):
        """Override base compute method to prevent email sync"""
        for employee in self:
            if employee.work_contact_id:
                employee.mobile_phone = employee.work_contact_id.mobile

    def _inverse_work_contact_details(self):
        """Override base inverse method to prevent email sync"""
        _logger.info("Base method: Preventing email sync from employee to contact")
        employees_without_work_contact = self.env['hr.employee']
        for employee in self:
            if not employee.work_contact_id:
                employees_without_work_contact += employee
            else:
                employee.work_contact_id.sudo().write({
                    'mobile': employee.mobile_phone,
                })
        if employees_without_work_contact:
            employees_without_work_contact.sudo()._create_work_contacts()

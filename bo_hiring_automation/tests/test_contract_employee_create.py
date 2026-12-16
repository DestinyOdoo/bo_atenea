# -*- coding: utf-8 -*-

from datetime import date

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestContractEmployeeCreate(TransactionCase):

    def test_create_employee_after_sign_does_not_write_related_fields(self):
        """Destiny makes identification/bank related/computed on hr.employee."""
        partner = self.env['res.partner'].create({
            'name': 'Candidate Contract Test',
            'email': 'candidate.contract@example.com',
            'vat': '1015445457',
        })
        job = self.env['hr.job'].create({'name': 'QA Analyst'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Candidate Contract Test',
            'partner_id': partner.id,
            'email_from': 'candidate.contract@example.com',
            'job_id': job.id,
            'bo_hiring_contract_full_name': 'Candidate Contract Test',
            'bo_hiring_contract_email': 'candidate.contract@example.com',
            'bo_hiring_contract_phone': '3001234567',
            'bo_hiring_contract_identification': '1015445457',
            'bo_hiring_contract_birthday': date(1995, 5, 20),
            'bo_hiring_contract_street': 'Calle 1 # 2-3',
            'bo_hiring_contract_data_done': True,
            'bo_hiring_wage': 3000000,
        })
        # Skip portal required-field gate; this test targets employee write rules.
        applicant._bo_hiring_contract_missing_fields = lambda: []

        employee = applicant._bo_hiring_create_employee_and_contract_from_sign()
        self.assertTrue(employee)
        self.assertEqual(applicant.emp_id, employee)
        self.assertTrue(applicant.bo_hiring_contract_employee_created)
        self.assertEqual(employee.partner_id, partner)
        self.assertEqual(partner.vat, '1015445457')
        contract = self.env['hr.contract'].search([
            ('employee_id', '=', employee.id),
        ], limit=1)
        self.assertTrue(contract)
        self.assertEqual(contract.wage, 3000000)

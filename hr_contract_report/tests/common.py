
from odoo.addons.hr.tests.common import TestHrCommon


class TestHrContractReportCommon(TestHrCommon):

    def setUp(self):
        super(TestHrContractReportCommon, self).setUp()

        self.ContractSection = self.env['contract.section']
        self.ContractFormat = self.env['contract.format']
        self.hr_officer = self.res_users_hr_officer.id

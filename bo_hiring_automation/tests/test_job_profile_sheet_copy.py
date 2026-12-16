# -*- coding: utf-8 -*-

import base64

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestJobProfileSheetCopy(TransactionCase):

    def test_job_copy_keeps_profile_sheet(self):
        pdf = base64.b64encode(b'%PDF-1.4\n%bo-hiring-profile\n')
        job = self.env['hr.job'].create({
            'name': 'Profile Sheet Job',
            'bo_hiring_profile_pdf': pdf,
            'bo_hiring_profile_filename': 'ficha_perfil.pdf',
        })
        self.assertTrue(job.bo_hiring_profile_pdf)

        copied = job.copy({'name': 'Profile Sheet Job copy'})
        self.assertTrue(copied.bo_hiring_profile_pdf)
        self.assertEqual(copied.bo_hiring_profile_filename, 'ficha_perfil.pdf')

    def test_duplicate_job_for_process_keeps_profile_sheet(self):
        pdf = base64.b64encode(b'%PDF-1.4\n%bo-hiring-profile-temp\n')
        job = self.env['hr.job'].create({
            'name': 'Open Recruitment Job',
            'bo_hiring_profile_pdf': pdf,
            'bo_hiring_profile_filename': 'ficha_origen.pdf',
        })
        Event = self.env['hr.novelty.event']
        event = Event.search([('is_recruitment', '=', True)], limit=1)
        if not event:
            event = Event.create({
                'name': 'Recruitment test event',
                'is_recruitment': True,
            })
        employee = self.env['hr.employee'].search([], limit=1)
        if not employee:
            employee = self.env['hr.employee'].create({'name': 'Hiring Tester'})
        novelty = self.env['hr.novelty'].create({
            'employee_id': employee.id,
            'event_id': event.id,
            'hr_job_id': job.id,
        })
        if not novelty:
            self.skipTest('Could not create recruitment novelty for the test.')

        new_job = novelty._bo_hiring_duplicate_job_for_process(job)
        self.assertTrue(new_job)
        self.assertNotEqual(new_job.id, job.id)
        self.assertTrue(new_job.name.lower().endswith(' temp'))
        self.assertTrue(new_job.bo_hiring_profile_pdf)
        self.assertEqual(new_job.bo_hiring_profile_filename, 'ficha_origen.pdf')
        self.assertEqual(novelty.hr_job_id, new_job)

# -*- coding: utf-8 -*-

from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestContractFormCities(TransactionCase):

    def setUp(self):
        super().setUp()
        self.country = self.env['res.country'].search([('code', '=', 'CO')], limit=1)
        if not self.country:
            self.country = self.env['res.country'].create({
                'name': 'Colombia',
                'code': 'CO',
            })
        self.state = self.env['res.country.state'].search([
            ('country_id', '=', self.country.id),
        ], limit=1)
        if not self.state:
            self.state = self.env['res.country.state'].create({
                'name': 'Cundinamarca',
                'code': 'CUN',
                'country_id': self.country.id,
            })
        self.city = self.env['res.city'].search([
            ('state_id', '=', self.state.id),
        ], limit=1)
        if not self.city:
            self.city = self.env['res.city'].create({
                'name': 'Bogotá Test',
                'country_id': self.country.id,
                'state_id': self.state.id,
            })
        self.job = self.env['hr.job'].create({'name': 'Contract city job'})
        self.applicant = self.env['hr.applicant'].create({
            'partner_name': 'City Candidate',
            'job_id': self.job.id,
        })

    def test_save_keeps_city_and_city_of_birth(self):
        values = {
            'bo_hiring_contract_full_name': 'City Candidate',
            'bo_hiring_contract_identification_type_id': False,
            'bo_hiring_contract_identification': '123',
            'bo_hiring_contract_phone': '300',
            'bo_hiring_contract_email': 'city@example.com',
            'bo_hiring_contract_country_id': self.country.id,
            'bo_hiring_contract_state_id': self.state.id,
            'bo_hiring_contract_city_id': self.city.id,
            'bo_hiring_contract_zip': '110111',
            'bo_hiring_contract_street': 'Calle 1',
            'bo_hiring_contract_nationality_id': self.country.id,
            'bo_hiring_contract_birthday': '1990-01-01',
            'bo_hiring_contract_country_of_birth_id': self.country.id,
            'bo_hiring_contract_state_of_birth_id': self.state.id,
            'bo_hiring_contract_city_of_birth_id': self.city.id,
            'bo_hiring_contract_eps_id': False,
            'bo_hiring_contract_pension_fund_id': False,
            'bo_hiring_contract_arl_id': False,
            'bo_hiring_contract_cesantias_id': False,
            'bo_hiring_contract_bank_id': False,
            'bo_hiring_contract_acc_type': False,
            'bo_hiring_contract_acc_number': '',
        }
        self.applicant._bo_hiring_save_contract_form_values(values)
        self.assertEqual(self.applicant.bo_hiring_contract_city_id, self.city)
        self.assertEqual(self.applicant.bo_hiring_contract_city_of_birth_id, self.city)

        # Empty city in a later POST must not wipe the saved value.
        values['bo_hiring_contract_city_id'] = False
        values['bo_hiring_contract_city_of_birth_id'] = False
        self.applicant._bo_hiring_save_contract_form_values(values)
        self.assertEqual(self.applicant.bo_hiring_contract_city_id, self.city)
        self.assertEqual(self.applicant.bo_hiring_contract_city_of_birth_id, self.city)

    def test_birthday_rejects_under_16(self):
        today = date.today()
        under_16 = date(today.year - 15, today.month, min(today.day, 28))
        with self.assertRaises(UserError):
            self.applicant._bo_hiring_save_contract_form_values({
                'bo_hiring_contract_full_name': 'Underage',
                'bo_hiring_contract_birthday': under_16,
            })

        allowed = self.applicant._bo_hiring_min_contract_birth_date(today)
        self.applicant._bo_hiring_save_contract_form_values({
            'bo_hiring_contract_full_name': 'Adult enough',
            'bo_hiring_contract_birthday': allowed,
        })
        self.assertEqual(self.applicant.bo_hiring_contract_birthday, allowed)

    def test_state_and_city_catalogs_filter_by_country(self):
        from odoo.addons.bo_hiring_automation.controllers.contract_form import (
            BoHiringContractForm,
        )
        controller = BoHiringContractForm()

        other_country = self.env['res.country'].search([
            ('code', '=', 'MX'),
        ], limit=1)
        if not other_country:
            other_country = self.env['res.country'].create({
                'name': 'Mexico',
                'code': 'MX',
            })
        other_state = self.env['res.country.state'].search([
            ('country_id', '=', other_country.id),
        ], limit=1)
        if not other_state:
            other_state = self.env['res.country.state'].create({
                'name': 'Jalisco Test',
                'code': 'JAL-T',
                'country_id': other_country.id,
            })
        other_city = self.env['res.city'].create({
            'name': 'Guadalajara Test',
            'country_id': other_country.id,
            'state_id': other_state.id,
        })

        states_co = controller._state_records(
            country_id=self.country.id,
            selected_id=other_state.id,
            env=self.env,
        )
        self.assertIn(self.state, states_co)
        self.assertNotIn(other_state, states_co)

        cities_co_state = controller._city_records(
            state_id=self.state.id,
            country_id=self.country.id,
            selected_id=other_city.id,
            env=self.env,
        )
        self.assertIn(self.city, cities_co_state)
        self.assertNotIn(other_city, cities_co_state)

        self.assertFalse(
            controller._compatible_state_id(
                other_state.id, self.country.id, env=self.env,
            )
        )
        self.assertEqual(
            controller._compatible_state_id(
                self.state.id, self.country.id, env=self.env,
            ),
            self.state.id,
        )

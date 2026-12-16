# -*- coding: utf-8 -*-

from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestHiringOfferLetter(TransactionCase):

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': 'César Pérez',
            'email': 'cesar@example.com',
        })
        self.job = self.env['hr.job'].create({
            'name': 'Motion Graphics',
        })
        self.applicant = self.env['hr.applicant'].create({
            'partner_name': 'César Pérez',
            'partner_id': self.partner.id,
            'email_from': 'cesar@example.com',
            'job_id': self.job.id,
            'bo_hiring_wage': 7000000,
            'bo_hiring_fix_wage_amount': 4900000,
        })

    def test_contract_full_name_allows_saving_email(self):
        applicant = self.env['hr.applicant'].create({
            'name': 'Fullstack Developer',
            'job_id': self.job.id,
        })
        applicant.write({
            'bo_hiring_contract_full_name': 'Julián David Torres Beltrán',
            'email_from': 'julian@example.com',
        })
        self.assertEqual(applicant.partner_name, 'Julián David Torres Beltrán')
        self.assertEqual(applicant.email_from, 'julian@example.com')
        self.assertTrue(applicant.partner_id)

        named_first = self.env['hr.applicant'].create({
            'name': 'Fullstack Developer',
            'job_id': self.job.id,
            'bo_hiring_contract_full_name': 'Ana Gómez',
        })
        named_first.write({'email_from': 'ana@example.com'})
        self.assertEqual(named_first.partner_name, 'Ana Gómez')
        self.assertEqual(named_first.email_from, 'ana@example.com')

        missing_name = self.env['hr.applicant'].create({
            'name': 'Fullstack Developer',
            'job_id': self.job.id,
        })
        with self.assertRaises(UserError):
            missing_name.write({'email_from': 'sin-nombre@example.com'})

    def test_contract_company_is_resolved_when_generating(self):
        other = self.env['res.company'].create({
            'name': 'Otra Empresa SAS',
            'vat': '900111222',
        })
        other.bo_hiring_legal_representative_id = self.partner
        self.job.write({'company_id': other.id})
        if self.applicant.department_id:
            self.applicant.department_id.write({'company_id': other.id})
        company = self.applicant._bo_hiring_contract_company()
        self.assertEqual(company, other)
        values = self.applicant._bo_hiring_contract_letter_values()
        self.assertEqual(values['company_name'], 'Otra Empresa SAS')
        self.assertEqual(values['company_vat'], '900111222')
        self.assertEqual(values['legal_rep_name'], 'César Pérez')

    def test_format_money_cop(self):
        self.assertEqual(
            self.applicant._bo_hiring_format_money_cop(4900000),
            '$ 4.900.000',
        )

    def test_fix_utf8_mojibake(self):
        broken = 'BogotÃ¡, Â¡Hola! continuaciÃ³n econÃ³mica diseÃ±ada bÃ¡sico'
        fixed = self.applicant._bo_hiring_fix_utf8_mojibake(broken)
        self.assertEqual(
            fixed,
            'Bogotá, ¡Hola! continuación económica diseñada básico',
        )
        self.assertEqual(
            self.applicant._bo_hiring_fix_utf8_mojibake('Bogotá'),
            'Bogotá',
        )

    def test_offer_html_uses_applicant_and_hides_benefits_without_package(self):
        self.env['bo.hiring.applicant.flex.wage'].create({
            'applicant_id': self.applicant.id,
            'description': 'Auxilio',
            'amount': 2100000,
        })
        html = self.applicant._bo_hiring_render_offer_html()
        self.assertIn('César', html)
        self.assertIn('Motion Graphics', html)
        self.assertIn('Distribución Salarial', html)
        self.assertIn('Salario Total', html)
        self.assertIn('o_bo_hiring_offer_signature', html)
        self.assertIn('Firma candidato', html)
        self.assertIn('$ 7.000.000', html)
        self.assertIn('Salario Fijo', html)
        self.assertIn('$ 4.900.000', html)
        self.assertIn('Auxilio', html)
        self.assertIn('$ 2.100.000', html)
        self.assertIn('continuación', html)
        self.assertIn('económica', html)
        self.assertIn('diseñada', html)
        self.assertNotIn('Salario básico', html)
        self.assertNotIn('bÃ¡sico', html)
        self.assertNotIn('continuaciÃ³n', html)
        self.assertNotIn('Beneficios adicionales', html)
        self.assertNotIn('Medio día libre de cumpleaños', html)

    def test_offer_html_hides_fixed_wage_when_equal_to_total(self):
        self.applicant.write({
            'bo_hiring_wage': 5000000,
            'bo_hiring_fix_wage_amount': 5000000,
        })
        html = self.applicant._bo_hiring_render_offer_html()
        self.assertIn('Salario Total', html)
        self.assertIn('$ 5.000.000', html)
        self.assertNotIn('Salario Fijo', html)

    def test_offer_html_lists_benefit_package_items(self):
        package = self.env['bo.hiring.benefit.package'].create({
            'name': 'Paquete estándar',
            'item_ids': [
                (0, 0, {'name': 'Medio día libre de cumpleaños'}),
                (0, 0, {
                    'name': 'Flexibilidad horaria',
                    'description': '7-5 | 8-6 | 9-7',
                }),
            ],
        })
        self.applicant.bo_hiring_benefit_package_id = package
        html = self.applicant._bo_hiring_render_offer_html()
        self.assertIn('Beneficios adicionales', html)
        self.assertIn('Medio día libre de cumpleaños', html)
        self.assertIn('Flexibilidad horaria', html)
        self.assertIn('7-5 | 8-6 | 9-7', html)

    def test_blank_sign_template_builds_destiny_letter_template(self):
        """Empty Sign template creates a Sign template from the Destiny letter."""
        if 'sign.template' not in self.env:
            self.skipTest('Sign module not available')
        fake_pdf = b'%PDF-1.4 fake offer letter'
        role = (
            self.env.ref('sign.sign_item_role_employee', raise_if_not_found=False)
            or self.env.ref('sign.sign_item_role_default')
        )
        signature_type = self.env.ref('sign.sign_item_type_signature')
        self.assertTrue(role and signature_type)

        with patch.object(
            type(self.applicant),
            '_bo_hiring_offer_pdf_content',
            return_value=fake_pdf,
        ):
            template = self.applicant._bo_hiring_create_offer_sign_template_from_letter()

        self.assertTrue(template)
        self.assertTrue(template.attachment_id)
        self.assertTrue(template.sign_item_ids)
        self.assertEqual(template.sign_item_ids[:1].responsible_id, role)

    def test_offer_sign_mail_template_exists_and_has_sign_link_placeholder(self):
        template = self.env.ref(
            'bo_hiring_automation.mail_template_applicant_offer_sign',
            raise_if_not_found=False,
        )
        self.assertTrue(template)
        self.assertEqual(template.model, 'hr.applicant')
        self.assertIn('_bo_hiring_offer_sign_url', template.body_html or '')
        self.assertNotIn('bo_hiring_offer_body', template.body_html or '')

    def test_offer_letter_uses_payment_day(self):
        self.applicant.bo_hiring_payment_day = '15'
        html = self.applicant._bo_hiring_render_offer_html()
        self.assertIn('días 15', html)
        self.assertNotIn('días 25', html)

    def test_contract_document_kind_follows_contract_type(self):
        ContractType = self.env['hr.contract.type']
        service = ContractType.create({'name': 'Prestación de servicios'})
        indefinite = ContractType.create({'name': 'Término indefinido'})
        self.applicant.write({
            'bo_hiring_contract_type_id': service.id,
            'availability': '2026-11-18',
            'bo_hiring_contract_end_date': '2026-11-30',
        })
        self.assertEqual(self.applicant._bo_hiring_contract_document_kind(), 'service')
        self.assertEqual(
            self.applicant._bo_hiring_contract_report_xmlid(),
            'bo_hiring_automation.action_report_bo_hiring_service_contract',
        )
        indefinite_doc = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )
        if indefinite_doc:
            service.bo_hiring_document_id = indefinite_doc
            self.assertEqual(self.applicant._bo_hiring_contract_document_kind(), 'indefinite')
            self.assertEqual(
                self.applicant._bo_hiring_contract_report_xmlid(),
                'bo_hiring_automation.action_report_bo_hiring_contract_letter',
            )
            service.bo_hiring_document_id = False
        self.applicant.bo_hiring_contract_type_id = indefinite
        self.assertEqual(self.applicant._bo_hiring_contract_document_kind(), 'indefinite')
        self.applicant.bo_hiring_contract_type_id = False
        self.assertEqual(self.applicant._bo_hiring_contract_document_kind(), 'indefinite')

    def test_available_documents_follow_contract_type(self):
        ContractType = self.env['hr.contract.type']
        codes = lambda contract_type: set(  # noqa: E731
            contract_type.bo_hiring_available_document_ids.mapped('code')
        )
        temporal = ContractType.create({'name': 'Temporal'})
        fixed = ContractType.create({'name': 'Término fijo'})
        indefinite = ContractType.create({'name': 'Término indefinido'})
        service = ContractType.create({'name': 'Prestación de servicios'})
        work = ContractType.create({'name': 'Obra o labor'})
        apprentice = ContractType.create({'name': 'Aprendiz SENA'})
        unknown = ContractType.create({'name': 'Otro tipo'})
        self.assertNotIn('indefinite', codes(temporal))
        self.assertNotIn('indefinite', codes(fixed))
        self.assertTrue(codes(temporal))
        self.assertEqual(codes(indefinite), {'indefinite'})
        self.assertEqual(codes(service), {'service'})
        self.assertEqual(codes(work), {'work_labor'})
        self.assertEqual(codes(apprentice), {'apprenticeship'})
        # Unrecognised types are not restricted.
        self.assertTrue({'indefinite', 'service'} <= codes(unknown))
        # The suggested template is always one of the possible ones.
        self.assertNotEqual(temporal._bo_hiring_suggested_document().code, 'indefinite')
        self.assertEqual(indefinite._bo_hiring_suggested_document().code, 'indefinite')
        # The applicant sees the same list.
        self.applicant.bo_hiring_contract_type_id = temporal
        self.assertEqual(
            self.applicant.bo_hiring_allowed_document_ids,
            temporal.bo_hiring_available_document_ids,
        )
        # An explicit configuration wins over the name.
        service_doc = self.env.ref('bo_hiring_automation.bo_hiring_document_service')
        temporal.bo_hiring_allowed_document_ids = service_doc
        self.assertEqual(temporal.bo_hiring_available_document_ids, service_doc)

    def test_assert_offer_ready_requires_fixed_end_date(self):
        ContractType = self.env['hr.contract.type']
        fixed = ContractType.create({'name': 'Término fijo'})
        with self.assertRaises(ValidationError):
            self.applicant.write({
                'bo_hiring_contract_type_id': fixed.id,
                'availability': '2026-06-01',
                'bo_hiring_payment_day': '25',
                'bo_hiring_contract_end_date': False,
            })
        with self.assertRaises(ValidationError):
            self.applicant.write({
                'bo_hiring_contract_type_id': fixed.id,
                'availability': '2026-06-01',
                'bo_hiring_payment_day': '25',
                'bo_hiring_contract_end_date': '2026-05-01',
            })
        self.applicant.write({
            'bo_hiring_contract_type_id': fixed.id,
            'availability': '2026-06-01',
            'bo_hiring_payment_day': '25',
            'bo_hiring_contract_end_date': '2026-12-01',
        })
        self.applicant._bo_hiring_assert_offer_ready()

    def test_service_contract_duration_is_months_and_days(self):
        ContractType = self.env['hr.contract.type']
        service = ContractType.create({'name': 'Prestación de servicios'})
        self.applicant.write({
            'bo_hiring_contract_type_id': service.id,
            'availability': '2026-11-18',
            'bo_hiring_contract_end_date': '2026-11-30',
            'bo_hiring_wage': 3800000,
        })
        extra = self.applicant._bo_hiring_service_contract_placeholders()
        self.assertEqual(extra['duration_label'], '0 meses y 12 días')
        self.assertEqual(extra['start_day'], '18')
        self.assertEqual(extra['end_day'], '30')
        self.assertEqual(extra['end_month'], 'noviembre')

    def test_apprentice_contract_type_uses_apprentice_letter(self):
        ContractType = self.env['hr.contract.type']
        apprentice = ContractType.create({'name': 'Aprendiz Etapa Productiva'})
        self.applicant.write({
            'bo_hiring_contract_type_id': apprentice.id,
            'availability': '2026-11-01',
            'bo_hiring_contract_end_date': '2027-01-01',
            'bo_hiring_contract_identification': '1023456789',
            'bo_hiring_contract_phone': '3005550199',
        })
        self.assertTrue(self.applicant.bo_hiring_is_apprenticeship)
        self.assertFalse(self.applicant.bo_hiring_needs_end_date)
        self.assertEqual(str(self.applicant.bo_hiring_contract_end_date), '2027-04-30')
        self.assertEqual(
            self.applicant._bo_hiring_contract_document_kind(),
            'apprenticeship',
        )
        self.assertEqual(
            self.applicant._bo_hiring_contract_report_xmlid(),
            'bo_hiring_automation.action_report_bo_hiring_apprentice_contract',
        )
        extra = self.applicant._bo_hiring_apprentice_contract_placeholders()
        self.assertEqual(extra['start_day'], '1')
        self.assertEqual(extra['start_month'], 'noviembre')
        self.assertEqual(extra['start_year'], '2026')
        self.assertEqual(extra['program_name'], 'Motion Graphics')
        self.assertIn('1023456789', extra['identification_label'])
        self.assertEqual(extra['phone_label'], '3005550199')
        self.assertEqual(extra['program_duration'], '6 meses (180 días)')
        self.assertEqual(extra['end_day'], '30')
        self.assertEqual(extra['end_month'], 'abril')
        self.assertEqual(extra['end_year'], '2027')
        indefinite_doc = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )
        if indefinite_doc:
            apprentice.bo_hiring_document_id = indefinite_doc
            self.assertEqual(
                self.applicant._bo_hiring_contract_document_kind(),
                'indefinite',
            )

    def test_manual_apprentice_template_sets_end_date_from_start(self):
        ContractType = self.env['hr.contract.type']
        apprentice_doc = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_apprentice',
            raise_if_not_found=False,
        )
        if not apprentice_doc:
            self.skipTest('Apprenticeship document is not installed')
        other = ContractType.create({'name': 'Término indefinido especial'})
        self.applicant.write({
            'bo_hiring_contract_type_id': other.id,
            'availability': '2026-11-01',
            'bo_hiring_contract_end_date': '2027-01-15',
        })
        self.assertEqual(str(self.applicant.bo_hiring_contract_end_date), '2027-01-15')
        other.bo_hiring_document_id = apprentice_doc
        self.assertTrue(self.applicant.bo_hiring_is_apprenticeship)
        self.assertEqual(str(self.applicant.bo_hiring_contract_end_date), '2027-04-30')

    def test_work_labor_contract_lists_fixed_and_flex_salary(self):
        ContractType = self.env['hr.contract.type']
        work = ContractType.create({'name': 'Obra o labor'})
        self.applicant.write({
            'bo_hiring_contract_type_id': work.id,
            'availability': '2026-11-01',
            'bo_hiring_contract_end_date': '2027-02-01',
            'bo_hiring_payment_day': '25',
            'bo_hiring_fix_wage_amount': 3000000,
            'bo_hiring_contract_partner': 'Nami',
            'bo_hiring_flex_wage_ids': [
                (0, 0, {'description': 'Auxilio de conectividad', 'amount': 200000}),
                (0, 0, {'description': 'Bonificación', 'amount': 150000}),
            ],
        })
        self.assertTrue(self.applicant.bo_hiring_needs_end_date)
        self.assertEqual(self.applicant._bo_hiring_contract_document_kind(), 'work_labor')
        self.assertEqual(
            self.applicant._bo_hiring_contract_report_xmlid(),
            'bo_hiring_automation.action_report_bo_hiring_work_labor_contract',
        )
        extra = self.applicant._bo_hiring_work_labor_placeholders()
        self.assertEqual(extra['start_label'], '1 de noviembre de 2026')
        self.assertEqual(extra['end_label'], '1 de febrero de 2027')
        self.assertEqual(extra['payment_day'], '25')
        self.assertEqual(extra['brand_name'], 'Nami')
        self.assertEqual(len(extra['salary_lines']), 3)
        self.assertEqual(extra['salary_lines'][0]['name'], 'Salario fijo')
        self.assertIn('3.000.000', extra['salary_lines'][0]['amount'])
        self.assertEqual(extra['salary_lines'][1]['name'], 'Auxilio de conectividad')
        self.assertIn('200.000', extra['salary_lines'][1]['amount'])
        self.assertEqual(extra['salary_lines'][2]['name'], 'Bonificación')
        indefinite_doc = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_indefinite',
            raise_if_not_found=False,
        )
        if indefinite_doc:
            work.bo_hiring_document_id = indefinite_doc
            self.assertEqual(
                self.applicant._bo_hiring_contract_document_kind(),
                'indefinite',
            )
            self.assertFalse(self.applicant.bo_hiring_needs_end_date)
        work_doc = self.env.ref(
            'bo_hiring_automation.bo_hiring_document_work_labor',
            raise_if_not_found=False,
        )
        if work_doc:
            other = ContractType.create({'name': 'Término indefinido especial'})
            other.bo_hiring_document_id = work_doc
            self.applicant.bo_hiring_contract_type_id = other
            self.assertEqual(
                self.applicant._bo_hiring_contract_document_kind(),
                'work_labor',
            )
            self.assertTrue(self.applicant.bo_hiring_needs_end_date)

# -*- coding: utf-8 -*-

import json

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestTendiscSurveyReport(TransactionCase):

    def _payload(self):
        return {
            'suitable': True,
            'reason': 'Ajuste parcial al perfil creativo.',
            'candidate': {
                'name': 'Stephania Hurtado',
                'identification': '1015445457',
                'process': 'Graphic Designer',
                'profile': 'Creativo',
                'age': 32,
                'date': '2026-11-17 08:21:44',
            },
            'summary': {
                'profile_evaluated': 'Creativo',
                'fit_percent': 69.62,
                'recommendation': 'recommended_with_suggestions',
                'predominant_trait': {
                    'name': 'Cumplimiento',
                    'description': 'Perfil analítico y detallista.',
                    'positives': 'Objetivos y detallistas.',
                    'negatives': 'Meticulosos.',
                },
                'highlighted_competencies': [
                    {'name': 'Liderazgo', 'score': 100},
                    {'name': 'Cooperación', 'score': 98},
                ],
                'risks': [
                    {'name': 'Ansiedad', 'score': 36},
                    {'name': 'Rumor', 'score': 28},
                ],
                'simulation': {
                    'level': 'Media',
                    'score': 51,
                    'description': 'Sinceridad media.',
                },
            },
            'personality': [
                {
                    'name': 'Dominancia',
                    'fit_percent': 86,
                    'expected_min': 50,
                    'expected_max': 70,
                    'score': 53,
                    'description': 'Mentalidad independiente.',
                },
            ],
            'competencies': [
                {
                    'name': 'Trabajo en Equipo',
                    'fit_percent': 63,
                    'description': 'Disposición a colaborar.',
                    'dimensions': [
                        {
                            'name': 'Cooperación',
                            'expected_min': 50,
                            'expected_max': 70,
                            'score': 61,
                        },
                    ],
                },
            ],
            'risk_details': [
                {
                    'name': 'Estabilidad Emocional',
                    'fit_percent': 91.4,
                    'description': 'Regulación emocional.',
                    'dimensions': [
                        {
                            'name': 'Ansiedad',
                            'expected_min': 10,
                            'expected_max': 40,
                            'score': 36,
                        },
                    ],
                },
            ],
            'descriptive': {
                'work_competencies': [
                    'Cumple acuerdos y asume responsabilidad.',
                ],
                'temperamental': [
                    'Prefiere trabajo individual en algunas situaciones.',
                ],
            },
            'interview_questions': [
                '¿Por qué considera poco relevante conocer las habilidades de su equipo?',
            ],
        }

    def test_render_tendisc_report_html_sections(self):
        job = self.env['hr.job'].create({'name': 'Graphic Designer'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Stephania Hurtado',
            'job_id': job.id,
            'bo_hiring_contract_identification': '1015445457',
        })
        html = str(applicant._bo_hiring_render_tendisc_report_html(self._payload()))
        self.assertIn('Informe Ten DISC', html)
        self.assertIn('Stephania Hurtado', html)
        self.assertIn('69.62', html)
        self.assertIn('Cumplimiento', html)
        self.assertIn('Dominancia', html)
        self.assertIn('Trabajo en Equipo', html)
        self.assertIn('Ansiedad', html)
        self.assertIn('Preguntas a profundizar', html)
        self.assertIn('interpretación IA', html)

    def test_tendisc_pdf_values_from_stored_json(self):
        job = self.env['hr.job'].create({'name': 'Graphic Designer'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Stephania Hurtado',
            'job_id': job.id,
            'bo_hiring_contract_identification': '1015445457',
            'bo_hiring_survey_report_json': json.dumps(self._payload()),
        })
        values = applicant._bo_hiring_tendisc_pdf_values()
        self.assertEqual(values['candidate']['name'], 'Stephania Hurtado')
        self.assertAlmostEqual(values['summary']['fit_percent'], 69.62)
        personality = values['personality'][0]
        self.assertEqual(personality['expected_left'], 50)
        self.assertEqual(personality['expected_width'], 20)
        self.assertEqual(personality['score_left'], 53)
        self.assertTrue(values['company'])
        html = self.env['ir.qweb']._render(
            'bo_hiring_automation.bo_hiring_tendisc_pdf_document',
            {
                'logo_data_uri': values.get('logo_data_uri') or '',
                'company_name': values.get('company_name') or '',
                'candidate': values.get('candidate') or {},
                'summary': values.get('summary') or {},
                'personality': values.get('personality') or [],
                'competencies': values.get('competencies') or [],
                'risk_details': values.get('risk_details') or [],
                'descriptive': values.get('descriptive') or {},
                'interview_questions': values.get('interview_questions') or [],
            },
        )
        html = str(html)
        self.assertIn('Informe Ten DISC', html)
        self.assertIn('Resultado gráfico — Personalidad', html)
        self.assertIn('Dominancia', html)

    def test_survey_user_input_link_preferred_for_answers(self):
        Survey = self.env['survey.survey']
        survey = Survey.create({'title': 'Ten DISC hiring survey'})
        question = self.env['survey.question'].create({
            'title': 'Prefiere liderar equipos',
            'survey_id': survey.id,
            'sequence': 1,
            'question_type': 'text_box',
        })
        job = self.env['hr.job'].create({
            'name': 'Graphic Designer',
            'bo_hiring_survey_id': survey.id,
        })
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Stephania Hurtado',
            'email_from': 'stephania@example.com',
            'job_id': job.id,
        })
        user_input = self.env['survey.user_input'].create({
            'survey_id': survey.id,
            'email': 'stephania@example.com',
            'state': 'done',
        })
        self.env['survey.user_input.line'].create({
            'user_input_id': user_input.id,
            'question_id': question.id,
            'answer_type': 'text_box',
            'value_text_box': 'Sí, me gusta coordinar y motivar al equipo.',
        })
        applicant.bo_hiring_survey_user_input_id = user_input.id
        found = applicant._bo_hiring_find_survey_user_input()
        self.assertEqual(found, user_input)
        payload = applicant._bo_hiring_survey_answer_payload(user_input)
        self.assertEqual(len(payload), 1)
        self.assertIn('coordinar', payload[0]['answer'])
        matched = user_input._bo_hiring_matching_applicants()
        self.assertIn(applicant, matched)

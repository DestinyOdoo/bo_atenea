# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.bo_hiring_automation.models.hiring_common import (
    match_hiring_workflow_stage,
)


@tagged('post_install', '-at_install', 'bo_hiring_automation')
class TestHiringWorkflowStage(TransactionCase):

    def test_match_stage_aliases(self):
        self.assertEqual(match_hiring_workflow_stage('Nuevo'), 'new')
        self.assertEqual(match_hiring_workflow_stage('Preselección'), 'preselection')
        self.assertEqual(match_hiring_workflow_stage('Selección'), 'selection')
        # Former "Informe de candidatos" stage is no longer a workflow key.
        self.assertEqual(
            match_hiring_workflow_stage('Informe de candidatos'),
            'unknown',
        )
        self.assertEqual(
            match_hiring_workflow_stage('Entrevista con Líderes'),
            'leader_interview',
        )
        self.assertEqual(
            match_hiring_workflow_stage('Entrevista con Líderes de áreas'),
            'leader_interview',
        )
        self.assertEqual(
            match_hiring_workflow_stage('Toma de decisiones'),
            'decision',
        )
        self.assertEqual(
            match_hiring_workflow_stage('Feedback a los candidatos no seleccionados'),
            'feedback_rejected',
        )
        self.assertEqual(match_hiring_workflow_stage('TenDISC'), 'tendisc')
        self.assertEqual(match_hiring_workflow_stage('DISC'), 'tendisc')
        self.assertEqual(match_hiring_workflow_stage('Oferta'), 'offer')
        self.assertEqual(match_hiring_workflow_stage('Contratación'), 'contract')
        self.assertEqual(match_hiring_workflow_stage('Hiring'), 'contract')
        self.assertEqual(match_hiring_workflow_stage('Onboarding'), 'onboarding')
        self.assertEqual(match_hiring_workflow_stage('Incorporación'), 'onboarding')
        # Compound names must not jump to onboarding when offer/contract is present.
        self.assertEqual(
            match_hiring_workflow_stage('Oferta - Onboarding'),
            'offer',
        )
        self.assertEqual(
            match_hiring_workflow_stage('Contratación / Onboarding'),
            'contract',
        )
        self.assertEqual(match_hiring_workflow_stage('Random stage'), 'unknown')

    def test_move_to_preselection_after_rank(self):
        Stage = self.env['hr.recruitment.stage']
        new_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'new'
        )[:1]
        if not new_stage:
            new_stage = Stage.create({'name': 'Nuevo', 'sequence': 1})
        pre_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'preselection'
        )[:1]
        if not pre_stage:
            pre_stage = Stage.create({'name': 'Preselección', 'sequence': 2})

        job = self.env['hr.job'].create({'name': 'Rank stage job'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Ranked Candidate',
            'job_id': job.id,
            'stage_id': new_stage.id,
            'bo_hiring_score': 88.0,
            'bo_hiring_recommendation': 'selected',
        })
        applicant._bo_hiring_move_to_preselection_after_rank()
        self.assertEqual(applicant.stage_id, pre_stage)

        # Do not move applicants already further in the funnel.
        offer_stage = Stage.create({'name': 'Oferta', 'sequence': 90})
        applicant.stage_id = offer_stage
        applicant._bo_hiring_move_to_preselection_after_rank()
        self.assertEqual(applicant.stage_id, offer_stage)

    def test_comparison_report_formats_dashed_lines(self):
        job = self.env['hr.job'].create({'name': 'Report format job'})
        first = self.env['hr.applicant'].create({
            'partner_name': 'Ana Pérez',
            'job_id': job.id,
            'bo_hiring_score': 90.0,
            'bo_hiring_recommendation': 'selected',
            'bo_hiring_rank_reason': 'Excelente ajuste técnico y cultural.',
        })
        second = self.env['hr.applicant'].create({
            'partner_name': 'Luis Gómez',
            'job_id': job.id,
            'bo_hiring_score': 75.0,
            'bo_hiring_recommendation': 'backup',
            'bo_hiring_rank_reason': 'Buena experiencia, menor overlap.',
        })
        html = job._bo_hiring_format_comparison_report_html(
            first | second,
            ai_html='<p>Resumen denso de ambos en un solo bloque.</p>',
        )
        self.assertIn('Informe de candidatos', html)
        self.assertIn('- <strong>Ana Pérez</strong> (90)', html)
        self.assertIn('- <strong>Luis Gómez</strong> (75)', html)
        self.assertIn('Excelente ajuste técnico y cultural.', html)
        self.assertIn('Resumen IA', html)

    def test_move_to_selection_when_selected(self):
        Stage = self.env['hr.recruitment.stage']
        pre_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'preselection'
        )[:1]
        if not pre_stage:
            pre_stage = Stage.create({'name': 'Preselección', 'sequence': 2})
        selection_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'selection'
        )[:1]
        if not selection_stage:
            selection_stage = Stage.create({'name': 'Selección', 'sequence': 3})

        job = self.env['hr.job'].create({'name': 'Selection stage job'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Selected Candidate',
            'job_id': job.id,
            'stage_id': pre_stage.id,
            'bo_hiring_selection_outcome': 'selected',
        })
        applicant._bo_hiring_move_to_selection()
        self.assertEqual(applicant.stage_id, selection_stage)

        # Backend write of Selection also moves the stage.
        applicant.stage_id = pre_stage
        applicant.write({'bo_hiring_selection_outcome': 'selected'})
        self.assertEqual(applicant.stage_id, selection_stage)

        # Do not move applicants already further in the funnel.
        offer_stage = Stage.create({'name': 'Oferta', 'sequence': 91})
        applicant.stage_id = offer_stage
        applicant._bo_hiring_move_to_selection()
        self.assertEqual(applicant.stage_id, offer_stage)

    def test_chosen_moves_to_tendisc_and_discards_others(self):
        Stage = self.env['hr.recruitment.stage']
        selection_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'selection'
        )[:1]
        if not selection_stage:
            selection_stage = Stage.create({'name': 'Selección', 'sequence': 3})
        tendisc_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'tendisc'
        )[:1]
        if not tendisc_stage:
            tendisc_stage = Stage.create({'name': 'TenDISC', 'sequence': 5})

        job = self.env['hr.job'].create({'name': 'Chosen stage job'})
        chosen = self.env['hr.applicant'].create({
            'partner_name': 'Chosen Candidate',
            'job_id': job.id,
            'stage_id': selection_stage.id,
        })
        other = self.env['hr.applicant'].create({
            'partner_name': 'Other Candidate',
            'job_id': job.id,
            'stage_id': selection_stage.id,
        })
        chosen.write({'bo_hiring_selection_outcome': 'chosen'})
        self.assertEqual(chosen.stage_id, tendisc_stage)
        self.assertNotEqual(
            match_hiring_workflow_stage(chosen.stage_id.name),
            'selection',
        )
        self.assertFalse(other.active)
        self.assertEqual(other.bo_hiring_selection_outcome, 'discarded')

    def test_move_to_leader_interview_after_schedule(self):
        Stage = self.env['hr.recruitment.stage']
        selection_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'selection'
        )[:1]
        if not selection_stage:
            selection_stage = Stage.create({'name': 'Selección', 'sequence': 3})
        leader_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'leader_interview'
        )[:1]
        if not leader_stage:
            leader_stage = Stage.create({
                'name': 'Entrevista con Líderes de áreas',
                'sequence': 4,
            })

        job = self.env['hr.job'].create({'name': 'Interview stage job'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Interview Candidate',
            'job_id': job.id,
            'stage_id': selection_stage.id,
        })
        applicant._bo_hiring_move_to_leader_interview()
        self.assertEqual(applicant.stage_id, leader_stage)

        # Only from Selección: Preselección must stay put.
        pre_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'preselection'
        )[:1]
        if not pre_stage:
            pre_stage = Stage.create({'name': 'Preselección', 'sequence': 2})
        applicant.stage_id = pre_stage
        applicant._bo_hiring_move_to_leader_interview()
        self.assertEqual(applicant.stage_id, pre_stage)

        offer_stage = Stage.create({'name': 'Oferta', 'sequence': 92})
        applicant.stage_id = offer_stage
        applicant._bo_hiring_move_to_leader_interview()
        self.assertEqual(applicant.stage_id, offer_stage)

    def test_move_to_offer_after_survey(self):
        Stage = self.env['hr.recruitment.stage']
        tendisc_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'tendisc'
        )[:1]
        if not tendisc_stage:
            tendisc_stage = Stage.create({'name': 'TenDISC', 'sequence': 5})
        offer_stage = Stage.search([]).filtered(
            lambda stage: match_hiring_workflow_stage(stage.name) == 'offer'
        )[:1]
        if not offer_stage:
            offer_stage = Stage.create({'name': 'Oferta', 'sequence': 6})

        job = self.env['hr.job'].create({'name': 'Survey offer stage job'})
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Survey Candidate',
            'job_id': job.id,
            'stage_id': tendisc_stage.id,
        })
        applicant._bo_hiring_move_to_offer()
        self.assertEqual(applicant.stage_id, offer_stage)

        # Do not move applicants already past offer.
        contract_stage = Stage.create({'name': 'Contratación', 'sequence': 93})
        applicant.stage_id = contract_stage
        applicant._bo_hiring_move_to_offer()
        self.assertEqual(applicant.stage_id, contract_stage)

    def test_close_job_after_contract_signed(self):
        job = self.env['hr.job'].create({'name': 'Signed contract job'})
        if 'state' in job._fields and hasattr(job, 'set_recruit'):
            job.set_recruit()
        publish_values = {}
        if 'website_published' in job._fields:
            publish_values['website_published'] = True
        if 'is_published' in job._fields:
            publish_values['is_published'] = True
        if publish_values:
            job.write(publish_values)

        job._bo_hiring_close_after_contract_signed()

        if 'website_published' in job._fields:
            self.assertFalse(job.website_published)
        if 'is_published' in job._fields:
            self.assertFalse(job.is_published)
        if 'state' in job._fields and hasattr(job, 'set_open'):
            self.assertEqual(job.state, 'open')

    def test_reorder_offer_contract_onboarding_sequences(self):
        Stage = self.env['hr.recruitment.stage']
        offer = Stage.create({'name': 'Oferta', 'sequence': 50})
        onboarding = Stage.create({'name': 'Onboarding', 'sequence': 51})
        contract = Stage.create({'name': 'Contratación', 'sequence': 52})

        Stage._bo_hiring_reorder_late_funnel_stages()

        offer.invalidate_recordset(['sequence'])
        contract.invalidate_recordset(['sequence'])
        onboarding.invalidate_recordset(['sequence'])
        self.assertLess(offer.sequence, contract.sequence)
        self.assertLess(contract.sequence, onboarding.sequence)

    def test_create_stage_auto_keeps_contract_before_onboarding(self):
        """Creating/moving late-funnel stages must keep Contratación before Onboarding."""
        Stage = self.env['hr.recruitment.stage']
        # Intentionally create Onboarding before Contratación with lower sequence.
        onboarding = Stage.create({'name': 'Onboarding QA', 'sequence': 10})
        contract = Stage.create({'name': 'Contratación QA', 'sequence': 11})
        offer = Stage.create({'name': 'Oferta QA', 'sequence': 12})

        offer.invalidate_recordset(['sequence'])
        contract.invalidate_recordset(['sequence'])
        onboarding.invalidate_recordset(['sequence'])
        self.assertLess(offer.sequence, contract.sequence)
        self.assertLess(contract.sequence, onboarding.sequence)

        # Dragging Onboarding before Contratación must be corrected on write.
        onboarding.write({'sequence': contract.sequence - 1})
        offer.invalidate_recordset(['sequence'])
        contract.invalidate_recordset(['sequence'])
        onboarding.invalidate_recordset(['sequence'])
        self.assertLess(offer.sequence, contract.sequence)
        self.assertLess(contract.sequence, onboarding.sequence)

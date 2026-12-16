# -*- coding: utf-8 -*-

from odoo import api, models

from .hiring_common import (
    HIRING_LATE_FUNNEL_STAGE_ORDER,
    match_hiring_workflow_stage,
)


class HrRecruitmentStage(models.Model):
    _inherit = 'hr.recruitment.stage'

    @api.model_create_multi
    def create(self, vals_list):
        stages = super().create(vals_list)
        if not self.env.context.get('bo_hiring_skip_stage_reorder'):
            self._bo_hiring_reorder_late_funnel_stages()
        return stages

    def write(self, vals):
        res = super().write(vals)
        if (
            not self.env.context.get('bo_hiring_skip_stage_reorder')
            and set(vals or {}) & {'name', 'sequence', 'job_ids'}
        ):
            self._bo_hiring_reorder_late_funnel_stages()
        return res

    @api.model
    def _bo_hiring_reorder_late_funnel_stages(self):
        """Force Oferta → Contratación → Onboarding by sequence.

        Keeps other stages that sat between them, pushing them just after
        Onboarding so the visible funnel order stays correct.
        """
        Stage = self.sudo().with_context(bo_hiring_skip_stage_reorder=True)
        buckets = {key: Stage.browse() for key in HIRING_LATE_FUNNEL_STAGE_ORDER}
        for stage in Stage.search([], order='sequence, id'):
            key = match_hiring_workflow_stage(stage.name or '')
            if key in buckets:
                buckets[key] |= stage

        block = Stage.browse()
        for key in HIRING_LATE_FUNNEL_STAGE_ORDER:
            block |= buckets[key]
        if len(block) < 2:
            return False

        sequences = block.mapped('sequence')
        min_seq = min(sequences)
        max_seq = max(sequences)
        others_between = Stage.search([
            ('id', 'not in', block.ids),
            ('sequence', '>=', min_seq),
            ('sequence', '<=', max_seq),
        ], order='sequence, id')

        ordered_block = Stage.browse()
        for key in HIRING_LATE_FUNNEL_STAGE_ORDER:
            ordered_block |= buckets[key].sorted(lambda stage: (stage.sequence, stage.id))

        expected_ids = ordered_block.ids + others_between.ids
        current_ids = Stage.search([
            ('id', 'in', (block | others_between).ids),
        ], order='sequence, id').ids
        # Require strict order: Oferta < Contratación < Onboarding (sequences).
        block_ok = all(
            ordered_block[i].sequence < ordered_block[i + 1].sequence
            for i in range(len(ordered_block) - 1)
        )
        if current_ids == expected_ids and block_ok:
            return False

        needed = len(ordered_block) + len(others_between)
        final_max = min_seq + needed - 1
        overflow = final_max - max_seq
        if overflow > 0:
            later = Stage.search([
                ('id', 'not in', (block | others_between).ids),
                ('sequence', '>', max_seq),
            ], order='sequence desc, id desc')
            for stage in later:
                stage.write({'sequence': stage.sequence + overflow})

        next_seq = min_seq
        for stage in ordered_block:
            if stage.sequence != next_seq:
                stage.write({'sequence': next_seq})
            next_seq += 1
        for stage in others_between:
            if stage.sequence != next_seq:
                stage.write({'sequence': next_seq})
            next_seq += 1
        return True

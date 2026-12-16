# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    brand_id = fields.Many2one(
        'res.partner.brand',
        string='Brand',
        domain="[('partner_id', '=', partner_id)]",
        ondelete='set null',
        index=True,
        help='Brand linked to the selected customer.',
    )
    leader_partner_id = fields.Many2one(
        'res.partner',
        string='Project Leader',
        ondelete='set null',
        index=True,
        help='Project leader contact (third party).',
    )

    @api.onchange('partner_id')
    def _onchange_partner_id_brand(self):
        if self.brand_id and self.brand_id.partner_id != self.partner_id:
            self.brand_id = False

    def write(self, vals):
        res = super().write(vals)
        if 'partner_id' in vals:
            to_clear = self.filtered(
                lambda project: project.brand_id
                and project.brand_id.partner_id != project.partner_id
            )
            if to_clear:
                super(ProjectProject, to_clear).write({'brand_id': False})
        return res

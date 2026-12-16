# -*- coding: utf-8 -*-

from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    jira_project_ids = fields.One2many(
        'bo.jira.project',
        'odoo_project_id',
        string='Jira Projects',
        help='One or more Jira projects can be linked to the same Odoo project.',
    )

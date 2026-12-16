# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoJiraProject(models.Model):
    _name = 'bo.jira.project'
    _description = 'Jira Project'
    _order = 'name'

    name = fields.Char(required=True, index=True)
    jira_key = fields.Char(
        string='Jira Key',
        required=True,
        index=True,
    )
    jira_id = fields.Char(
        string='Jira ID',
        required=True,
        index=True,
    )
    description = fields.Text()
    active = fields.Boolean(default=True)
    odoo_project_id = fields.Many2one(
        'project.project',
        string='Odoo Project',
        ondelete='set null',
        index=True,
        help='Several Jira projects can point to the same Odoo project.',
    )
    last_sync_date = fields.Datetime(
        string='Last Sync',
        readonly=True,
    )

    _sql_constraints = [
        (
            'jira_key_unique',
            'unique(jira_key)',
            'Jira project key must be unique.',
        ),
        (
            'jira_id_unique',
            'unique(jira_id)',
            'Jira project ID must be unique.',
        ),
    ]

    @api.model
    def _match_odoo_project(self, name):
        """Match an Odoo project by name (exact first, then unique partial)."""
        if not name:
            return self.env['project.project']
        name = name.strip()
        Project = self.env['project.project']
        project = Project.search([('name', '=ilike', name)], limit=2)
        if len(project) == 1:
            return project
        if len(project) > 1:
            return project[:1]
        partial = Project.search([('name', 'ilike', name)])
        if len(partial) == 1:
            return partial
        return Project

    def _link_odoo_project_by_name(self):
        """Link unlinked Jira projects to Odoo by matching name (or key)."""
        linked = self.env['bo.jira.project']
        for record in self.filtered(lambda p: not p.odoo_project_id):
            odoo_project = self._match_odoo_project(record.name)
            if not odoo_project and record.jira_key:
                odoo_project = self._match_odoo_project(record.jira_key)
            if odoo_project:
                record.odoo_project_id = odoo_project.id
                linked |= record
        return linked

    @api.model
    def sync_from_jira(self):
        from .bo_jira_api_client import BoJiraApiClient

        client = BoJiraApiClient(self.env)
        remote_projects = client.fetch_projects()
        now = fields.Datetime.now()
        created = updated = linked = 0

        for remote in remote_projects:
            jira_id = str(remote.get('id') or '')
            jira_key = remote.get('key') or ''
            name = remote.get('name') or jira_key
            description = remote.get('description') or ''
            if isinstance(description, dict):
                description = description.get('content') or str(description)

            vals = {
                'name': name,
                'jira_key': jira_key,
                'jira_id': jira_id,
                'description': description if isinstance(description, str) else '',
                'last_sync_date': now,
                'active': True,
            }
            record = self.search([('jira_id', '=', jira_id)], limit=1)
            if not record:
                record = self.search([('jira_key', '=', jira_key)], limit=1)

            # Only auto-link when there is no manual/existing Odoo link
            if not record or not record.odoo_project_id:
                odoo_project = self._match_odoo_project(name)
                if not odoo_project and jira_key:
                    odoo_project = self._match_odoo_project(jira_key)
                if odoo_project:
                    vals['odoo_project_id'] = odoo_project.id
                    linked += 1

            if record:
                record.write(vals)
                updated += 1
            else:
                record = self.create(vals)
                created += 1

        return {
            'created': created,
            'updated': updated,
            'linked': linked,
            'total': len(remote_projects),
        }

    def action_sync_from_jira(self):
        return self.env['bo.jira.project'].sync_from_jira()

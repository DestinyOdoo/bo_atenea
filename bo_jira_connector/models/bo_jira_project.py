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
        """Import Jira projects without reactivating or rewriting existing ones.

        - Existing archived projects in Odoo are left archived (never unarchived).
        - Existing projects are not updated.
        - Missing projects are created (active according to Jira archive status).
        """
        from .bo_jira_api_client import BoJiraApiClient

        client = BoJiraApiClient(self.env)
        remote_projects = client.fetch_projects()
        now = fields.Datetime.now()
        created = updated = linked = skipped = 0

        for remote in remote_projects:
            jira_id = str(remote.get('id') or '')
            jira_key = remote.get('key') or ''
            name = remote.get('name') or jira_key
            description = remote.get('description') or ''
            if isinstance(description, dict):
                description = description.get('content') or str(description)

            lifecycle = (
                remote.get('jira_lifecycle_status')
                or remote.get('status')
                or ''
            )
            if isinstance(lifecycle, dict):
                lifecycle = lifecycle.get('status') or ''
            is_archived = (
                str(lifecycle).lower() == 'archived'
                or remote.get('archived') is True
            )

            record = self.with_context(active_test=False).search(
                [('jira_id', '=', jira_id)], limit=1,
            ) if jira_id else self.browse()
            if not record and jira_key:
                record = self.with_context(active_test=False).search(
                    [('jira_key', '=', jira_key)], limit=1,
                )

            # Already in Odoo: do not unarchive and do not rewrite fields
            if record:
                skipped += 1
                continue

            vals = {
                'name': name,
                'jira_key': jira_key,
                'jira_id': jira_id,
                'description': description if isinstance(description, str) else '',
                'last_sync_date': now,
                'active': not is_archived,
            }
            odoo_project = self._match_odoo_project(name)
            if not odoo_project and jira_key:
                odoo_project = self._match_odoo_project(jira_key)
            if odoo_project:
                vals['odoo_project_id'] = odoo_project.id
                linked += 1

            self.create(vals)
            created += 1

        return {
            'created': created,
            'updated': updated,
            'linked': linked,
            'skipped': skipped,
            'total': len(remote_projects),
        }

    def action_sync_from_jira(self):
        return self.env['bo.jira.project'].sync_from_jira()

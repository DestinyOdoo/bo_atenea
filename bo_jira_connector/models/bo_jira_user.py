# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class BoJiraUser(models.Model):
    _name = 'bo.jira.user'
    _description = 'Jira User'
    _order = 'display_name'

    account_id = fields.Char(
        string='Jira Account ID',
        required=True,
        index=True,
    )
    display_name = fields.Char(required=True, index=True)
    email = fields.Char(index=True)
    active = fields.Boolean(default=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='Odoo Employee',
        ondelete='set null',
        index=True,
    )
    worklog_summary_id = fields.One2many(
        'bo.jira.worklog.summary',
        'jira_user_id',
        string='Worklog Summary',
    )
    last_sync_date = fields.Datetime(
        string='Last Sync',
        readonly=True,
    )

    _sql_constraints = [
        (
            'account_id_unique',
            'unique(account_id)',
            'Jira account ID must be unique.',
        ),
    ]

    @api.model
    def _normalize_email(self, email):
        return (email or '').strip().lower()

    @api.model
    def _match_employee(self, display_name, email):
        """Match Odoo employee mainly by email, then by name."""
        Employee = self.env['hr.employee']
        email_norm = self._normalize_email(email)

        if email_norm:
            email_domain = [('work_email', '=ilike', email_norm)]
            if 'private_email' in Employee._fields:
                email_domain = ['|'] + email_domain + [
                    ('private_email', '=ilike', email_norm),
                ]
            employee = Employee.search(email_domain, limit=1)
            if employee:
                return employee

            # Contact / user login with same email
            Partner = self.env['res.partner']
            partner = Partner.search([
                ('email', '=ilike', email_norm),
            ], limit=1)
            if partner:
                partner_domain = [('work_contact_id', '=', partner.id)]
                if 'address_home_id' in Employee._fields:
                    partner_domain = ['|'] + partner_domain + [
                        ('address_home_id', '=', partner.id),
                    ]
                employee = Employee.search(partner_domain, limit=1)
                if employee:
                    return employee
                if 'user_partner_id' in Employee._fields:
                    employee = Employee.search([
                        ('user_partner_id', '=', partner.id),
                    ], limit=1)
                    if employee:
                        return employee

            user = self.env['res.users'].search([
                ('login', '=ilike', email_norm),
            ], limit=1)
            if user:
                employee = Employee.search([
                    ('user_id', '=', user.id),
                ], limit=1)
                if employee:
                    return employee

        if display_name:
            name = display_name.strip()
            employee = Employee.search([
                ('name', '=ilike', name),
            ], limit=1)
            if employee:
                return employee
            employee = Employee.search([
                ('name', 'ilike', name),
            ], limit=1)
            if employee:
                return employee
        return Employee

    @api.model
    def _link_employee_on_record(self, record, employee):
        """Link jira user <-> employee both ways when possible."""
        if not record or not employee:
            return False
        vals = {}
        if not record.employee_id:
            vals['employee_id'] = employee.id
        if vals:
            record.write(vals)
        if (
            'jira_user_id' in employee._fields
            and not employee.jira_user_id
        ):
            employee.jira_user_id = record.id
        return True

    @api.model
    def _find_by_account_id(self, account_id):
        """Find by Jira account id, including inactive records."""
        if not account_id:
            return self.browse()
        return self.with_context(active_test=False).search(
            [('account_id', '=', account_id)],
            limit=1,
        )

    @api.model
    def sync_from_jira(self):
        from .bo_jira_api_client import BoJiraApiClient

        client = BoJiraApiClient(self.env)
        remote_users = client.fetch_users()
        now = fields.Datetime.now()
        created = updated = linked = 0

        # Prefetch existing users (incl. inactive) to avoid unique collisions
        existing_by_account = {
            user.account_id: user
            for user in self.with_context(active_test=False).search([])
            if user.account_id
        }

        for remote in remote_users:
            account_id = (remote.get('accountId') or '').strip()
            if not account_id:
                continue
            display_name = remote.get('displayName') or account_id
            email = client._extract_email_from_user_payload(remote)

            vals = {
                'display_name': display_name,
                'last_sync_date': now,
                'active': bool(remote.get('active', True)),
            }
            # Keep previous email if Jira returned empty (privacy)
            if email:
                vals['email'] = email

            record = existing_by_account.get(account_id)
            if not record:
                record = self._find_by_account_id(account_id)
            if record:
                record.write(vals)
                existing_by_account[account_id] = record
                updated += 1
            else:
                vals['account_id'] = account_id
                vals.setdefault('email', email or False)
                record = self.create(vals)
                existing_by_account[account_id] = record
                created += 1

            match_email = record.email or email
            if not record.employee_id:
                employee = self._match_employee(display_name, match_email)
                if employee and self._link_employee_on_record(record, employee):
                    linked += 1
            elif record.employee_id and not record.employee_id.jira_user_id:
                record.employee_id.jira_user_id = record.id

        # Second pass: link any remaining users that already had email stored
        linked += self.with_context(active_test=False).search([
            ('employee_id', '=', False),
        ])._auto_link_employees()

        return {
            'created': created,
            'updated': updated,
            'linked': linked,
            'total': len(remote_users),
        }

    def _auto_link_employees(self):
        linked = 0
        for record in self.filtered(lambda user: not user.employee_id):
            employee = self._match_employee(record.display_name, record.email)
            if employee and self._link_employee_on_record(record, employee):
                linked += 1
        return linked

    def action_auto_link_employees(self):
        records = self or self.search([('employee_id', '=', False)])
        linked = records._auto_link_employees()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Employees linked'),
                'message': _('%s Jira user(s) linked to Odoo employees.') % linked,
                'type': 'success',
                'sticky': False,
            },
        }

    @api.model
    def _get_or_create_from_jira_author(self, author):
        """Create/update Jira user from a worklog author payload and try email link."""
        from .bo_jira_api_client import BoJiraApiClient

        author = author or {}
        account_id = author.get('accountId')
        if not account_id:
            return self.browse()

        client = BoJiraApiClient(self.env)
        display_name = author.get('displayName') or account_id
        email = client._extract_email_from_user_payload(author)

        record = self._find_by_account_id(account_id)
        vals = {
            'display_name': display_name,
            'last_sync_date': fields.Datetime.now(),
            'active': True,
        }
        if email:
            vals['email'] = email

        if record:
            # Enrich missing email from Jira when needed
            if not record.email and not email:
                remote = client.fetch_user_by_account_id(account_id)
                email = client._extract_email_from_user_payload(remote)
                if email:
                    vals['email'] = email
                if remote.get('displayName'):
                    vals['display_name'] = remote['displayName']
            record.write(vals)
        else:
            if not email:
                remote = client.fetch_user_by_account_id(account_id)
                email = client._extract_email_from_user_payload(remote)
                if email:
                    vals['email'] = email
                if remote.get('displayName'):
                    vals['display_name'] = remote['displayName']
            vals['account_id'] = account_id
            record = self.create(vals)

        if not record.employee_id:
            employee = self._match_employee(
                record.display_name,
                record.email or email,
            )
            if employee:
                self._link_employee_on_record(record, employee)
        return record

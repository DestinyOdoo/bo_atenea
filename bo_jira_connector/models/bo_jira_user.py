# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from psycopg2 import IntegrityError

_logger = logging.getLogger(__name__)


class BoJiraUser(models.Model):
    _name = 'bo.jira.user'
    _description = 'Jira User'
    _order = 'display_name'
    _rec_name = 'display_name'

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
    def _normalize_account_id(self, account_id):
        return (account_id or '').strip()

    @api.model
    def _normalize_email(self, email):
        return (email or '').strip().lower()

    @api.constrains('email')
    def _check_email_unique(self):
        """Avoid logical duplicates when Jira returns the same person twice."""
        if self.env.context.get('skip_jira_user_email_unique'):
            return
        for record in self:
            email_norm = self._normalize_email(record.email)
            if not email_norm:
                continue
            duplicate = self.with_context(active_test=False).search([
                ('id', '!=', record.id),
                ('email', '=ilike', email_norm),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'A Jira user with email %(email)s already exists '
                    '(%(name)s / %(account)s).'
                ) % {
                    'email': email_norm,
                    'name': duplicate.display_name,
                    'account': duplicate.account_id,
                })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'account_id' in vals:
                vals['account_id'] = self._normalize_account_id(vals.get('account_id'))
            if vals.get('email'):
                vals['email'] = self._normalize_email(vals['email']) or False
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        if 'account_id' in vals:
            vals['account_id'] = self._normalize_account_id(vals.get('account_id'))
        if vals.get('email'):
            vals['email'] = self._normalize_email(vals['email']) or False
        return super().write(vals)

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
    def _employee_email(self, employee):
        """Best available email from an Odoo employee (SSO fallback)."""
        if not employee:
            return ''
        email = employee.work_email or getattr(employee, 'private_email', False) or ''
        if not email and employee.work_contact_id:
            email = employee.work_contact_id.email or ''
        if (
            not email
            and 'address_home_id' in employee._fields
            and employee.address_home_id
        ):
            email = employee.address_home_id.email or ''
        if (
            not email
            and 'partner_id' in employee._fields
            and employee.partner_id
        ):
            email = employee.partner_id.email or ''
        return self._normalize_email(email)

    @api.model
    def _link_employee_on_record(self, record, employee):
        """Link jira user <-> employee both ways when possible."""
        if not record or not employee:
            return False
        vals = {}
        if not record.employee_id:
            vals['employee_id'] = employee.id
        # SSO: Jira often hides emails — copy from employee when missing
        if not record.email:
            employee_email = self._employee_email(employee)
            if employee_email:
                vals['email'] = employee_email
        if vals:
            record.with_context(skip_jira_user_email_unique=True).write(vals)
        if (
            'jira_user_id' in employee._fields
            and not employee.jira_user_id
        ):
            employee.jira_user_id = record.id
        return True

    def _fill_missing_email_from_odoo(self):
        """Fill empty emails from linked employee or name match in Odoo."""
        filled = 0
        for record in self.filtered(lambda user: not user.email):
            email = ''
            if record.employee_id:
                email = self._employee_email(record.employee_id)
            if not email:
                employee = self._match_employee(record.display_name, False)
                if employee:
                    email = self._employee_email(employee)
                    if not record.employee_id:
                        self._link_employee_on_record(record, employee)
            if email:
                record.with_context(skip_jira_user_email_unique=True).write({
                    'email': email,
                })
                filled += 1
        return filled

    @api.model
    def _find_by_account_id(self, account_id):
        """Find by Jira account id, including inactive records."""
        account_id = self._normalize_account_id(account_id)
        if not account_id:
            return self.browse()
        return self.with_context(active_test=False).search(
            [('account_id', '=', account_id)],
            limit=1,
            order='id asc',
        )

    @api.model
    def _find_by_email(self, email):
        """Find existing Jira user by normalized email (incl. inactive)."""
        email_norm = self._normalize_email(email)
        if not email_norm:
            return self.browse()
        return self.with_context(active_test=False).search(
            [('email', '=ilike', email_norm)],
            limit=1,
            order='id asc',
        )

    @api.model
    def _find_existing_user(self, account_id, email=None):
        """Resolve an existing user by account_id first, then by email."""
        record = self._find_by_account_id(account_id)
        if record:
            return record
        return self._find_by_email(email)

    @api.model
    def _pick_keeper(self, records):
        """Prefer linked employee, then active, then oldest id."""
        if not records:
            return self.browse()
        ordered = records.sorted(
            key=lambda r: (
                0 if r.employee_id else 1,
                0 if r.active else 1,
                r.id,
            ),
        )
        return ordered[:1]

    def _reassign_relations_to(self, keeper):
        """Move employee links and worklog data from self onto keeper."""
        if not keeper or not self:
            return
        Employee = self.env['hr.employee']
        Summary = self.env['bo.jira.worklog.summary']
        Line = self.env['bo.jira.worklog.line']

        employees = Employee.with_context(active_test=False).search([
            ('jira_user_id', 'in', self.ids),
        ])
        if employees:
            employees.write({'jira_user_id': keeper.id})

        if not keeper.employee_id:
            donor = self.filtered('employee_id')[:1]
            if donor:
                keeper.employee_id = donor.employee_id

        keeper_summary = Summary.search(
            [('jira_user_id', '=', keeper.id)],
            limit=1,
        )
        donor_summaries = Summary.search([
            ('jira_user_id', 'in', self.ids),
        ])
        for summary in donor_summaries:
            if not keeper_summary:
                summary.jira_user_id = keeper.id
                keeper_summary = summary
                continue
            for line in summary.line_ids:
                existing = Line.search([
                    ('summary_id', '=', keeper_summary.id),
                    ('year', '=', line.year),
                    ('month', '=', line.month),
                    ('jira_project_id', '=', line.jira_project_id.id),
                ], limit=1)
                if existing:
                    existing.hours = max(existing.hours or 0.0, line.hours or 0.0)
                    line.unlink()
                else:
                    line.summary_id = keeper_summary.id
            summary.unlink()

    @api.model
    def _merge_duplicate_group(self, duplicates):
        """Keep one record and remove the rest after reassigning relations."""
        if len(duplicates) < 2:
            return 0
        keeper = self._pick_keeper(duplicates)
        to_remove = duplicates - keeper
        to_remove._reassign_relations_to(keeper)
        # Enrich keeper with best available data
        vals = {}
        if not keeper.email:
            donor = to_remove.filtered('email')[:1]
            if donor:
                vals['email'] = donor.email
        if not keeper.employee_id:
            donor = to_remove.filtered('employee_id')[:1]
            if donor:
                vals['employee_id'] = donor.employee_id.id
        if vals:
            keeper.with_context(skip_jira_user_email_unique=True).write(vals)
        _logger.info(
            'Merged %s duplicate Jira user(s) into %s (%s)',
            len(to_remove),
            keeper.display_name,
            keeper.account_id,
        )
        to_remove.unlink()
        return len(to_remove)

    @api.model
    def _deduplicate_existing_users(self):
        """Merge duplicates by account_id and by email. Returns merged count."""
        merged = 0
        all_users = self.with_context(active_test=False).search([], order='id asc')

        by_account = {}
        for user in all_users:
            key = self._normalize_account_id(user.account_id)
            if not key:
                continue
            by_account.setdefault(key, self.browse())
            by_account[key] |= user
        for group in by_account.values():
            merged += self._merge_duplicate_group(group)

        all_users = self.with_context(active_test=False).search([], order='id asc')
        by_email = {}
        for user in all_users:
            key = self._normalize_email(user.email)
            if not key:
                continue
            by_email.setdefault(key, self.browse())
            by_email[key] |= user
        for group in by_email.values():
            merged += self._merge_duplicate_group(group)

        return merged

    @api.model
    def _create_or_update_from_jira(self, account_id, vals, email=None):
        """Create or update without duplicating by account_id or email."""
        account_id = self._normalize_account_id(account_id)
        if not account_id:
            return self.browse(), False

        email_norm = self._normalize_email(email or vals.get('email'))
        record = self._find_existing_user(account_id, email_norm)
        write_vals = dict(vals)
        write_vals.pop('account_id', None)

        if record:
            # Prefer keeping the canonical Jira account id from the payload
            if record.account_id != account_id:
                conflict = self._find_by_account_id(account_id)
                if conflict and conflict != record:
                    # Same person resolved by email but another row owns account_id
                    self._merge_duplicate_group(record | conflict)
                    record = (
                        self._find_by_account_id(account_id)
                        or self._find_by_email(email_norm)
                    )
                else:
                    write_vals['account_id'] = account_id
            if email_norm and not write_vals.get('email'):
                write_vals['email'] = email_norm
            if record:
                record.with_context(skip_jira_user_email_unique=True).write(
                    write_vals,
                )
            return record, False

        create_vals = dict(write_vals)
        create_vals['account_id'] = account_id
        if email_norm:
            create_vals['email'] = email_norm
        try:
            with self.env.cr.savepoint():
                record = self.create(create_vals)
            return record, True
        except (IntegrityError, ValidationError):
            record = self._find_existing_user(account_id, email_norm)
            if record:
                record.with_context(skip_jira_user_email_unique=True).write(
                    write_vals,
                )
                return record, False
            raise

    @api.model
    def sync_from_jira(self):
        """Import Jira users without rewriting existing ones.

        - Existing users (active or archived) are left unchanged.
        - Missing users are created and optionally linked to employees.
        """
        from .bo_jira_api_client import BoJiraApiClient

        merged = self._deduplicate_existing_users()
        client = BoJiraApiClient(self.env)
        remote_users = client.fetch_users()
        now = fields.Datetime.now()
        created = updated = linked = skipped = 0

        for remote in remote_users:
            account_id = self._normalize_account_id(remote.get('accountId'))
            if not account_id:
                continue
            display_name = remote.get('displayName') or account_id
            email = client._extract_email_from_user_payload(remote)
            email_norm = self._normalize_email(email)

            existing = self._find_existing_user(account_id, email_norm)
            if existing:
                skipped += 1
                continue

            create_vals = {
                'account_id': account_id,
                'display_name': display_name,
                'last_sync_date': now,
                'active': bool(remote.get('active', True)),
            }
            if email_norm:
                create_vals['email'] = email_norm

            try:
                with self.env.cr.savepoint():
                    record = self.create(create_vals)
            except (IntegrityError, ValidationError):
                # Concurrent create / unique email: leave existing untouched
                skipped += 1
                continue

            created += 1
            match_email = record.email or email_norm
            if not record.employee_id:
                employee = self._match_employee(display_name, match_email)
                if employee and self._link_employee_on_record(record, employee):
                    linked += 1
            if not record.email:
                record._fill_missing_email_from_odoo()

        return {
            'created': created,
            'updated': updated,
            'linked': linked,
            'skipped': skipped,
            'merged': merged,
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
        account_id = self._normalize_account_id(author.get('accountId'))
        if not account_id:
            return self.browse()

        client = BoJiraApiClient(self.env)
        display_name = author.get('displayName') or account_id
        email = client._extract_email_from_user_payload(author)

        vals = {
            'display_name': display_name,
            'last_sync_date': fields.Datetime.now(),
            'active': True,
        }
        if email:
            vals['email'] = email

        record = self._find_existing_user(account_id, email)
        if record:
            # Enrich missing email from Jira when needed
            if not record.email and not email:
                remote = client.fetch_user_by_account_id(account_id)
                email = client._extract_email_from_user_payload(remote)
                if email:
                    vals['email'] = email
                if remote.get('displayName'):
                    vals['display_name'] = remote['displayName']
            record, _created = self._create_or_update_from_jira(
                account_id, vals, email=email or record.email,
            )
        else:
            if not email:
                remote = client.fetch_user_by_account_id(account_id)
                email = client._extract_email_from_user_payload(remote)
                if email:
                    vals['email'] = email
                if remote.get('displayName'):
                    vals['display_name'] = remote['displayName']
            record, _created = self._create_or_update_from_jira(
                account_id, vals, email=email,
            )

        if record and not record.employee_id:
            employee = self._match_employee(
                record.display_name,
                record.email or email,
            )
            if employee:
                self._link_employee_on_record(record, employee)
        return record

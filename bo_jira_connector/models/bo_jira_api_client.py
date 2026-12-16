# -*- coding: utf-8 -*-

import base64
import json
import logging
from datetime import date
from urllib.parse import urljoin

import requests

from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class BoJiraApiClient:
    """Jira Cloud REST API v3 client (email + API token)."""

    def __init__(self, env):
        self.env = env
        params = env['ir.config_parameter'].sudo()
        self.base_url = self._normalize_base_url(
            params.get_param('bo_jira_connector.jira_url') or '',
        )
        self.email = (params.get_param('bo_jira_connector.jira_email') or '').strip()
        self.api_token = (params.get_param('bo_jira_connector.jira_api_token') or '').strip()
        self.timeout = int(params.get_param('bo_jira_connector.api_timeout', '60'))

    @staticmethod
    def _normalize_base_url(url):
        """Normalize Jira Cloud base URL (scheme, no UI paths, no trailing slash)."""
        url = (url or '').strip().rstrip('/')
        if not url:
            return ''
        if not url.startswith(('http://', 'https://')):
            url = 'https://%s' % url
        # Strip accidental console / software paths pasted from the browser
        lowered = url.lower()
        for marker in (
            '/jira/software',
            '/jira/your-work',
            '/secure',
            '/login',
            '/browse',
        ):
            idx = lowered.find(marker)
            if idx > 0:
                url = url[:idx]
                lowered = url.lower()
                break
        return url.rstrip('/')

    def is_configured(self):
        return bool(self.base_url and self.email and self.api_token)

    def _headers(self):
        token = base64.b64encode(
            f'{self.email}:{self.api_token}'.encode()
        ).decode()
        return {
            'Authorization': f'Basic {token}',
            'Accept': 'application/json',
            'Content-Type': 'application/json',
        }

    def _url(self, path):
        if not path.startswith('/'):
            path = '/' + path
        return urljoin(self.base_url + '/', path.lstrip('/'))

    def _log_request(self, endpoint, status_code, request_summary, response_summary, error=None):
        self.env['bo.jira.api.log'].sudo().create({
            'endpoint': endpoint,
            'http_status': status_code,
            'request_summary': (request_summary or '')[:5000],
            'response_summary': (response_summary or '')[:5000],
            'error_message': error,
        })

    def _parse_response_body(self, response):
        body_text = response.text or ''
        if not body_text:
            return {}, body_text
        try:
            return response.json(), body_text
        except ValueError:
            return None, body_text

    def _request(self, method, path, endpoint_key, params=None, json_body=None):
        if not self.is_configured():
            raise UserError(_(
                'Jira connection is not configured. '
                'Set URL, email and API token in Settings.'
            ))
        url = self._url(path)
        try:
            response = requests.request(
                method,
                url,
                headers=self._headers(),
                params=params,
                json=json_body,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            self._log_request(endpoint_key, 0, f'{method} {url}', '', str(exc))
            raise UserError(_('Jira connection error: %s') % exc) from exc

        data, body_text = self._parse_response_body(response)
        if not response.ok:
            self._log_request(
                endpoint_key,
                response.status_code,
                f'{method} {url}',
                body_text,
                error=(body_text or '')[:500],
            )
            raise UserError(_(
                'Jira API error (%(status)s): %(msg)s',
            ) % {'status': response.status_code, 'msg': (body_text or '')[:500]})

        if data is None:
            self._log_request(
                endpoint_key,
                response.status_code,
                f'{method} {url}',
                body_text,
                error='Invalid JSON response from Jira',
            )
            raise UserError(_(
                'Jira returned a non-JSON response for %(path)s. '
                'Check the Jira URL (use https://your-site.atlassian.net only) '
                'and API logs.'
            ) % {'path': path})

        self._log_request(endpoint_key, response.status_code, f'{method} {url}', body_text)
        return data

    def _request_soft(self, method, path, endpoint_key, params=None, json_body=None):
        """Like _request but returns None on HTTP/API errors (e.g. email privacy)."""
        if not self.is_configured():
            return None
        url = self._url(path)
        try:
            response = requests.request(
                method,
                url,
                headers=self._headers(),
                params=params,
                json=json_body,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            self._log_request(endpoint_key, 0, f'{method} {url}', '', str(exc))
            return None

        data, body_text = self._parse_response_body(response)
        self._log_request(
            endpoint_key,
            response.status_code,
            f'{method} {url}',
            body_text,
            error=None if response.ok else (body_text or '')[:500],
        )
        if not response.ok or data is None:
            return None
        return data

    def test_connection(self):
        data = self._request('GET', '/rest/api/3/myself', 'connection_test')
        return data.get('displayName') or data.get('emailAddress') or _('Connected')

    @staticmethod
    def _extract_project_values(data):
        """Normalize project payloads (page bean or plain list)."""
        if data is None:
            return []
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            values = data.get('values') or data.get('projects') or []
            if isinstance(values, list):
                return [row for row in values if isinstance(row, dict)]
        return []

    def _fetch_projects_page(self, start_at, max_results, status=None, soft=False, expand=None):
        params = {
            'startAt': start_at,
            'maxResults': max_results,
        }
        if expand:
            params['expand'] = expand
        if status:
            params['status'] = status
        request_fn = self._request_soft if soft else self._request
        return request_fn(
            'GET',
            '/rest/api/3/project/search',
            'projects',
            params=params,
        )

    def _collect_projects_search(self, status=None, soft=False, expand=None):
        """Paginate project/search for one status (or default live list)."""
        projects = []
        start_at = 0
        max_results = 50
        while True:
            data = self._fetch_projects_page(
                start_at,
                max_results,
                status=status,
                soft=soft,
                expand=expand,
            )
            if data is None:
                break
            values = self._extract_project_values(data)
            for project in values:
                if status:
                    project['jira_lifecycle_status'] = status
                else:
                    is_archived = bool(project.get('archived'))
                    project['jira_lifecycle_status'] = (
                        'archived' if is_archived else 'live'
                    )
                projects.append(project)
            # Plain list responses are not paginated
            if isinstance(data, list):
                break
            if data.get('isLast') or not values:
                break
            start_at += len(values)
        return projects

    def _collect_projects_simple(self):
        """Fallback: GET /rest/api/3/project (all visible projects)."""
        data = self._request_soft('GET', '/rest/api/3/project', 'projects')
        projects = []
        for project in self._extract_project_values(data):
            is_archived = bool(project.get('archived'))
            project['jira_lifecycle_status'] = (
                'archived' if is_archived else 'live'
            )
            projects.append(project)
        return projects

    def fetch_projects(self):
        """Fetch live projects and archived when available.

        Strategy:
        1) project/search without status (classic)
        2) GET /project fallback if search is empty
        3) status=live soft retry
        4) status=archived soft (Premium archive)
        """
        projects = []
        seen_ids = set()

        def _extend(batch):
            for project in batch:
                project_id = str(project.get('id') or '')
                key = project_id or (project.get('key') or '')
                if key and key in seen_ids:
                    continue
                if key:
                    seen_ids.add(key)
                projects.append(project)

        _extend(self._collect_projects_search(status=None, soft=False))

        if not projects:
            _logger.warning(
                'Jira project/search returned no projects; trying GET /project fallback.',
            )
            _extend(self._collect_projects_simple())

        if not projects:
            _extend(self._collect_projects_search(status='live', soft=True))

        _extend(self._collect_projects_search(status='archived', soft=True))

        return projects

    def _extract_email_from_user_payload(self, user):
        """Normalize email from Jira user payloads (several field names)."""
        if not user or not isinstance(user, dict):
            return ''
        for key in ('emailAddress', 'email', 'email_address'):
            value = user.get(key)
            if value and isinstance(value, str) and '@' in value:
                return value.strip()
        # SSO / privacy: displayName sometimes is the corporate email
        display_name = user.get('displayName')
        if (
            isinstance(display_name, str)
            and '@' in display_name
            and ' ' not in display_name.strip()
        ):
            return display_name.strip()
        return ''

    def fetch_user_emails_by_account_ids(self, account_ids):
        """Try to resolve emails for accountIds (bulk + single fallback).

        With SSO, profile emailAddress is often hidden. Prefer:
        1) /user/email/bulk  2) /user/email  3) /user (if visibility allows)
        Failures are ignored (privacy / permissions).
        """
        emails = {}
        ids = [aid for aid in account_ids if aid]
        if not ids:
            return emails

        # Bulk endpoint: GET /rest/api/3/user/email/bulk?accountId=a&accountId=b
        chunk_size = 50
        for index in range(0, len(ids), chunk_size):
            chunk = ids[index:index + chunk_size]
            # requests encodes list values as repeated query params
            data = self._request_soft(
                'GET',
                '/rest/api/3/user/email/bulk',
                'user_email_bulk',
                params={'accountId': chunk},
            )
            if not data:
                continue
            # Response may be a list or {"users": [...]}
            rows = data if isinstance(data, list) else (
                data.get('users') or data.get('values') or []
            )
            for row in rows:
                if not isinstance(row, dict):
                    continue
                account_id = row.get('accountId')
                email = self._extract_email_from_user_payload(row)
                if account_id and email:
                    emails[account_id] = email

        missing = [aid for aid in ids if aid not in emails]
        for account_id in missing:
            data = self._request_soft(
                'GET',
                '/rest/api/3/user/email',
                'user_email',
                params={'accountId': account_id},
            )
            email = self._extract_email_from_user_payload(data or {})
            if email:
                emails[account_id] = email
                continue
            # Standard get user (emailAddress only if profile visibility allows)
            data = self._request_soft(
                'GET',
                '/rest/api/3/user',
                'user_get',
                params={'accountId': account_id, 'expand': 'groups'},
            )
            email = self._extract_email_from_user_payload(data or {})
            if email:
                emails[account_id] = email
        return emails

    def enrich_users_with_emails(self, users):
        """Fill missing emailAddress on user dicts in-place; return users."""
        missing_ids = []
        for user in users:
            email = self._extract_email_from_user_payload(user)
            if email:
                user['emailAddress'] = email
            else:
                account_id = user.get('accountId')
                if account_id:
                    missing_ids.append(account_id)
        if missing_ids:
            resolved = self.fetch_user_emails_by_account_ids(missing_ids)
            for user in users:
                account_id = user.get('accountId')
                if account_id and resolved.get(account_id):
                    user['emailAddress'] = resolved[account_id]

        # SSO fallback: resolve from Odoo employees/users/partners by name
        still_missing = [
            user for user in users
            if not self._extract_email_from_user_payload(user)
        ]
        if still_missing:
            self._enrich_emails_from_odoo(still_missing)
        return users

    def _enrich_emails_from_odoo(self, users):
        """Fill emails from Odoo HR/users when Jira SSO hides addresses."""
        Employee = self.env['hr.employee'].sudo()
        Users = self.env['res.users'].sudo()
        Partner = self.env['res.partner'].sudo()

        for user in users:
            if self._extract_email_from_user_payload(user):
                continue
            display_name = (user.get('displayName') or '').strip()
            if not display_name:
                continue

            email = ''
            employee = Employee.search([('name', '=ilike', display_name)], limit=1)
            if not employee:
                employee = Employee.search([('name', 'ilike', display_name)], limit=1)
            if employee:
                email = (
                    employee.work_email
                    or getattr(employee, 'private_email', False)
                    or (
                        employee.work_contact_id.email
                        if employee.work_contact_id else False
                    )
                    or (
                        employee.address_home_id.email
                        if 'address_home_id' in employee._fields
                        and employee.address_home_id else False
                    )
                    or ''
                )

            if not email:
                odoo_user = Users.search([
                    ('name', '=ilike', display_name),
                    ('share', '=', False),
                ], limit=1)
                if odoo_user:
                    email = odoo_user.login if '@' in (odoo_user.login or '') else (
                        odoo_user.email or ''
                    )

            if not email:
                partner = Partner.search([
                    ('name', '=ilike', display_name),
                    ('email', '!=', False),
                ], limit=1)
                if partner:
                    email = partner.email or ''

            if email and '@' in email:
                user['emailAddress'] = email.strip()
                user['email_source'] = 'odoo'

    @staticmethod
    def _extract_user_list(data):
        if data is None:
            return []
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            values = data.get('values') or data.get('users') or []
            if isinstance(values, list):
                return [row for row in values if isinstance(row, dict)]
        return []

    def fetch_users(self):
        users = {}

        def _add_users(rows):
            for user in rows:
                account_id = user.get('accountId')
                if account_id and account_id not in users:
                    users[account_id] = user

        # 1) Letter/digit query search (covers most active users)
        for letter in 'abcdefghijklmnopqrstuvwxyz0123456789':
            start_at = 0
            while True:
                data = self._request_soft(
                    'GET',
                    '/rest/api/3/user/search',
                    'users',
                    params={
                        'query': letter,
                        'startAt': start_at,
                        'maxResults': 50,
                    },
                )
                rows = self._extract_user_list(data)
                if not rows:
                    break
                _add_users(rows)
                if len(rows) < 50:
                    break
                start_at += len(rows)

        # 2) Paginated users/search as extra coverage
        start_at = 0
        while True:
            data = self._request_soft(
                'GET',
                '/rest/api/3/users/search',
                'users_search_all',
                params={'startAt': start_at, 'maxResults': 50},
            )
            rows = self._extract_user_list(data)
            if not rows:
                break
            _add_users(rows)
            if len(rows) < 50:
                break
            start_at += len(rows)

        # 3) Fallback: users assignable to known projects
        if not users:
            _logger.warning(
                'Jira user search returned no users; trying assignable-user fallback.',
            )
            project_keys = []
            for project in self.fetch_projects()[:30]:
                key = project.get('key')
                if key:
                    project_keys.append(key)
            for project_key in project_keys:
                start_at = 0
                while True:
                    data = self._request_soft(
                        'GET',
                        '/rest/api/3/user/assignable/search',
                        'users',
                        params={
                            'project': project_key,
                            'startAt': start_at,
                            'maxResults': 50,
                        },
                    )
                    rows = self._extract_user_list(data)
                    if not rows:
                        break
                    _add_users(rows)
                    if len(rows) < 50:
                        break
                    start_at += len(rows)

        return self.enrich_users_with_emails(list(users.values()))

    def fetch_user_by_account_id(self, account_id):
        """Fetch one user and try to resolve email."""
        if not account_id:
            return {}
        data = self._request_soft(
            'GET',
            '/rest/api/3/user',
            'user_get',
            params={'accountId': account_id},
        ) or {}
        if not data:
            data = {'accountId': account_id}
        self.enrich_users_with_emails([data])
        return data

    def fetch_worklogs_for_period(self, year, month):
        """Return ({(account_id, project_key): hours}, {account_id: author_dict})."""
        start = date(year, month, 1)
        if month == 12:
            end = date(year + 1, 1, 1)
        else:
            end = date(year, month + 1, 1)
        from datetime import timedelta
        end_inclusive = end - timedelta(days=1)

        jql = (
            'worklogDate >= "%(start)s" AND worklogDate <= "%(end)s"'
            % {
                'start': start.isoformat(),
                'end': end_inclusive.isoformat(),
            }
        )
        aggregated = {}
        authors = {}
        max_results = 100
        next_page_token = None
        while True:
            json_body = {
                'jql': jql,
                'fields': ['project'],
                'maxResults': max_results,
            }
            if next_page_token:
                json_body['nextPageToken'] = next_page_token
            search_data = self._request(
                'POST',
                '/rest/api/3/search/jql',
                'worklog_search',
                json_body=json_body,
            )
            issues = search_data.get('issues') or []
            for issue in issues:
                issue_key = issue.get('key')
                project_key = (
                    issue.get('fields', {}).get('project') or {}
                ).get('key')
                if not issue_key or not project_key:
                    continue
                worklog_data = self._request(
                    'GET',
                    f'/rest/api/3/issue/{issue_key}/worklog',
                    'worklog_issue',
                )
                for entry in worklog_data.get('worklogs') or []:
                    started = entry.get('started', '')[:10]
                    if not started:
                        continue
                    try:
                        entry_date = date.fromisoformat(started)
                    except ValueError:
                        continue
                    if entry_date < start or entry_date >= end:
                        continue
                    author = entry.get('author') or {}
                    account_id = author.get('accountId')
                    if not account_id:
                        continue
                    # Keep richest author payload for later email/name sync
                    previous = authors.get(account_id) or {}
                    if self._extract_email_from_user_payload(author) or not previous:
                        authors[account_id] = author
                    elif author.get('displayName') and not previous.get('displayName'):
                        authors[account_id] = author
                    seconds = entry.get('timeSpentSeconds') or 0
                    key = (account_id, project_key)
                    aggregated[key] = aggregated.get(key, 0.0) + seconds / 3600.0

            next_page_token = search_data.get('nextPageToken')
            if not next_page_token:
                break
        return aggregated, authors

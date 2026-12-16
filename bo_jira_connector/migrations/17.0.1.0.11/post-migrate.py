# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Normalize identifiers and merge duplicate Jira users."""
    cr.execute("""
        UPDATE bo_jira_user
           SET account_id = BTRIM(account_id)
         WHERE account_id IS NOT NULL
           AND account_id <> BTRIM(account_id)
    """)
    cr.execute("""
        UPDATE bo_jira_user
           SET email = LOWER(BTRIM(email))
         WHERE email IS NOT NULL
           AND email <> ''
           AND email <> LOWER(BTRIM(email))
    """)

    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    env['bo.jira.user']._deduplicate_existing_users()

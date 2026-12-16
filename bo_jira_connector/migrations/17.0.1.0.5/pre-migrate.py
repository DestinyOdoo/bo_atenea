# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Copy legacy project.jira_project_id into bo.jira.project.odoo_project_id."""
    cr.execute("""
        SELECT column_name
          FROM information_schema.columns
         WHERE table_name = 'project_project'
           AND column_name = 'jira_project_id'
    """)
    if not cr.fetchone():
        return
    cr.execute("""
        UPDATE bo_jira_project AS jp
           SET odoo_project_id = pp.id
          FROM project_project AS pp
         WHERE pp.jira_project_id = jp.id
           AND (jp.odoo_project_id IS NULL OR jp.odoo_project_id = pp.id)
    """)

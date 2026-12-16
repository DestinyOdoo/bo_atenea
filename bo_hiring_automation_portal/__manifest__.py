# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Hiring Request Portal',
    'summary': 'Portal form for portal users to request a new hire.',
    'description': """
Lets portal users in the Hiring Request Portal group, and listed on a
recruitment event, submit and edit hiring requests. The request is an
hr.novelty; an hr.employee record is optional.
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Human Resources',
    'version': '17.0.1.0.30',
    'license': 'OPL-1',
    'depends': [
        'portal',
        'website',
        'hr',
        'hr_novelty',
        'hr_recruitment',
        'hr_curriculum_vitae',
        'recruitment_reason',
        'bo_hiring_automation',
    ],
    'data': [
        'security/bo_hiring_portal_security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/hr_novelty_event_views.xml',
        'views/portal_templates.xml',
        'views/website_menu.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'bo_hiring_automation_portal/static/src/js/hiring_feedback_form.js',
        ],
    },
    'application': False,
    'installable': True,
}

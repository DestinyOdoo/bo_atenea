# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Hiring Automation',
    'summary': 'AI assistants on top of Odoo 17 recruitment, survey and sign.',
    'description': """
BackOffice Hiring Automation
============================
Keeps the hiring process on the standard Odoo 17 and Destiny modules
(recruitment, survey, sign, novelties) and adds AI only where the
definition asks for it:

- Rank applicants against the job profile (CV text comes from Odoo)
- Draft the job publication and share it on LinkedIn
- Mandatory survey before the offer, with an AI report of the answers
- Ethical review of the rejection feedback before it is sent
- Offer text prepared for an Odoo Sign template
- Configurable onboarding pack sent by the consultant's list
- Manual Colombia background-check checklist (no public Procuraduría API)
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Human Resources',
    'version': '17.0.1.0.118',
    'license': 'OPL-1',
    'depends': [
        'bo_ai_base',
        'hr',
        'hr_recruitment',
        'hr_contract',
        'hr_contract_extended',
        'hr_contract_salary',
        'calendar',
        'hr_recruitment_skills',
        'hr_recruitment_extended',
        'hr_novelty',
        'hr_destiny',
        'partner_destiny',
        'survey',
        'sign',
        'mail',
        'website',
        'base_address_extended',
    ],
    'data': [
        'security/bo_hiring_automation_security.xml',
        'security/ir.model.access.csv',
        'data/bo_hiring_contract_document_data.xml',
        'data/bo_hiring_automation_agents.xml',
        'data/bo_hiring_profile_check_update.xml',
        'data/bo_hiring_job_publication_update.xml',
        'data/bo_hiring_survey_report_update.xml',
        'data/bo_hiring_candidate_report_update.xml',
        'data/bo_hiring_rejection_tone.xml',
        'data/bo_hiring_feedback_draft_update.xml',
        'data/bo_hiring_chosen_feedback_agent.xml',
        'data/mail_template_data.xml',
        'data/bo_hiring_contract_mail_update.xml',
        'data/bo_hiring_offer_mail_update.xml',
        'data/bo_hiring_interview_mail_update.xml',
        'data/bo_hiring_mail_templates_es_update.xml',
        'data/bo_hiring_interview_mail_force.xml',
        'data/bo_hiring_interview_cron.xml',
        'views/hiring_onboarding_document_views.xml',
        'views/bo_hiring_onboarding_package_views.xml',
        'views/bo_hiring_project_type_views.xml',
        'views/bo_hiring_benefit_package_views.xml',
        'views/hr_job_views.xml',
        'views/hr_contract_type_views.xml',
        'views/hr_applicant_views.xml',
        'views/bo_hiring_interview_wizard_views.xml',
        'views/bo_hiring_send_contract_wizard_views.xml',
        'views/bo_hiring_send_onboarding_wizard_views.xml',
        'views/bo_hiring_prepare_offer_wizard_views.xml',
        'views/bo_hiring_offer_letter_templates.xml',
        'views/bo_hiring_tendisc_report_templates.xml',
        'views/bo_hiring_tendisc_pdf_templates.xml',
        'views/bo_hiring_contract_letter_templates.xml',
        'views/bo_hiring_service_contract_templates.xml',
        'views/bo_hiring_apprentice_contract_templates.xml',
        'views/bo_hiring_work_labor_contract_templates.xml',
        'views/bo_hiring_contract_templates.xml',
        'views/hr_novelty_views.xml',
        'views/hr_employee_views.xml',
        'views/res_company_views.xml',
        'views/res_config_settings_views.xml',
        'views/bo_hiring_automation_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'bo_hiring_automation/static/src/js/sign_signature_flush_left.js',
        ],
        'web.assets_frontend': [
            'bo_hiring_automation/static/src/js/hiring_contract_form.js',
            'bo_hiring_automation/static/src/js/sign_signature_flush_left.js',
        ],
        'sign.assets_public_sign': [
            'bo_hiring_automation/static/src/js/sign_signature_flush_left.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'application': False,
    'installable': True,
}

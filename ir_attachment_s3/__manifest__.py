{
    "name": """S3 Attachment Storage""",
    "version": "17.0",
    "summary": """Upload attachments on Amazon S3""",
    "category": "Tools",
    "images": [],
    "application": False,
    "author": "IT-Projects LLC, Ildar Nasyrov, Destiny",
    "depends": [
        'base_setup',
        'hr',
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "views/res_partner_view.xml",
    ],
    "qweb": [
    ],
    "demo": [
    ],

    "post_load": None,
    "pre_init_hook": None,
    "post_init_hook": None,

    "auto_install": False,
    "installable": True,
    'license': 'OPL-1',
}

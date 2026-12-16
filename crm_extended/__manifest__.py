# -*- coding: utf-8 -*-
{
    "name": "CRM Extended",
    "version": "17.0.1.0.0",
    "category": "Sales/CRM",
    "summary": "Permite archivar etapas CRM para ocultarlas del pipeline",
    "description": """
        Agrega el campo active en crm.stage y lo muestra en el formulario
        para poder ocultar etapas del embudo sin eliminarlas.
    """,
    "author": "Destiny",
    "website": "https://destiny.co/",
    "license": "OPL-1",
    "depends": ["crm"],
    "data": [
        "views/crm_stage_views.xml",
    ],
    "installable": True,
    "application": False,
}

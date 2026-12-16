# -*- coding: utf-8 -*-
{
    "name": "Exportación reporte de novedades",
    "version": "17.0.1.0.3",
    "category": "Human Resources",
    "summary": "Exportar novedades a Excel con historial de archivos generados",
    "description": """
        Genera reportes de novedades en Excel filtrados por mes y año,
        con columnas dinámicas de auxilios del contrato activo.
    """,
    "author": "Destiny",
    "website": "https://destiny.co/",
    "license": "OPL-1",
    "depends": [
        "base",
        "hr",
        "hr_novelty",
        "hr_destiny",
        "mail",
    ],
    "data": [
        "data/ir_sequence_data.xml",
        "security/security_rule.xml",
        "security/ir.model.access.csv",
        "views/hr_novelty_export_views.xml",
        "views/menu_views.xml",
    ],
    "external_dependencies": {
        "python": ["xlsxwriter"],
    },
    "installable": True,
    "application": False,
}

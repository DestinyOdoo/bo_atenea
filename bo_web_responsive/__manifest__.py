# -*- coding: utf-8 -*-
{
    "name": "BO Web Responsive - Chatter Position",
    "summary": "Permite elegir la posición del chatter (abajo o lateral) desde el perfil del usuario.",
    "version": "17.0.1.0.0",
    "author": "Destiny",
    "website": "https://destiny.co/",
    "category": "Extra Tools",
    "license": "OPL-1",
    "depends": [
        "web",
        "mail",
    ],
    "data": [
        "views/res_users_views.xml",
        "views/webclient_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "bo_web_responsive/static/src/js/chatter_position.esm.js",
            "bo_web_responsive/static/src/scss/form_controller.scss",
            "bo_web_responsive/static/src/scss/form_renderer.scss",
            "bo_web_responsive/static/src/scss/form_statusbar.scss",
        ],
    },
    "installable": True,
    "application": False,
}

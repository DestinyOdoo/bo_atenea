# -*- coding: utf-8 -*-
{
    "name": "Website Sale City Filter",
    "summary": "Use city_id in ecommerce checkout filtered by state.",
    "version": "17.0.1.0.0",
    "category": "Website",
    "author": "Destiny",
    "license": "OPL-1",
    "depends": [
        "website_sale",
        "hr_destiny",
    ],
    "data": [
        "views/templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_sale_city_filter/static/src/js/checkout_city_id.js",
        ],
    },
    "installable": True,
    "application": False,
}

# -*- coding: utf-8 -*-

from odoo import api, models

from odoo.addons.bo_supplier_automation.hooks import fix_partner_city_translate


def _fix_partner_city_translate(cr):
    fix_partner_city_translate(cr)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def _setup_fields(self):
        super()._setup_fields()
        self._bo_sa_restore_city_as_base()

    @api.model
    def _setup_complete(self):
        super()._setup_complete()
        self._bo_sa_restore_city_as_base()

    def _register_hook(self):
        super()._register_hook()
        self._bo_sa_restore_city_as_base()

    @api.model
    def _bo_sa_restore_city_as_base(self):
        city = self._fields.get('city')
        if city is not None and city.translate:
            city.translate = False

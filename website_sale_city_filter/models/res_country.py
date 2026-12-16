# -*- coding: utf-8 -*-

from odoo import models


class ResCountry(models.Model):
    _inherit = "res.country"

    def get_website_sale_cities(self, mode="billing", state_id=False):
        """Return checkout cities filtered by country, state and shipping rules."""
        self.ensure_one()

        domain = [("country_id", "=", self.id)]
        if state_id:
            domain.append(("state_id", "=", int(state_id)))
        cities = self.env["res.city"].sudo().search(domain, order="name")

        if mode != "shipping":
            return cities

        delivery_carriers = self.env["delivery.carrier"].sudo().search([
            ("website_published", "=", True),
            "|",
            ("country_ids", "in", self.id),
            ("country_ids", "=", False),
        ])

        allowed_states = self.env["res.country.state"]
        for carrier in delivery_carriers:
            # Keep behavior aligned with state filtering logic: if carrier is broad,
            # use all country states.
            if not carrier.country_ids or not carrier.state_ids:
                allowed_states = self.state_ids
                break
            allowed_states |= carrier.state_ids

        if not allowed_states:
            return cities

        return cities.filtered(lambda c: not c.state_id or c.state_id in allowed_states)

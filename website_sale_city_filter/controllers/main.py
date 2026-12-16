# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale
from werkzeug.exceptions import Forbidden


class WebsiteSaleCityFilter(WebsiteSale):
    _inherit = "website.sale"

    @staticmethod
    def _set_city_name_from_city_id(values):
        """Fill plain city name using selected city_id."""
        if not values:
            return
        city_id = values.get("city_id")
        if not city_id:
            return
        try:
            city = request.env["res.city"].sudo().browse(int(city_id))
        except (TypeError, ValueError):
            return
        if city.exists():
            values["city"] = city.name

    @staticmethod
    def _set_city_id_from_city_name(values):
        """Derive city_id from city name when city_id is missing."""
        if not values:
            return
        if values.get("city_id"):
            return
        city_name = values.get("city")
        if not city_name:
            return
        try:
            state_id = values.get("state_id") or False
            if state_id:
                state_id = int(state_id)
        except (TypeError, ValueError):
            state_id = False

        domain = [("name", "=", city_name.strip())]
        if state_id:
            domain.append(("state_id", "=", state_id))

        city = request.env["res.city"].sudo().search(domain, limit=1)
        if city:
            values["city_id"] = city.id

    def _get_country_related_render_values(self, kw, render_values):
        """Add cities for checkout and keep them filtered by country/state."""
        res = super()._get_country_related_render_values(kw, render_values)
        checkout = render_values.get("checkout")
        # In some Odoo versions `checkout` can be a dict or a `res.partner` record.
        if isinstance(checkout, dict):
            state_id = checkout.get("state_id")
        else:
            state = getattr(checkout, "state_id", False)
            state_id = state.id if state else False
        country = res.get("country")
        if country:
            res["cities"] = country.get_website_sale_cities(
                mode=render_values["mode"][1],
                state_id=state_id,
            )
        else:
            res["cities"] = request.env["res.city"]
        return res

    def _get_mandatory_billing_fields(self, country_id=False):
        return super()._get_mandatory_billing_fields(country_id=country_id)

    def _get_mandatory_shipping_fields(self, country_id=False):
        return super()._get_mandatory_shipping_fields(country_id=country_id)

    def checkout_form_validate(self, mode, all_form_values, data):
        """
        Fill city text and skip VAT/NIT validation in checkout.
        """
        # Ensure city text is available before base validation runs.
        self._set_city_name_from_city_id(all_form_values)
        self._set_city_name_from_city_id(data)

        # Temporarily remove VAT so base checkout validation does not run check_vat.
        vat_form = all_form_values.pop("vat", None) if all_form_values else None
        vat_data = data.pop("vat", None) if data else None

        error, error_message = super().checkout_form_validate(mode, all_form_values, data)

        # Restore VAT values so they can still be saved on partner.
        if vat_form is not None and all_form_values is not None:
            all_form_values["vat"] = vat_form
        if vat_data is not None and data is not None:
            data["vat"] = vat_data

        # Keep city text synchronized after base validation as well.
        self._set_city_name_from_city_id(all_form_values)
        self._set_city_name_from_city_id(data)

        # Extra safety: remove any residual VAT/NIT validation errors/messages.
        if "vat" in error:
            error.pop("vat", None)
            error_message = [
                msg for msg in error_message
                if "vat" not in str(msg).lower()
                and "nif" not in str(msg).lower()
                and "tax" not in str(msg).lower()
                and "nit" not in str(msg).lower()
            ]

        return error, error_message

    @http.route(
        ["/shop/city_infos/<model('res.country'):country>"],
        type="json",
        auth="public",
        methods=["POST"],
        website=True,
    )
    def city_infos(self, country, state_id=None, mode="billing", **kwargs):
        """JSON endpoint to dynamically fetch cities by country/state."""
        cities = country.get_website_sale_cities(mode=mode, state_id=state_id)
        return {
            "cities": [
                {"id": c.id, "name": c.name, "state_id": c.state_id.id}
                for c in cities
            ]
        }

    def _checkout_form_save(self, mode, checkout, all_values):
        """
        Save partner data from checkout without VAT/NIT blocking validation.
        """
        Partner = request.env["res.partner"].with_context(no_vat_validation=True)
        # Ensure city_id is properly set before saving.
        # Some website_sale flows may still rely on `city` text, so we
        # reconstruct `city_id` from `city` + `state_id` when needed.
        try:
            values = checkout or {}
            all_vals = all_values or {}

            city_id_candidate = values.get("city_id") or all_vals.get("city_id")
            city_name_candidate = values.get("city") or all_vals.get("city")
            state_id_candidate = values.get("state_id") or all_vals.get("state_id")

            # Normalize candidates (strings -> ints when possible)
            try:
                city_id_candidate_int = int(city_id_candidate) if city_id_candidate else False
            except (TypeError, ValueError):
                city_id_candidate_int = False

            try:
                state_id_candidate_int = int(state_id_candidate) if state_id_candidate else False
            except (TypeError, ValueError):
                state_id_candidate_int = False

            if city_id_candidate_int:
                city = request.env["res.city"].sudo().browse(city_id_candidate_int)
                if city.exists():
                    values["city_id"] = city.id
                    values["city"] = city.name
            elif city_name_candidate:
                domain = [("name", "=", city_name_candidate.strip())]
                if state_id_candidate_int:
                    domain.append(("state_id", "=", state_id_candidate_int))
                city = request.env["res.city"].sudo().search(domain, limit=1)
                if city:
                    values["city_id"] = city.id
                    values["city"] = city.name

            # Persist into checkout dict used by create/write
            if checkout is not None:
                checkout.update(values)
        except Exception:
            # Do not block checkout save due to city_id resolution.
            pass
        if mode[0] == "new":
            partner_id = Partner.sudo().with_context(tracking_disable=True).create(checkout).id
        elif mode[0] == "edit":
            partner_id = int(all_values.get("partner_id", 0))
            if partner_id:
                order = request.website.sale_get_order()
                shippings = Partner.sudo().search([("id", "child_of", order.partner_id.commercial_partner_id.ids)])
                if partner_id not in shippings.mapped("id") and partner_id != order.partner_id.id:
                    return Forbidden()
                Partner.browse(partner_id).sudo().write(checkout)
        return partner_id

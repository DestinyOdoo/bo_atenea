import json
import os

from odoo import http, _
from odoo.http import request
from odoo.osv import expression
from odoo.modules.module import get_module_resource


class BoApiGatewayController(http.Controller):
    """Public JSON endpoints protected by API key + secret."""

    def _get_request_data(self):
        try:
            if request.httprequest.data:
                return json.loads(request.httprequest.data.decode("utf-8"))
        except Exception:
            return {}
        return {}

    def _partner_document_type(self, partner):
        """Return identification type label; field names vary by localization."""
        idt = getattr(partner, "l10n_latam_identification_type_id", False)
        if not idt:
            return ""
        for attr in ("l10n_co_document_code", "short_name", "name"):
            val = getattr(idt, attr, None)
            if val:
                return str(val)
        return ""

    def _authenticate(self, required_level="read"):
        headers = request.httprequest.headers
        api_key_val = headers.get("X-API-Key") or headers.get("Api-Key")
        api_secret_val = headers.get("X-API-Secret") or headers.get("Api-Secret")
        if not api_key_val or not api_secret_val:
            return None, {"error": "missing_api_credentials"}, 401

        ApiKey = request.env["bo.api.key"].sudo()
        key = ApiKey.search(
            [("api_key", "=", api_key_val), ("api_secret", "=", api_secret_val), ("active", "=", True)],
            limit=1,
        )
        if not key:
            return None, {"error": "invalid_api_credentials"}, 401

        if required_level == "write" and key.access_level != "write":
            return None, {"error": "insufficient_access_level"}, 403

        # Optional IP restriction
        if key.allowed_ips:
            allowed = {ip.strip() for ip in key.allowed_ips.split(",") if ip.strip()}
            remote_ip = request.httprequest.remote_addr
            if allowed and remote_ip not in allowed:
                return None, {"error": "ip_not_allowed"}, 403

        return key, None, 200

    def _log_and_response(self, api_key, method, endpoint, payload, result, status):
        """Log the call and return the payload dict.

        Routes use type='json': Odoo wraps the return value in JSON-RPC as 'result'.
        Returning werkzeug Response here would serialize as a string; always return dict.
        """
        Log = request.env["bo.api.request.log"].sudo()
        Log.create(
            {
                "api_key_id": api_key.id if api_key else False,
                "company_id": api_key.company_id.id if api_key else request.env.company.id,
                "method": method,
                "endpoint": endpoint,
                "status_code": status,
                "success": 200 <= status < 300,
                "error_message": result.get("error") if isinstance(result, dict) else None,
                "request_payload": json.dumps(payload or {}),
                "response_payload": json.dumps(result or {}),
            }
        )
        return result

    # -----------------------
    # Swagger/OpenAPI spec
    # -----------------------

    @http.route("/bo_api/docs/swagger", type="http", auth="public", csrf=False, methods=["GET"])
    def bo_api_swagger_spec(self, **kwargs):
        """Serve the OpenAPI/Swagger YAML file so it can be downloaded/viewed."""
        path = get_module_resource("bo_api_gateway", "swagger_bo_api_gateway.yaml")
        if not path or not os.path.exists(path):
            return request.make_response(
                "Swagger file not found.",
                headers=[("Content-Type", "text/plain; charset=utf-8")],
                status=404,
            )
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        return request.make_response(
            content,
            headers=[("Content-Type", "application/yaml; charset=utf-8")],
        )

    # -----------------------
    # Customer endpoints
    # -----------------------

    @http.route("/bo_api/customer/get", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_customer_get(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="read")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/customer/get", payload, error, status)

        email = payload.get("email")
        vat = payload.get("vat") or payload.get("document_number")
        phone = payload.get("phone")

        if email:
            email = email.strip().lower()
        if vat:
            vat = str(vat).strip()
        if phone:
            phone = str(phone).strip()

        # Partners can be shared across companies (company_id = False). Include both.
        domain = [("company_id", "in", [api_key.company_id.id, False])]
        if payload.get("email"):
            domain.append(("email", "ilike", email))
        if payload.get("vat") or payload.get("document_number"):
            domain.append(("vat", "=", vat))
        if payload.get("phone"):
            domain.append(("phone", "=", phone))
        if len(domain) == 1:
            result = {"error": "missing_filters"}
            return self._log_and_response(api_key, "POST", "/bo_api/customer/get", payload, result, 400)

        partner = (
            request.env["res.partner"]
            .sudo()
            .search(domain, limit=1)
        )
        if not partner:
            result = {"error": "customer_not_found"}
            return self._log_and_response(api_key, "POST", "/bo_api/customer/get", payload, result, 404)

        country = partner.country_id.name or ""
        state = partner.state_id.name or ""
        city = partner.city or ""

        result = {
            "id": partner.id,
            "name": partner.name,
            "document_type": self._partner_document_type(partner),
            "document_number": partner.vat,
            "email": partner.email,
            "phone": partner.phone,
            "street": partner.street,
            "country": country,
            "state": state,
            "city": city,
        }
        return self._log_and_response(api_key, "POST", "/bo_api/customer/get", payload, result, 200)

    @http.route("/bo_api/customer/create", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_customer_create(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="write")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/customer/create", payload, error, status)

        Partner = request.env["res.partner"].sudo()

        email = payload.get("email")
        vat = payload.get("document_number")
        phone = payload.get("phone")

        if email:
            email = email.strip().lower()
        if vat:
            vat = str(vat).strip()
        if phone:
            phone = str(phone).strip()

        conditions = []
        if email:
            conditions.append(("email", "ilike", email))
        if vat:
            conditions.append(("vat", "=", vat))
        if phone:
            conditions.append(("phone", "=", phone))

        domain_company = [("company_id", "in", [api_key.company_id.id, False])]
        existing = False
        if conditions:
            domain_match = expression.OR([[c] for c in conditions])
            existing = Partner.search(expression.AND([domain_company, domain_match]), limit=1)

        if existing:
            result = {
                "error": "customer_already_exists",
                "partner_id": existing.id,
            }
            return self._log_and_response(api_key, "POST", "/bo_api/customer/create", payload, result, 409)

        vals = {
            "name": payload.get("name"),
            "company_type": "person",
            "email": email,
            "phone": phone,
            "street": payload.get("street"),
            "city": payload.get("city"),
            "zip": payload.get("zip"),
            "company_id": api_key.company_id.id,
        }
        if vat:
            vals["vat"] = vat

        partner = Partner.create(vals)
        result = {"partner_id": partner.id}
        return self._log_and_response(api_key, "POST", "/bo_api/customer/create", payload, result, 201)

    # -----------------------
    # Product and price list
    # -----------------------

    @http.route("/bo_api/products", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_products(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="read")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/products", payload, error, status)

        Product = request.env["product.product"].sudo().with_company(api_key.company_id)
        products = Product.search([("sale_ok", "=", True)])
        result = []
        for p in products:
            price = p.list_price
            result.append(
                {
                    "id": p.id,
                    "name": p.display_name,
                    "uom": p.uom_id.name,
                    "default_code": p.default_code,
                    "list_price": price,
                    "currency": p.currency_id.name,
                }
            )
        return self._log_and_response(api_key, "POST", "/bo_api/products", payload, {"products": result}, 200)

    @http.route("/bo_api/pricelists", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_pricelists(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="read")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/pricelists", payload, error, status)

        Pricelist = request.env["product.pricelist"].sudo().with_company(api_key.company_id)
        pricelists = Pricelist.search([])
        data = []
        for pl in pricelists:
            items = []
            for item in pl.item_ids:
                if not item.product_id:
                    continue
                items.append(
                    {
                        "product_id": item.product_id.id,
                        "product_name": item.product_id.display_name,
                        "min_quantity": item.min_quantity,
                        "fixed_price": item.fixed_price,
                    }
                )
            data.append(
                {
                    "id": pl.id,
                    "name": pl.name,
                    "currency": pl.currency_id.name,
                    "items": items,
                }
            )
        return self._log_and_response(api_key, "POST", "/bo_api/pricelists", payload, {"pricelists": data}, 200)

    # -----------------------
    # Quotations
    # -----------------------

    @http.route("/bo_api/quotations", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_quotations(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="read")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/quotations", payload, error, status)

        SaleOrder = request.env["sale.order"].sudo().with_company(api_key.company_id)
        domain = [("state", "in", ["draft", "sent"])]
        if payload.get("partner_id"):
            domain.append(("partner_id", "=", payload["partner_id"]))
        orders = SaleOrder.search(domain, limit=payload.get("limit") or 80)
        data = []
        for so in orders:
            data.append(
                {
                    "id": so.id,
                    "name": so.name,
                    "partner_id": so.partner_id.id,
                    "partner_name": so.partner_id.name,
                    "amount_total": so.amount_total,
                    "currency": so.currency_id.name,
                    "state": so.state,
                }
            )
        return self._log_and_response(api_key, "POST", "/bo_api/quotations", payload, {"quotations": data}, 200)

    @http.route("/bo_api/quotation/send", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_quotation_send(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="write")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/quotation/send", payload, error, status)

        quotation_id = payload.get("quotation_id")
        if not quotation_id:
            result = {"error": "missing_quotation_id"}
            return self._log_and_response(api_key, "POST", "/bo_api/quotation/send", payload, result, 400)

        SaleOrder = request.env["sale.order"].sudo().with_company(api_key.company_id)
        so = SaleOrder.search(
            [("id", "=", quotation_id), ("company_id", "=", api_key.company_id.id)], limit=1
        )
        if not so:
            result = {"error": "quotation_not_found"}
            return self._log_and_response(api_key, "POST", "/bo_api/quotation/send", payload, result, 404)

        # Use standard send by email if available
        try:
            tmpl = request.env.ref("sale.email_template_edi_sale", raise_if_not_found=False)
            if tmpl:
                so.with_context(force_send=True).message_post_with_template(tmpl.id)
            else:
                so.action_quotation_send()
        except Exception as e:
            result = {"error": "send_failed", "details": str(e)}
            return self._log_and_response(api_key, "POST", "/bo_api/quotation/send", payload, result, 500)

        return self._log_and_response(api_key, "POST", "/bo_api/quotation/send", payload, {"status": "sent"}, 200)

    @http.route("/bo_api/quotation/create", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_quotation_create(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="write")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/quotation/create", payload, error, status)

        required = ["partner_id"]
        for field in required:
            if not payload.get(field):
                result = {"error": "missing_field", "field": field}
                return self._log_and_response(api_key, "POST", "/bo_api/quotation/create", payload, result, 400)

        SaleOrder = request.env["sale.order"].sudo().with_company(api_key.company_id)
        vals = {
            "partner_id": payload["partner_id"],
            "pricelist_id": payload.get("pricelist_id"),
            "validity_date": payload.get("validity_date"),
            "origin": payload.get("origin"),
        }
        so = SaleOrder.create(vals)

        # Optional lines in same call
        lines_payload = payload.get("order_lines") or []
        if lines_payload:
            self._create_quotation_lines_for_order(so, lines_payload)

        result = {"quotation_id": so.id, "name": so.name}
        return self._log_and_response(api_key, "POST", "/bo_api/quotation/create", payload, result, 201)

    def _create_quotation_lines_for_order(self, so, lines_payload):
        SaleOrderLine = request.env["sale.order.line"].sudo()
        for line_vals in lines_payload:
            product_id = line_vals.get("product_id")
            if not product_id:
                continue
            qty = line_vals.get("product_uom_qty") or 1.0
            price = line_vals.get("price_unit")
            line_create_vals = {
                "order_id": so.id,
                "product_id": product_id,
                "product_uom_qty": qty,
            }
            if price is not None:
                line_create_vals["price_unit"] = price
            SaleOrderLine.create(line_create_vals)

    @http.route("/bo_api/quotation/line/create", type="json", auth="public", csrf=False, methods=["POST"])
    def bo_api_quotation_line_create(self, **kwargs):
        payload = self._get_request_data()
        api_key, error, status = self._authenticate(required_level="write")
        if error:
            return self._log_and_response(None, "POST", "/bo_api/quotation/line/create", payload, error, status)

        quotation_id = payload.get("quotation_id")
        lines_payload = payload.get("order_lines") or []
        if not quotation_id or not lines_payload:
            result = {"error": "missing_quotation_or_lines"}
            return self._log_and_response(api_key, "POST", "/bo_api/quotation/line/create", payload, result, 400)

        SaleOrder = request.env["sale.order"].sudo().with_company(api_key.company_id)
        so = SaleOrder.search(
            [("id", "=", quotation_id), ("company_id", "=", api_key.company_id.id)], limit=1
        )
        if not so:
            result = {"error": "quotation_not_found"}
            return self._log_and_response(api_key, "POST", "/bo_api/quotation/line/create", payload, result, 404)

        self._create_quotation_lines_for_order(so, lines_payload)
        result = {"quotation_id": so.id, "line_count": len(so.order_line)}
        return self._log_and_response(api_key, "POST", "/bo_api/quotation/line/create", payload, result, 201)


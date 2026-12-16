# BackOffice API Gateway (`bo_api_gateway`)

This module exposes JSON APIs for external systems and provides API key management and request logging.

## Authentication

- **Headers required in every request:**
  - `X-API-Key` or `Api-Key`: value of `bo.api.key.api_key`
  - `X-API-Secret` or `Api-Secret`: value of `bo.api.key.api_secret`
- **Access level:**
  - `read`: can use only read endpoints.
  - `write`: can also call endpoints that create or modify data.

All endpoints use HTTP `POST` with `Content-Type: application/json`.

## Endpoints

### 1. Get customer

- **Route**: `/bo_api/customer/get`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret`
- **Body (JSON)** – at least one filter:
  - `email` (string, optional)
  - `vat` (string, optional) – document number
  - `phone` (string, optional)
- **Response 200**:
  - `id`, `name`, `document_type`, `document_number`, `email`, `phone`, `street`, `country`, `state`, `city`
- **Errors**:
  - `400` – `{"error": "missing_filters"}`
  - `404` – `{"error": "customer_not_found"}`

### 2. Create customer

- **Route**: `/bo_api/customer/create`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret` (key must have `access_level = "write"`)
- **Body (JSON)**:
  - `name` (string, required)
  - `email` (string, optional)
  - `phone` (string, optional)
  - `document_number` (string, optional) – mapped to `vat`
  - `street` (string, optional)
  - `city` (string, optional)
  - `zip` (string, optional)
- **Duplicate validation** (same company):
  - By `email` OR `document_number` OR `phone`.
- **Response 201**:
  - `{"partner_id": <int>}`
- **Error 409** (already exists):
  - `{"error": "customer_already_exists", "partner_id": <int>}`

### 3. List products

- **Route**: `/bo_api/products`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret`
- **Body**: empty JSON `{}` or any JSON (not used).
- **Response 200**:
  - `{"products": [ { "id", "name", "uom", "default_code", "list_price", "currency" }, ... ]}`

### 4. List price lists

- **Route**: `/bo_api/pricelists`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret`
- **Body**: empty JSON `{}` or any JSON (not used).
- **Response 200**:
  - `{"pricelists": [ { "id", "name", "currency", "items": [ { "product_id", "product_name", "min_quantity", "fixed_price" }, ... ] }, ... ]}`

### 5. List quotations

- **Route**: `/bo_api/quotations`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret`
- **Body (JSON)**:
  - `partner_id` (int, optional) – filter by customer
  - `limit` (int, optional, default 80)
- **Behavior**:
  - Returns only quotations in states `draft` or `sent`.
- **Response 200**:
  - `{"quotations": [ { "id", "name", "partner_id", "partner_name", "amount_total", "currency", "state" }, ... ]}`

### 6. Send quotation

- **Route**: `/bo_api/quotation/send`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret` (`access_level = "write"`)
- **Body (JSON)**:
  - `quotation_id` (int, required)
- **Behavior**:
  - If template `sale.email_template_edi_sale` exists, uses it to send the quotation by email.
  - Otherwise calls `sale.order.action_quotation_send()`.
- **Response 200**:
  - `{"status": "sent"}`
- **Errors**:
  - `400` – `{"error": "missing_quotation_id"}`
  - `404` – `{"error": "quotation_not_found"}`
  - `500` – `{"error": "send_failed", "details": "<error message>"}`

### 7. Create quotation (with optional lines)

- **Route**: `/bo_api/quotation/create`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret` (`access_level = "write"`)
- **Body (JSON)**:
  - `partner_id` (int, required)
  - `pricelist_id` (int, optional)
  - `validity_date` (string, optional, `YYYY-MM-DD`)
  - `origin` (string, optional)
  - `order_lines` (array, optional):
    - Each item:
      - `product_id` (int, required)
      - `product_uom_qty` (number, optional, default 1.0)
      - `price_unit` (number, optional – if omitted, Odoo will compute from pricelist/standard).
- **Response 201**:
  - `{"quotation_id": <int>, "name": "<SO number>"}`
- **Errors**:
  - `400` – `{"error": "missing_field", "field": "partner_id"}` u otro campo obligatorio.

### 8. Add quotation lines

- **Route**: `/bo_api/quotation/line/create`
- **Method**: `POST`
- **Headers**:
  - `X-API-Key`, `X-API-Secret` (`access_level = "write"`)
- **Body (JSON)**:
  - `quotation_id` (int, required)
  - `order_lines` (array, required):
    - Misma estructura que en `quotation/create`.
- **Response 201**:
  - `{"quotation_id": <int>, "line_count": <int>}`
- **Errors**:
  - `400` – `{"error": "missing_quotation_or_lines"}`
  - `404` – `{"error": "quotation_not_found"}`

## Request logging

Every endpoint call is logged in the model `bo.api.request.log`:

- Date/time, API key, company, HTTP method, endpoint, status code, success flag.
- Raw JSON payloads (request and response).

You can review logs in Odoo via:

- Menu: **API Gateway → Request Logs**.


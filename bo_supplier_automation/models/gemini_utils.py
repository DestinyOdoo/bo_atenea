# -*- coding: utf-8 -*-

import re

DEFAULT_GEMINI_MODEL = 'gemini-2.5-flash'
DEPRECATED_GEMINI_MODELS = {
    'gemini-1.5-flash': DEFAULT_GEMINI_MODEL,
    'gemini-1.5-flash-8b': 'gemini-2.5-flash-lite',
    'gemini-2.0-flash': DEFAULT_GEMINI_MODEL,
    'gemini-2.0-flash-lite': 'gemini-2.5-flash-lite',
}
GEMINI_MODEL_SELECTION = [
    ('gemini-2.5-flash', 'Google Gemini 2.5 Flash'),
    ('gemini-2.5-flash-lite', 'Google Gemini 2.5 Flash Lite'),
    ('gemini-3.5-flash', 'Google Gemini 3.5 Flash'),
]
VALID_GEMINI_MODELS = {value for value, _label in GEMINI_MODEL_SELECTION}
GEMINI_MODEL_PARAM = 'bo_supplier_automation.gemini_model'
GEMINI_SYSTEM_INSTRUCTION_PARAM = 'bo_supplier_automation.gemini_system_instruction'
GEMINI_EXTRACTION_PROMPT_PARAM = 'bo_supplier_automation.gemini_extraction_prompt'

GEMINI_PDF_SYSTEM_INSTRUCTION = (
    'Eres un extractor contable especializado en documentos colombianos: '
    'cuentas de cobro, facturas electrónicas/ordinarias y documentos soporte. '
    'Clasifica correctamente el tipo de documento fiscal. '
    'Distingue siempre el NIT tributario del emisor (encabezado) de la '
    'cédula de ciudadanía de empleados o personas naturales en el cuerpo '
    'del documento. Responde únicamente con JSON válido.'
)

GEMINI_PDF_EXTRACTION_PROMPT = """Analiza este PDF y devuelve SOLO un JSON válido con estas claves:

- tipo_documento: Clasificación fiscal del documento. Usa EXACTAMENTE uno de estos valores:
  * "factura" — Factura de venta, factura electrónica, factura ordinaria, FE, FV.
  * "documento_soporte" — Documento soporte DIAN (compras a no obligados a facturar).
  * "cuenta_cobro" — Cuenta de cobro / honorarios / servicios de persona natural (tratar como documento soporte).
  Señales de "factura": título "Factura", "Factura electrónica", CUFE/CUDE, resolución DIAN de facturación, prefijo FV/FE.
  Señales de "documento_soporte": título "Documento soporte", "DS", resolución de documento soporte.
  Señales de "cuenta_cobro": título "Cuenta de cobro", "Cuenta de Cobro", honorarios sin factura electrónica.

- proveedor_nit: NIT o identificación tributaria del EMISOR en el ENCABEZADO o membrete del documento.
  Busca etiquetas como "NIT", "N.I.T.", "Nit.", "Identificación tributaria", "Nit No.".
  Incluye el dígito de verificación si aparece (ej: 900123456-1 o 900.123.456-1).
  NO uses la cédula (CC, C.C., Cédula) de un empleado o firmante del cuerpo del documento.

- proveedor_nit_encabezado: NIT del emisor ubicado exclusivamente en el encabezado/membrete superior.
  Si no hay NIT en el encabezado, devuelve "".

- proveedor_cedula: Cédula de ciudadanía si aparece en el documento (CC, C.C., Cédula).
  Este campo es informativo; NO debe copiarse a proveedor_nit si existe NIT en encabezado.

- proveedor_nombre: Razón social o nombre del emisor en el encabezado.

- receptor_nit: NIT de la empresa CLIENTE que recibe o debe pagar el documento.
  Busca "Señor(es)", "Cliente", "Facturar a", "NIT cliente" o datos del destinatario.

- receptor_nombre: Nombre del cliente/receptor.

- numero_factura: Número de cuenta de cobro, factura o referencia del documento.

- fecha: Fecha del documento en formato YYYY-MM-DD.

- total_monto: Valor total numérico (solo número, sin símbolos de moneda).

- impuestos: Retenciones, IVA u otros impuestos si aplican; null si no hay.

- lineas_descripcion: Array de objetos (una entrada por ítem/concepto facturado). Cada objeto:
  * descripcion: Texto del producto/servicio tal como aparece en el documento (obligatorio).
  * codigo: Código o referencia del ítem del proveedor si aparece; "" si no hay.
  * cantidad: Cantidad numérica (default 1).
  * precio_unitario: Precio unitario numérico sin símbolos de moneda (0 si no se puede determinar).
  * subtotal: Valor de la línea numérico (0 si no se puede determinar).
  Si el documento solo tiene un concepto global sin detalle, usa una sola línea con la descripción y el total.

REGLAS CRÍTICAS:
1. proveedor_nit = NIT tributario del EMISOR en encabezado, NO la cédula del empleado.
2. Si hay NIT arriba y cédula abajo, proveedor_nit y proveedor_nit_encabezado = NIT del encabezado.
3. proveedor_cedula solo para CC/Cédula de persona natural, separada del NIT.
4. Si el emisor es persona natural SIN NIT y solo aparece cédula en encabezado como ID fiscal, úsala en proveedor_nit.
5. receptor_nit es el NIT de quien PAGA (tu empresa cliente), no del emisor.
6. tipo_documento es obligatorio y debe ser uno de: factura | documento_soporte | cuenta_cobro.
7. Extrae cada ítem de la tabla de detalle; no inventes productos que no estén en el documento.
8. Campos inexistentes: "" para texto, null para impuestos, [] para lineas_descripcion.
"""


def get_gemini_system_instruction(env):
    custom = env['ir.config_parameter'].sudo().get_param(
        GEMINI_SYSTEM_INSTRUCTION_PARAM,
    )
    if custom and custom.strip():
        return custom.strip()
    return GEMINI_PDF_SYSTEM_INSTRUCTION


def get_gemini_extraction_prompt(env):
    custom = env['ir.config_parameter'].sudo().get_param(
        GEMINI_EXTRACTION_PROMPT_PARAM,
    )
    if custom and custom.strip():
        return custom.strip()
    return GEMINI_PDF_EXTRACTION_PROMPT


def resolve_gemini_model(model):
    model = (model or '').strip() or DEFAULT_GEMINI_MODEL
    model = DEPRECATED_GEMINI_MODELS.get(model, model)
    if model not in VALID_GEMINI_MODELS:
        return DEFAULT_GEMINI_MODEL
    return model


def _clean_vat_value(value):
    if value is None:
        return ''
    return str(value).strip()


def _digits_only(value):
    return re.sub(r'[^0-9]', '', _clean_vat_value(value))


def _looks_like_nit(value):
    digits = _digits_only(value)
    if not digits:
        return False
    if '-' in _clean_vat_value(value) or '.' in _clean_vat_value(value):
        return True
    return len(digits) >= 9


def _resolve_supplier_vat(data):
    """Prefer header NIT over employee national ID when Gemini returns both."""
    header_nit = _clean_vat_value(data.get('proveedor_nit_encabezado'))
    provider_nit = _clean_vat_value(data.get('proveedor_nit'))
    employee_id = _clean_vat_value(data.get('proveedor_cedula'))

    candidates = []
    for value in (header_nit, provider_nit):
        if value and value not in candidates:
            candidates.append(value)

    nit_candidates = [value for value in candidates if _looks_like_nit(value)]
    if nit_candidates:
        return nit_candidates[0]

    if header_nit and employee_id and _digits_only(header_nit) != _digits_only(employee_id):
        return header_nit

    if provider_nit and employee_id and _digits_only(provider_nit) == _digits_only(employee_id):
        if header_nit:
            return header_nit
        non_id_candidates = [
            value for value in candidates
            if _digits_only(value) != _digits_only(employee_id)
        ]
        if non_id_candidates:
            return non_id_candidates[0]

    return provider_nit or header_nit or employee_id


def normalize_document_kind(raw_tipo):
    """Map AI/XML document type labels to invoice | support_document."""
    value = _clean_vat_value(raw_tipo).lower()
    if not value:
        return 'support_document'
    normalized = (
        value.replace('á', 'a').replace('é', 'e').replace('í', 'i')
        .replace('ó', 'o').replace('ú', 'u').replace(' ', '_')
    )
    if normalized in {
        'factura', 'factura_electronica', 'factura_ordinaria',
        'invoice', 'fe', 'fv', 'electronic_invoice',
    } or 'factura' in normalized:
        return 'invoice'
    if normalized in {
        'documento_soporte', 'doc_support', 'support_document',
        'soporte', 'ds', 'cuenta_cobro', 'cuenta_de_cobro',
        'honorarios',
    } or 'soporte' in normalized or 'cuenta_cobro' in normalized or 'cuenta_de_cobro' in normalized:
        return 'support_document'
    return 'support_document'


def _safe_float(value, default=0.0):
    try:
        if value is None or value == '':
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_invoice_lines(raw_lines, amount_total=0.0):
    """Normalize Gemini/XML line payloads into dicts with name/code/qty/price."""
    lines = []
    for item in raw_lines or []:
        if isinstance(item, dict):
            name = _clean_vat_value(
                item.get('descripcion')
                or item.get('description')
                or item.get('name')
                or item.get('product_name')
            )
            code = _clean_vat_value(
                item.get('codigo')
                or item.get('code')
                or item.get('product_code')
            )
            quantity = _safe_float(
                item.get('cantidad') if item.get('cantidad') is not None
                else item.get('quantity'),
                1.0,
            ) or 1.0
            price_unit = _safe_float(
                item.get('precio_unitario')
                if item.get('precio_unitario') is not None
                else item.get('price_unit')
                if item.get('price_unit') is not None
                else item.get('precio'),
            )
            subtotal = _safe_float(
                item.get('subtotal')
                if item.get('subtotal') is not None
                else item.get('amount'),
            )
            if not price_unit and subtotal and quantity:
                price_unit = subtotal / quantity
            lines.append({
                'name': name,
                'code': code,
                'quantity': quantity,
                'price_unit': price_unit,
            })
        else:
            text = _clean_vat_value(item)
            if text:
                lines.append({
                    'name': text,
                    'code': '',
                    'quantity': 1.0,
                    'price_unit': 0.0,
                })

    amount_total = _safe_float(amount_total)
    if not lines:
        return [{
            'name': '',
            'code': '',
            'quantity': 1.0,
            'price_unit': amount_total,
        }]

    if all(not line['price_unit'] for line in lines):
        if len(lines) == 1:
            lines[0]['price_unit'] = amount_total
        elif amount_total:
            share = amount_total / len(lines)
            for line in lines:
                line['price_unit'] = share
    return lines


def parse_gemini_pdf_response(data):
    """Normalize Gemini JSON into supplier automation parsed_data fields."""
    supplier_vat = _resolve_supplier_vat(data)
    document_kind = normalize_document_kind(
        data.get('tipo_documento') or data.get('document_kind'),
    )
    amount_total = _safe_float(data.get('total_monto'))
    return {
        'supplier_vat': supplier_vat,
        'customer_vat': _clean_vat_value(data.get('receptor_nit')),
        'invoice_ref': _clean_vat_value(data.get('numero_factura')),
        'invoice_date': _clean_vat_value(data.get('fecha')),
        'amount_total': amount_total,
        'cufe': '',
        'taxes': data.get('impuestos'),
        'lines': normalize_invoice_lines(
            data.get('lineas_descripcion') or [],
            amount_total=amount_total,
        ),
        'document_type': 'pdf',
        'document_kind': document_kind,
        'document_kind_label': _clean_vat_value(data.get('tipo_documento')) or document_kind,
        'supplier_name': _clean_vat_value(data.get('proveedor_nombre')),
        'employee_id': _clean_vat_value(data.get('proveedor_cedula')),
    }

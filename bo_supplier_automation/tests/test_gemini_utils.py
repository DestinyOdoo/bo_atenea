# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.bo_supplier_automation.models.gemini_utils import (
    normalize_document_kind,
    normalize_invoice_lines,
    parse_gemini_pdf_response,
    _resolve_supplier_vat,
)


@tagged('post_install', '-at_install', 'bo_supplier_automation')
class TestGeminiUtils(TransactionCase):

    def test_prefers_header_nit_over_employee_id(self):
        data = {
            'tipo_documento': 'cuenta_cobro',
            'proveedor_nit': '1234567890',
            'proveedor_nit_encabezado': '900304940-9',
            'proveedor_cedula': '1234567890',
            'receptor_nit': '901000111-1',
            'numero_factura': 'CC-001',
            'fecha': '2026-12-01',
            'total_monto': 1500000,
            'lineas_descripcion': ['Servicios diciembre'],
        }
        self.assertEqual(_resolve_supplier_vat(data), '900304940-9')
        parsed = parse_gemini_pdf_response(data)
        self.assertEqual(parsed['supplier_vat'], '900304940-9')
        self.assertEqual(parsed['employee_id'], '1234567890')
        self.assertEqual(parsed['document_kind'], 'support_document')

    def test_uses_provider_nit_when_no_header_nit(self):
        data = {
            'tipo_documento': 'factura',
            'proveedor_nit': '800123456-3',
            'proveedor_nit_encabezado': '',
            'proveedor_cedula': '1032456789',
            'receptor_nit': '901000111-1',
            'numero_factura': 'CC-002',
            'fecha': '2026-12-02',
            'total_monto': 500000,
            'lineas_descripcion': [],
        }
        self.assertEqual(_resolve_supplier_vat(data), '800123456-3')
        parsed = parse_gemini_pdf_response(data)
        self.assertEqual(parsed['document_kind'], 'invoice')

    def test_normalize_document_kind_aliases(self):
        self.assertEqual(normalize_document_kind('Factura Electrónica'), 'invoice')
        self.assertEqual(normalize_document_kind('documento_soporte'), 'support_document')
        self.assertEqual(normalize_document_kind('Cuenta de Cobro'), 'support_document')

    def test_normalize_invoice_lines_from_strings_and_dicts(self):
        from_strings = normalize_invoice_lines(
            ['Servicios diciembre'],
            amount_total=1500000,
        )
        self.assertEqual(len(from_strings), 1)
        self.assertEqual(from_strings[0]['name'], 'Servicios diciembre')
        self.assertEqual(from_strings[0]['price_unit'], 1500000.0)

        from_dicts = normalize_invoice_lines(
            [{
                'descripcion': 'Hosting cloud',
                'codigo': 'HOST-01',
                'cantidad': 2,
                'precio_unitario': 50000,
            }],
            amount_total=100000,
        )
        self.assertEqual(from_dicts[0]['code'], 'HOST-01')
        self.assertEqual(from_dicts[0]['quantity'], 2.0)
        self.assertEqual(from_dicts[0]['price_unit'], 50000.0)

        parsed = parse_gemini_pdf_response({
            'tipo_documento': 'factura',
            'proveedor_nit': '800123456-3',
            'total_monto': 100000,
            'lineas_descripcion': [{
                'descripcion': 'Hosting cloud',
                'codigo': 'HOST-01',
                'cantidad': 2,
                'precio_unitario': 50000,
            }],
        })
        self.assertEqual(parsed['lines'][0]['name'], 'Hosting cloud')
        self.assertEqual(parsed['lines'][0]['code'], 'HOST-01')

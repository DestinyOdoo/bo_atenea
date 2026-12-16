# -*- coding: utf-8 -*-

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.bo_supplier_automation.models.gemini_utils import (
    ACCOUNT_EXPERT_APPENDIX,
    GEMINI_PDF_EXTRACTION_PROMPT,
    GEMINI_PDF_SYSTEM_INSTRUCTION,
    TAX_EXPERT_APPENDIX,
    _as_bool,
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
        self.assertEqual(parsed['customer_vat'], '901000111-1')

    def test_parse_gemini_accepts_english_customer_aliases(self):
        parsed = parse_gemini_pdf_response({
            'tipo_documento': 'factura',
            'proveedor_nit': '800123456-3',
            'customer_vat': '901038402',
            'customer_name': 'DESTINY CO. S.A.S.',
            'total_monto': 19900,
        })
        self.assertEqual(parsed['customer_vat'], '901038402')
        self.assertEqual(parsed['customer_name'], 'DESTINY CO. S.A.S.')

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

    def test_parse_missing_taxes_blocks_complete_flag(self):
        parsed = parse_gemini_pdf_response({
            'tipo_documento': 'factura',
            'proveedor_nit': '800123456-3',
            'receptor_nit': '901000111-1',
            'total_monto': 100,
            'impuestos_completos': False,
            'analisis_fiscal': 'Falta retención a no residentes.',
            'impuestos_faltantes': [{
                'nombre': 'Retención no residentes 15%',
                'porcentaje': 15,
                'tipo': 'no_residente',
                'motivo': 'No existe en el catálogo de compra',
            }],
            'lineas_descripcion': [{
                'descripcion': 'SaaS USA',
                'cantidad': 1,
                'precio_unitario': 100,
                'impuestos': [],
            }],
        })
        self.assertFalse(parsed['taxes_complete'])
        self.assertEqual(parsed['missing_taxes'][0]['name'], 'Retención no residentes 15%')
        self.assertIn('no residentes', parsed['fiscal_analysis'])

    def test_normalize_line_taxes_from_catalog_ids(self):
        lines = normalize_invoice_lines([{
            'descripcion': 'Servicio',
            'cantidad': 1,
            'precio_unitario': 10,
            'impuestos': [{'id': 42, 'nombre': 'IVA 19%'}],
        }])
        self.assertEqual(lines[0]['tax_requests'][0]['id'], 42)
        self.assertEqual(lines[0]['tax_requests'][0]['name'], 'IVA 19%')

    def test_normalize_preserves_existing_tax_requests(self):
        """Re-normalizing internal lines must keep tax_requests (not only impuestos)."""
        first = normalize_invoice_lines([{
            'descripcion': 'Servicio SaaS',
            'cantidad': 1,
            'precio_unitario': 100,
            'impuestos': [{'id': 7, 'nombre': '20% Retefuente Pagos Al Exterior'}],
        }])
        again = normalize_invoice_lines(first)
        self.assertEqual(again[0]['tax_requests'][0]['id'], 7)
        self.assertEqual(
            again[0]['tax_requests'][0]['name'],
            '20% Retefuente Pagos Al Exterior',
        )
        # Empty impuestos must not wipe tax_requests already on the line.
        wiped = normalize_invoice_lines([{
            'name': 'Servicio SaaS',
            'quantity': 1,
            'price_unit': 100,
            'impuestos': [],
            'tax_requests': [{
                'id': 7,
                'name': '20% Retefuente Pagos Al Exterior',
                'amount': -20.0,
                'tipo': '',
            }],
        }])
        self.assertEqual(wiped[0]['tax_requests'][0]['id'], 7)

    def test_as_bool_rejects_false_string(self):
        self.assertFalse(_as_bool('false'))
        self.assertFalse(_as_bool('False'))
        self.assertTrue(_as_bool(True))
        self.assertTrue(_as_bool('true'))
        self.assertTrue(_as_bool('sí'))

    def test_parse_gemini_currency_and_fiscal_flags(self):
        parsed = parse_gemini_pdf_response({
            'tipo_documento': 'cuenta_cobro',
            'proveedor_nit': '1234567890',
            'receptor_nit': '901000111-1',
            'total_monto': 2000000,
            'moneda': 'cop',
            'tiene_cufe': 'false',
            'emite_factura_electronica': 'false',
            'origen_operacion': 'colombia',
            'tipo_persona_emisor': 'natural',
            'municipio_servicio': 'Bogotá',
            'es_honorarios': True,
            'tipo_servicio_usa': '',
        })
        self.assertEqual(parsed['currency_code'], 'COP')
        self.assertFalse(parsed['has_cufe'])
        self.assertFalse(parsed['is_electronic_invoicer'])
        self.assertEqual(parsed['operation_origin'], 'colombia')
        self.assertEqual(parsed['supplier_person_type'], 'natural')
        self.assertEqual(parsed['service_city'], 'Bogotá')
        self.assertTrue(parsed['is_fees'])
        self.assertEqual(parsed['document_kind'], 'support_document')

    def test_extraction_prompt_covers_fiscal_rules(self):
        prompt = GEMINI_PDF_EXTRACTION_PROMPT
        self.assertIn('moneda', prompt)
        self.assertIn('tiene_cufe', prompt)
        self.assertIn('documento_soporte', prompt)
        self.assertIn('tipo_servicio_usa', prompt)
        self.assertIn('centro_costos', prompt)
        self.assertIn('cuenta_codigo', prompt)
        self.assertIn('art. 408', TAX_EXPERT_APPENDIX)
        self.assertIn('artículo 383', TAX_EXPERT_APPENDIX)
        self.assertIn('MENOR valor', TAX_EXPERT_APPENDIX)
        self.assertIn('persona NATURAL', TAX_EXPERT_APPENDIX)
        self.assertIn('CDI', TAX_EXPERT_APPENDIX)
        self.assertIn('ReteICA', TAX_EXPERT_APPENDIX)
        self.assertIn('ICA MEDELLÍN', TAX_EXPERT_APPENDIX)
        self.assertIn('cuenta de cobro', TAX_EXPERT_APPENDIX)
        self.assertIn('10 UVT', TAX_EXPERT_APPENDIX)
        self.assertIn('NO uses 27 UVT', TAX_EXPERT_APPENDIX)
        self.assertIn('Retefuente 3.5%% (arrendamientos)', TAX_EXPERT_APPENDIX)
        self.assertIn('también en cuenta de cobro', TAX_EXPERT_APPENDIX)
        self.assertIn('IVA 19%% (bienes) compra', TAX_EXPERT_APPENDIX)
        self.assertIn('company receptora', TAX_EXPERT_APPENDIX)
        self.assertIn('%(missing_taxes_policy)s', TAX_EXPERT_APPENDIX)
        self.assertIn('CATÁLOGO DE CUENTAS DE GASTO/COSTO', ACCOUNT_EXPERT_APPENDIX)
        self.assertIn('centro de costos', ACCOUNT_EXPERT_APPENDIX)
        self.assertIn('centro_costos_id', ACCOUNT_EXPERT_APPENDIX)
        self.assertIn('cuenta_comentario', ACCOUNT_EXPERT_APPENDIX)
        self.assertIn('%(puc_rules)s', ACCOUNT_EXPERT_APPENDIX)
        self.assertIn('ICA Medellín', GEMINI_PDF_EXTRACTION_PROMPT)
        self.assertIn('10 UVT', GEMINI_PDF_EXTRACTION_PROMPT)
        self.assertIn('Medellín', GEMINI_PDF_SYSTEM_INSTRUCTION)
        self.assertIn('centro_costos_id', GEMINI_PDF_EXTRACTION_PROMPT)
        self.assertIn('cuenta_comentario', GEMINI_PDF_EXTRACTION_PROMPT)
        self.assertIn('empresa_destino_correo', GEMINI_PDF_EXTRACTION_PROMPT)
        self.assertIn('Empresa: Destiny US', GEMINI_PDF_EXTRACTION_PROMPT)

    def test_parse_gemini_keeps_cost_center_and_account_hints(self):
        parsed = parse_gemini_pdf_response({
            'tipo_documento': 'factura',
            'proveedor_nit': '900123456',
            'proveedor_nombre': 'Proveedor SAS',
            'numero_factura': 'FV-9',
            'fecha': '2026-05-01',
            'total_monto': 1000,
            'receptor_nombre': 'Destiny CO',
            'empresa_destino_correo': 'Destiny US',
            'centro_costos': 'Marketing Digital HQ',
            'centro_costos_id': 42,
            'cuenta_codigo': '51050601',
            'cuenta_nombre': 'Gastos de publicidad',
            'cuenta_comentario': 'Crear 51059901 Gastos SaaS si no existe',
            'lineas_descripcion': [{
                'descripcion': 'Pauta Google',
                'cantidad': 1,
                'precio_unitario': 1000,
                'cuenta_codigo': '51050601',
                'cuenta_nombre': 'Gastos de publicidad',
                'cuenta_comentario': '',
            }],
        })
        self.assertEqual(parsed['customer_name'], 'Destiny CO')
        self.assertEqual(parsed['routing_company'], 'Destiny US')
        self.assertEqual(parsed['cost_center'], 'Marketing Digital HQ')
        self.assertEqual(parsed['cost_center_id'], 42)
        self.assertEqual(parsed['account_code'], '51050601')
        self.assertEqual(parsed['account_name'], 'Gastos de publicidad')
        self.assertIn('51059901', parsed['account_comment'])
        self.assertEqual(parsed['lines'][0]['account_code'], '51050601')
        self.assertEqual(parsed['lines'][0]['account_name'], 'Gastos de publicidad')

    def test_auditor_disabled_by_default(self):
        from odoo.addons.bo_supplier_automation.models.gemini_utils import (
            is_auditor_enabled,
        )
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auditor_enabled',
            'False',
        )
        self.assertFalse(is_auditor_enabled(self.env))

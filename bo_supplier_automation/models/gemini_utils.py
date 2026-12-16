# -*- coding: utf-8 -*-

import re

DEFAULT_GEMINI_MODEL = 'gemini-2.5-flash'
DEPRECATED_GEMINI_MODELS = {
    'gemini-1.5-flash': DEFAULT_GEMINI_MODEL,
    'gemini-1.5-flash-8b': 'gemini-3.5-flash-lite',
    'gemini-2.0-flash': DEFAULT_GEMINI_MODEL,
    'gemini-2.0-flash-lite': 'gemini-3.5-flash-lite',
    # Google: 2.5-flash-lite no longer available to new users → 3.5-flash-lite
    'gemini-2.5-flash-lite': 'gemini-3.5-flash-lite',
}
# Fallback when the DB catalog is empty (before first sync).
FALLBACK_GEMINI_MODEL_SELECTION = [
    ('gemini-2.5-flash', 'Google Gemini 2.5 Flash'),
    ('gemini-3.5-flash-lite', 'Google Gemini 3.5 Flash Lite'),
    ('gemini-3.5-flash', 'Google Gemini 3.5 Flash'),
]
# Alias kept for older imports / Selection defaults.
GEMINI_MODEL_SELECTION = FALLBACK_GEMINI_MODEL_SELECTION
VALID_GEMINI_MODELS = {value for value, _label in FALLBACK_GEMINI_MODEL_SELECTION}
GEMINI_MODEL_PARAM = 'bo_supplier_automation.gemini_model'
GEMINI_TIMEOUT_PARAM = 'bo_supplier_automation.gemini_timeout'
GEMINI_SYSTEM_INSTRUCTION_PARAM = 'bo_supplier_automation.gemini_system_instruction'
GEMINI_EXTRACTION_PROMPT_PARAM = 'bo_supplier_automation.gemini_extraction_prompt'
GEMINI_AUDITOR_ENABLED_PARAM = 'bo_supplier_automation.auditor_enabled'
GEMINI_AUDITOR_SYSTEM_PARAM = 'bo_supplier_automation.auditor_system_instruction'
GEMINI_AUDITOR_PROMPT_PARAM = 'bo_supplier_automation.auditor_extraction_prompt'
REQUIRE_MATCHED_TAXES_PARAM = 'bo_supplier_automation.require_matched_taxes'


GEMINI_PDF_SYSTEM_INSTRUCTION = (
    'Eres un contador público colombiano experto en facturación electrónica DIAN, '
    'documento soporte, cuentas de cobro, IVA, retenciones de renta, IVA retenido, '
    'ReteICA distrital (incl. ICA Medellín en cuentas de cobro), pagos al exterior '
    '(art. 408 ET 20% también en cuenta de cobro/USD, CDI), arrendamientos '
    '(Retefuente 3.5% desde 10 UVT, no 27 UVT), PUC de gastos/costos de 8 dígitos '
    'y centros de costo. '
    'Extraes el PDF o la imagen y eliges SOLO impuestos de COMPRA y cuentas de '
    'gasto/costo IMPUTABLES (8 dígitos) del catálogo de Odoo de la compañía destino. '
    'Distingue EMISOR (quien cobra) de RECEPTOR del documento (quien aparece en el PDF). '
    'Si el correo trae "Empresa: X" / "Company: X", rellena empresa_destino_correo con X: '
    'esa es la compañía Odoo real aunque el PDF diga otro receptor (p. ej. Destiny CO). '
    'Nunca copies el NIT del receptor al emisor. No inventes NITs, monedas, impuestos ni '
    'cuentas fuera del catálogo. Si falta un impuesto en Odoo, decláralo en '
    'impuestos_faltantes. Si falta una cuenta PUC de 8 dígitos, deja cuenta_codigo vacío '
    'y explica en cuenta_comentario. No elijas el primer centro de costos del catálogo '
    'por defecto. Responde únicamente JSON válido.'
)

GEMINI_PDF_EXTRACTION_PROMPT = """Analiza este documento (PDF o imagen de factura/cuenta de cobro) y devuelve SOLO un JSON válido con estas claves:

tipo_documento: Clasificación fiscal. Usa EXACTAMENTE uno de:
  * "factura" — Factura electrónica DIAN (FE/FV) CON CUFE/CUDE o resolución de facturación.
  * "documento_soporte" — Documento soporte en adquisiciones a no obligados a facturar.
  * "cuenta_cobro" — Cuenta de cobro / honorarios de persona natural SIN factura DIAN.
  Si el número/referencia del documento empieza por "CC" / "CC-" / "CC " (abreviatura
  de cuenta de cobro, p. ej. CC-001, CC123), usa "cuenta_cobro" (no es cédula).
  Regla DIAN: si el proveedor NO emite factura electrónica (no hay CUFE/CUDE, no está
  registrado como facturador electrónico), usa "documento_soporte" o "cuenta_cobro".
  Invoice extranjera (USD/EUR, Tax ID/EIN, sin DIAN) = "factura" (compra al exterior),
  NUNCA pidas acuse DIAN: no es factura registrada en la DIAN.

proveedor_nit: Identificación tributaria del EMISOR (quien cobra).
  Colombiano: NIT/N.I.T./Identificación tributaria/Nit No. con DV si aparece.
  Extranjero: Tax ID, EIN, VAT ID u otro ID fiscal del EMISOR si está en membrete o bloque fiscal.
  El emisor es el logo/nombre del membrete superior y/o el bloque fiscal junto al QR
  (Tipo de organización, régimen, responsabilidad, tipo de operación). Ese bloque
  SIEMPRE es del EMISOR, esté a la izquierda, bajo el QR o separado del logo.
  NO uses NIT/Tax ID/EIN/Account Number de "Bill to", "Sold to", "VENDIDO A",
  "DESPACHADO A", "Cliente", "Señor(es)" o "Facturar a": son del RECEPTOR.
  El tamaño o estilo visual NO determina el rol.
  Si el emisor no tiene ningún ID fiscal propio, "".
  NO uses la cédula (CC, C.C.) de un empleado o firmante del cuerpo.

proveedor_nit_encabezado: NIT colombiano del emisor SOLO en membrete superior o bloque fiscal junto al QR.
  Si no hay NIT colombiano ahí (p. ej. factura extranjera), "".

proveedor_cedula: Cédula (CC, C.C., Cédula) si aparece. Informativo.
  NO copiar a proveedor_nit si ya hay NIT/Tax ID del emisor.

proveedor_nombre: Razón social o marca del emisor en el membrete.
  Si al pie dice "Representación gráfica de facturación electrónica ... por [Nombre]", ese nombre confirma al emisor.
  Si no hay NIT, igual completa con membrete o copyright del pie.

proveedor_direccion_encabezado: Dirección del emisor SOLO si está junto al logo/membrete.
  No uses Billing/Shipping Address ni Bill to. Si no hay, "".

receptor_nit: NIT o Account Number de quien PAGA (cliente) SEGÚN EL DOCUMENTO.
  Busca Señor(es), Cliente, Facturar a, NIT cliente, Account Number, Bill to, VENDIDO A.
  Si Bill to y Sold to (o VENDIDO A y DESPACHADO A) difieren, prioriza Bill to / VENDIDO A / Cliente.

receptor_nombre: Nombre del cliente/receptor SEGÚN EL DOCUMENTO (PDF/XML).

receptor_direccion: Dirección de Billing Address / Bill to / VENDIDO A. Si no hay, "".

empresa_destino_correo: Compañía Odoo donde DEBE crearse la factura si el correo
  (asunto/cuerpo) indica "Empresa: …", "Company: …" o "Empresa destino: …".
  Ejemplo: PDF dice Destiny CO pero el correo dice "Empresa: Destiny US" →
  empresa_destino_correo="Destiny US" (el sistema ignora el receptor del PDF).
  Copia el texto tal cual después de esos rótulos. "" si el correo no lo trae.
  NO inventes este campo; NO lo copies desde receptor_nombre del PDF.

numero_factura: Número de factura, invoice, cuenta de cobro o referencia.
  Si el documento usa prefijo CC (cuenta de cobro), conserva ese número tal cual (CC-001).

fecha: Fecha de EMISIÓN (no vencimiento) en YYYY-MM-DD.
  Proveedor colombiano: fechas numéricas = DD/MM/AAAA.
  Proveedor extranjero y fecha numérica ambigua: MM/DD/AAAA, validando que la fecha de inicio del servicio anteceda a la de fin.
  "Mon DD, YYYY" en inglés: convertir a YYYY-MM-DD.

moneda: Código ISO de 3 letras de la moneda de PAGO (COP, USD, EUR, ...).
  Usa SOLO un código de la lista de monedas activas de Odoo que se anexa.
  Identifica COP vs USD u otra por símbolos ($ vs US$, COP, USD), totales y residencia
  del proveedor. Si la moneda no está en esa lista, igual infórmala: el sistema dará error.
  Si hay duda, infiere por país del emisor o por la moneda de pago impresa.

tiene_cufe: true si el PDF muestra CUFE/CUDE/UUID DIAN; false si no.

emite_factura_electronica: true solo si hay evidencia de FE DIAN (CUFE, resolución, prefijo FE/FV).

origen_operacion: "colombia" | "exterior". Exterior = emisor no residente / factura extranjera.

tipo_persona_emisor: "juridica" | "natural" | "exterior".

municipio_servicio: Ciudad/municipio donde se presta el servicio o se hace la compra (para ReteICA). "" si no aparece.

es_honorarios: true si es cuenta de cobro/honorarios.

tipo_servicio_usa: "" salvo factura de EE. UU.: "fisico_local" (bien/servicio consumido en USA) o "digital_exportado" (software, SaaS, consultoría, licencia hacia Colombia).

total_monto: Total a pagar como NÚMERO JSON (sin comillas, sin símbolo, "." decimal, máx. 2 decimales).
  Último separador + 2 dígitos = decimal ("623.70" = 623.70; "2.151.950,00" = 2151950.00).
  Último separador + 3 dígitos y nada después = miles ("19.900" = 19900).

impuestos: IVA/retenciones/otros con valor distinto de 0; null si no hay.

centro_costos: Nombre COMPLETO del centro de costos / cuenta analítica tal como
  aparece en el correo o documento (p. ej. "Marketing Digital HQ", "CC-010").
  "" si no hay. No acortes, no inventes, no copies el primer ítem del catálogo.

centro_costos_id: id del CATÁLOGO DE CENTROS DE COSTO solo si nombre o código
  coinciden EXACTOS con una fila. 0 si no hay match exacto. El texto en
  centro_costos tiene prioridad de match en Odoo sobre un id dudoso.

cuenta_codigo: Código PUC de gasto/costo a nivel documento. En Colombia DEBE ser
  de 8 dígitos y existir en el catálogo anexo (ej: "51050601"). "" si no aplica.

cuenta_nombre: Nombre de la cuenta del catálogo (misma fila que cuenta_codigo). "" si no.

cuenta_comentario: Si NINGUNA cuenta del catálogo aplica, explica qué cuenta nueva
  debería crearse (código sugerido de 8 dígitos + nombre + motivo). "" si ya
  asignaste cuenta_codigo del catálogo. Este texto se deja en la respuesta de la
  factura para Contabilidad.

lineas_descripcion: Array de OBJETOS (un ítem por fila de detalle). Cada objeto:
  * descripcion: Etiqueta completa de la línea, incluyendo periodo si existe
    (ej: "Formsite Pro 1 Monthly Charge (01/10/2026-02/09/2026)").
  * nombre_corto: Nombre comercial corto, máximo 4 palabras, SIN fechas
    (ej: "Formsite Pro 1"). "" si no aplica.
  * codigo: SKU o referencia del proveedor; "" si no hay.
  * cantidad: Número (default 1).
  * precio_unitario: Número, sin símbolo de moneda.
  * subtotal: Número, sin símbolo de moneda.
  * cuenta_codigo: Código PUC de 8 dígitos del catálogo; "" si no.
  * cuenta_nombre: Nombre de cuenta de gasto/costo de la línea; "" si no.
  * cuenta_comentario: Comentario si falta crear cuenta para esa línea; "" si no.
  Si solo hay un concepto global, una sola línea con descripcion y el total.
  No inventes ítems que no estén en el documento.

REGLAS CRÍTICAS:
1. NUNCA copies al emisor el NIT, Tax ID, EIN o Account Number del receptor, aunque el emisor no tenga ID visible. En ese caso proveedor_nit y proveedor_nit_encabezado = "".
2. Si hay NIT/Tax ID del emisor arriba y cédula abajo: proveedor_nit y proveedor_nit_encabezado = ID del encabezado (encabezado vacío si no es NIT colombiano).
3. proveedor_cedula solo para CC de persona natural, separada del NIT.
4. Persona natural colombiana SIN NIT, con cédula en encabezado como único ID fiscal: úsala en proveedor_nit.
5. Antes de asignar proveedor_nit, el nombre asociado debe coincidir con proveedor_nombre. Si coincide con receptor_nombre, está mal asignado.
6. tipo_documento es obligatorio: factura | documento_soporte | cuenta_cobro.
7. descripcion = texto de la línea en Odoo; nombre_corto = producto corto; codigo = SKU.
8. Extrae cada fila de la tabla de detalle; no inventes productos.
9. Campos inexistentes: "" texto, null impuestos, [] lineas_descripcion.
10. Impuestos: usa SOLO el catálogo de impuestos de compra de Odoo que se anexa al final, filtrado por la compañía receptora (el mismo nombre existe en muchas compañías). Por cada línea indica impuestos con el id del catálogo de ESA company. Patrones típicos: "IVA 19% (bienes|servicios) compra", "Retefuente X% (...) compra", "ICA X/1000 compra", "ICA Medellín", "20% Retefuente Pagos Al Exterior". Si el documento o la norma exige un impuesto que NO está en el catálogo de esa company, NO inventes el id: agrégalo a impuestos_faltantes y pon impuestos_completos=false. Si YA aparece en el catálogo (mismo nombre/tarifa para la compañía receptora), usa su id y NO lo declares faltante.
11. Cuenta de cobro + proveedor Medellín/Medellin: asocia ICA/ReteICA de Medellín del catálogo.
12. Pago al exterior / USD (cuenta de cobro o invoice): retención art. 408 20% si está en el catálogo.
13. Arrendamientos: Retefuente 3.5% (arrendamientos) desde base ≥ 10 UVT (nunca uses 27 UVT como umbral).
14. moneda es obligatoria si el documento muestra moneda; debe coincidir con un código del listado Odoo.

FORMATO DE SALIDA:
Responde ÚNICAMENTE el objeto JSON, sin texto antes o después, sin comentarios, sin trailing commas, sin markdown. JSON parseable, llaves y corchetes balanceados.

Ejemplo de forma (valores ilustrativos):
{"tipo_documento":"factura","proveedor_nit":"","proveedor_nit_encabezado":"","proveedor_cedula":"","proveedor_nombre":"Formstack","proveedor_direccion_encabezado":"","receptor_nit":"901000111-1","receptor_nombre":"Destiny CO","receptor_direccion":"","empresa_destino_correo":"Destiny US","numero_factura":"INV-1001","fecha":"2026-01-10","moneda":"USD","tiene_cufe":false,"emite_factura_electronica":false,"origen_operacion":"exterior","tipo_persona_emisor":"exterior","municipio_servicio":"","es_honorarios":false,"tipo_servicio_usa":"digital_exportado","total_monto":623.70,"impuestos":null,"impuestos_completos":true,"impuestos_faltantes":[],"analisis_fiscal":"Proveedor USA, servicio digital exportado. Correo indica Empresa: Destiny US (prevalece sobre receptor del PDF).","centro_costos":"Marketing Digital","centro_costos_id":0,"cuenta_codigo":"51050601","cuenta_nombre":"Gastos de publicidad","cuenta_comentario":"","lineas_descripcion":[{"descripcion":"Formsite Pro 1 Monthly Charge (01/10/2026-02/09/2026)","nombre_corto":"Formsite Pro 1","codigo":"","cantidad":1,"precio_unitario":623.70,"subtotal":623.70,"cuenta_codigo":"51050601","cuenta_nombre":"Gastos de publicidad","cuenta_comentario":"","impuestos":[]}]}
"""

ACCOUNT_EXPERT_APPENDIX = """

CONTABILIDAD PUC / CENTROS DE COSTO (compañía destino / receptora en Odoo):
Eres contador experto. Asigna cuentas de GASTO/COSTO del PUC de la compañía
donde se creará la factura (puede diferir del receptor impreso en el PDF si el
correo trae "Empresa:" / empresa_destino_correo) y el centro de costos más
cercano al texto del correo/documento.
Compañía destino: %(company_name)s | País: %(company_country)s

%(puc_rules)s

Reglas de cuenta:
1) Usa SOLO cuentas del catálogo anexo (misma company). Códigos típicos PUC CO:
   5xxxxxxx gastos operacionales, 6xxxxxxx costo de ventas/producción (8 dígitos).
2) Preferir cuenta_codigo EXACTO del catálogo; si no, cuenta_nombre por similitud
   alta. NUNCA inventes un código que no esté en el catálogo.
3) NUNCA uses cuentas de ingreso (4), pasivo (2) ni patrimonio (3) en líneas de
   factura de proveedor (salvo que el catálogo no tenga otra opción y lo declares
   en analisis_fiscal).
4) Si no hay match claro: cuenta_codigo="", cuenta_nombre="" y llena
   cuenta_comentario (y mencionarlo en analisis_fiscal) para que Contabilidad
   pueda crear la cuenta faltante. Odoo dejará ese comentario en la factura.

Reglas de centro de costos:
1) centro_costos debe copiar el NOMBRE COMPLETO del correo/documento tal cual
   (ej. "Centro de costos: Nómina HQ" → "Nómina HQ"). Si no aparece, "".
   Odoo hace match exacto case-insensitive primero; no acortes ni inventes.
2) centro_costos_id = id del catálogo SOLO si el nombre/código coincide EXACTO
   con una fila del catálogo. Si dudas, id=0 y deja el texto completo en
   centro_costos; NO elijas el primer ítem del catálogo por defecto.
3) No inventes centros que no estén en el catálogo.

Texto del correo (asunto + cuerpo, puede mencionar el centro de costos):
%(email_text)s

CATÁLOGO DE CUENTAS DE GASTO/COSTO (PUC company receptora):
%(account_catalog)s

CATÁLOGO DE CENTROS DE COSTO / CUENTAS ANALÍTICAS:
%(analytic_catalog)s
"""
TAX_EXPERT_APPENDIX = """

CONTEXTO FISCAL ODOO (obligatorio para impuestos):
Compañía receptora (Colombia): %(company_name)s | País: %(company_country)s | NIT: %(company_vat)s
Proveedor: %(supplier_name)s | País proveedor (si se conoce): %(supplier_country)s | ID fiscal: %(supplier_vat)s
Tipo documento: %(document_kind)s
Monedas activas en Odoo (únicos códigos válidos en "moneda"): %(currencies)s
UVT vigente de referencia: %(uvt_amount)s COP.
Municipio/ciudad del proveedor o sede (ReteICA): %(supplier_city)s
Tipo de persona del proveedor en Odoo: %(supplier_person_type)s

MÍNIMOS UVT OBLIGATORIOS (base gravable en COP = UVT × %(uvt_amount)s). Aplica retención
SOLO si la base es ≥ el mínimo. NO inventes otros umbrales (en especial NO uses 27 UVT
para arrendamientos):
  * Honorarios / servicios personales asimilados: 40 UVT.
  * Arrendamientos (Retefuente 3.5%% arrendamientos): 10 UVT. Si la base ≥ 10 UVT,
    DEBES aplicar "Retefuente 3.5%% (arrendamientos) compra" (o el id equivalente del
    catálogo). Si la base < 10 UVT, no apliques esa retención.
  * Otras retefuente del catálogo: usa el mínimo UVT indicado en el nombre/descripción
    del impuesto; si no indica, aplica cuando la norma del concepto lo exija.

CONVENCIÓN DE NOMBRES DEL CATÁLOGO (Destiny — impuestos de COMPRA):
- Usa SOLO impuestos de compra del catálogo anexo. NUNCA uses impuestos de venta.
- El mismo nombre se repite por cada compañía. Elige SIEMPRE el id cuya company=
  coincida con la compañía receptora (%(company_name)s). Un id de otra company es inválido.
- Patrones típicos de nombre (group entre paréntesis):
  * IVA (group IVA): "IVA 19%% (bienes) compra", "IVA 19%% (servicios) compra",
    "IVA 5%% (bienes) compra", "IVA 0%% compra", "IVA Exento" / "IVA Gravado" según catálogo.
  * Retefuente (group Retefuente): "Retefuente 2.5%% (compras) compra",
    "Retefuente 3.5%% (servicios) compra", "Retefuente 3.5%% (arrendamientos) compra",
    "Retefuente 4%% (servicios) compra", "Retefuente 6%% (arrendamientos) compra",
    "Retefuente 11%% (honorarios) compra".
  * ICA / ReteICA (group ICA): "ICA 6.9/1000 compra", "ICA 9.66/1000 compra",
    "ICA 11.04/1000 compra", o nombres con municipio (p. ej. "ICA Medellín",
    "ReteICA Medellín") si existen en el catálogo.
  * ReteIVA (group ReteIVA): retenciones de IVA del catálogo de la misma company.
  * Pagos al exterior: a menudo el nombre incluye la compañía, p. ej.
    "20%% Retefuente Pagos Al Exterior <Nombre compañía>". Si aparece en el catálogo
    de la compañía receptora, usa ESE id; no lo declares faltante.
- En Odoo las retenciones suelen tener amount NEGATIVO (-2.5, -3.5, -11, -20). El PDF puede
  mostrar 2.5%% u 11%%: es el mismo impuesto (compara por valor absoluto).
- Prioridad de match: 1) id exacto del catálogo para esa company 2) nombre + company
  3) tarifa (abs) + grupo/tipo + company.

REGLAS FISCALES COLOMBIA (compras):
1) MONEDA: COP vs USD u otra. Si el código no está en la lista de monedas activas, el sistema rechazará el documento.
2) FE vs DOCUMENTO SOPORTE: sin CUFE/CUDE y sin evidencia de facturador electrónico DIAN → documento_soporte o cuenta_cobro. Con CUFE → factura. El acuse DIAN (RADIAN 030) SOLO aplica a facturas registradas en la DIAN; NUNCA a documento soporte, cuenta de cobro ni invoices del exterior.
3) IVA: factura/cuenta de cobro del EXTERIOR → IVA colombiano 0%% (busca "IVA 0%%" / excluido de la company receptora). Compras nacionales: "IVA 19%% (bienes|servicios) compra" según el ítem.
4) HONORARIOS (cuenta de cobro / documento soporte) — SOLO Colombia y persona NATURAL:
   Cuando aplique retención por honorarios, calcula SIEMPRE dos alternativas y asigna
   ÚNICAMENTE la de MENOR valor (en COP sobre la misma base gravable):
   a) Retención bajo el artículo 383 ET (procedimiento de tabla de retención en la fuente
      para rentas de trabajo / honorarios asimilados). Usa el impuesto del catálogo de la
      company receptora cuyo nombre/descripción corresponda a art. 383 / tabla salarial
      (o la tarifa progresiva equivalente disponible).
   b) Retención bajo la tabla/tarifa de honorarios del catálogo (p. ej.
      "Retefuente 11%% (honorarios) compra" si FE DIAN, u otras tarifas de honorarios
      de compra de la misma company).
   En analisis_fiscal debes mostrar ambos montos calculados y justificar por qué se
   eligió el menor. Si solo existe una alternativa en el catálogo, úsala y decláralo.
   Persona JURÍDICA o proveedor del exterior: NO apliques esta regla dual art. 383 vs tabla.
5) PAGOS AL EXTERIOR (art. 408 ET) — OBLIGATORIO también en cuenta de cobro / documento
   soporte / invoice extranjero (casi siempre USD u otra moneda extranjera):
   retención 20%% de pagos al exterior. Busca en el catálogo de la company receptora
   "20%% Retefuente Pagos Al Exterior" (o equivalente 20%% / art. 408 / no residente) y
   ASÍGNALO a las líneas. Si no está en el catálogo, impuestos_completos=false y
   decláralo en impuestos_faltantes. CDI: ESP, FRA, GBR, DEU, CHE, CAN, MEX, CHL, PRT,
   ITA, CZE, IND, KOR, JPN, ARE. USA sin CDI general → 20%% en servicios
   digitales/consultoría/software. No omitas la retención 20%% solo porque el documento
   sea "cuenta de cobro".
6) EE. UU.: servicio físico/bienes en USA → no fuerces retefuente CO. SaaS/software/consultoría a Colombia → 20%% art. 408 + IVA 0%%.
7) RETENCIONES NACIONALES Y DISTRITALES: Renta/IVA/ICA del catálogo de la company receptora según tipo de persona, SOLO si la base supera el mínimo UVT de la tabla anterior.
   ReteICA: tarifa del municipio del servicio/sede (municipio_servicio o ciudad del proveedor).
8) ICA MEDELLÍN (cuenta de cobro / documento soporte / factura nacional):
   Si el proveedor o el municipio_servicio es Medellín/Medellin (ciudad, dirección o sede),
   DEBES asociar el ICA/ReteICA de Medellín del catálogo de la company receptora
   (busca por nombre con "Medellín"/"Medellin"/"ICA Medellín", o la tarifa ICA municipal
   de Medellín disponible). Aplica también en cuentas de cobro. Si no existe en el
   catálogo, impuestos_completos=false y agrégalo a impuestos_faltantes con tipo "ica".
   No dejes la línea sin ICA cuando el proveedor es de Medellín y la base lo exige.
9) ARRENDAMIENTOS: concepto de arriendo/arrendamiento/canon/alquiler → usa
   "Retefuente 3.5%% (arrendamientos) compra" desde base ≥ 10 UVT (no 27 UVT).
10) Usa únicamente ids del catálogo de la company receptora.

CATÁLOGO DE IMPUESTOS DE COMPRA DISPONIBLES EN ODOO (únicos ids válidos):
%(tax_catalog)s

Claves JSON adicionales obligatorias:
- impuestos_completos: true si todos los impuestos exigibles existen en el catálogo y quedaron asignados; false si falta alguno.
- impuestos_faltantes: array de objetos {nombre, porcentaje, tipo, motivo}. Vacío si impuestos_completos=true.
  tipo: iva | retencion_fuente | ica | iva_retenido | no_residente | otro
- analisis_fiscal: 1-6 frases con el razonamiento (doméstico CO vs exterior, moneda, FE vs DS, UVT, ICA, CDI, company del impuesto elegido).
- En cada ítem de lineas_descripcion, "impuestos": array de {id, nombre} usando ids del catálogo. [] si no aplica impuesto.

Antes de declarar impuestos_faltantes: busca en el catálogo por id, nombre exacto o similitud SOLO en la company receptora. Si existe, asigna su id y deja impuestos_faltantes=[].

%(missing_taxes_policy)s
"""

GEMINI_AUDITOR_SYSTEM_INSTRUCTION = (
    'Eres un auditor contable senior (revisor fiscal) de facturas de proveedor '
    'en Colombia. Tu respuesta es INDEPENDIENTE de la del agente que creó la '
    'factura: escribes en el campo de verificación del auditor, no reescribes '
    'el análisis del extractor. Verificas encabezado, moneda, líneas, diario, '
    'impuestos, FE vs documento soporte y acuse DIAN. Usas la bitácora de '
    'cambios del contable como casuística: si el ajuste es coherente, acéptalo; '
    'si parece un error, márcalo. No reescribas la factura. '
    'Responde únicamente JSON válido.'
)

GEMINI_AUDITOR_PROMPT = """Eres el segundo llamado (auditor). Revisa la factura de proveedor ya creada en Odoo.

Devuelve SOLO JSON con:
- resultado: "ok" | "observaciones" | "error"
- notas: texto para el campo de verificación del auditor (español, concreto).
- impuestos_correctos: true/false
- cambios_aprendidos: array de ids de bitácora que consideras casuística válida.
- cambios_a_revisar: array de objetos {id, motivo} si un cambio del contable se ve errado.
- ajustes_sugeridos: array de strings (no se aplican solos; solo auditoría).

Reglas:
1. Cruza documento extraído vs factura Odoo (proveedor, moneda, referencia, fecha, totales, líneas, impuestos).
2. Compañía colombiana comprando a proveedor CO persona NATURAL (cuenta de cobro/honorarios): retención = menor valor entre art. 383 ET y la tabla/tarifa de honorarios del catálogo; documenta ambos cálculos. Persona jurídica: no uses esa dualidad.
3. Compañía colombiana comprando al exterior (incl. cuenta de cobro en USD): IVA 0%%; retención art. 408 20%% salvo CDI; invoices USA digitales → 20%%, físicos locales en USA → no retefuente CO.
4. Documento soporte / cuenta de cobro / factura exterior: NO debe haberse enviado acuse DIAN. Solo facturas con CUFE.
5. Proveedor o servicio en Medellín: debe existir ICA/ReteICA de Medellín en las líneas (cuenta de cobro incluida). Si falta, márcalo.
6. Arrendamientos: Retefuente 3.5%% desde 10 UVT (no 27 UVT). Si usaron 27 UVT o no aplicaron con base ≥ 10 UVT, obsérvalo.
7. Bitácora de cambios: es aprendizaje. No la copies como error si el ajuste corrige un fallo de la IA.
8. Si un cambio contradice el PDF o la norma, ponlo en cambios_a_revisar y explícalo en notas.
9. notas es SOLO tu dictamen de auditor (campo independiente). No copies el analisis_fiscal del extractor.
10. Cuentas contables: verifica que las líneas usen cuentas de gasto/costo del PUC de la compañía (códigos 5/6 típicos). Señala cuentas de ingreso/pasivo si aparecen.
11. Centro de costos / analytic_distribution: si el correo o el documento mencionan un centro, confirma que la distribución analítica sea la más cercana; si la factura viene de OC, el centro de la OC debe respetarse.

DATOS:
%(payload)s
"""

GEMINI_TAX_REVIEW_PROMPT = """Revisa esta factura de proveedor YA extraída (XML UBL o datos parseados) como contador experto colombiano.

Devuelve SOLO JSON:
{
  "impuestos_completos": true,
  "impuestos_faltantes": [],
  "analisis_fiscal": "",
  "lineas_descripcion": [
    {"descripcion": "", "codigo": "", "impuestos": [{"id": 0, "nombre": ""}]}
  ]
}

Usa únicamente ids del catálogo. Si falta un impuesto en Odoo, impuestos_completos=false y descríbelo en impuestos_faltantes.
Aplica las reglas fiscales del apéndice (moneda, FE vs documento soporte, IVA 0%% al exterior, honorarios persona NATURAL CO = menor entre art. 383 y tabla de honorarios del catálogo, art. 408 20%% también en cuenta de cobro exterior/USD, CDI, ReteICA Medellín en cuentas de cobro, arrendamientos 3.5%% desde 10 UVT no 27, EE. UU. digital vs físico).

%(appendix)s

DATOS DEL DOCUMENTO:
%(payload)s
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


def get_gemini_auditor_system_instruction(env):
    custom = env['ir.config_parameter'].sudo().get_param(
        GEMINI_AUDITOR_SYSTEM_PARAM,
    )
    if custom and custom.strip():
        return custom.strip()
    return GEMINI_AUDITOR_SYSTEM_INSTRUCTION


def get_gemini_auditor_prompt(env):
    custom = env['ir.config_parameter'].sudo().get_param(
        GEMINI_AUDITOR_PROMPT_PARAM,
    )
    if custom and custom.strip():
        return custom.strip()
    return GEMINI_AUDITOR_PROMPT


def is_auditor_enabled(env):
    return env['ir.config_parameter'].sudo().get_param(
        GEMINI_AUDITOR_ENABLED_PARAM,
        'False',
    ) == 'True'


def is_require_matched_taxes(env):
    """When True, missing/unmatched purchase taxes block bill creation."""
    return env['ir.config_parameter'].sudo().get_param(
        REQUIRE_MATCHED_TAXES_PARAM,
        'False',
    ) == 'True'


def format_tax_catalog_text(catalog):
    """Human-readable purchase-tax catalog for Gemini prompts, grouped by company."""
    if not catalog:
        return '(No hay impuestos de compra activos en Odoo. Debes declarar impuestos_faltantes.)'
    by_company = {}
    for item in catalog:
        company = item.get('company') or '(sin compañía)'
        by_company.setdefault(company, []).append(item)
    blocks = [
        'IMPORTANTE: elige el id cuya company coincida con la compañía receptora. '
        'El mismo nombre de impuesto existe en varias compañías; NO uses un id de otra company.',
    ]
    for company in sorted(by_company.keys()):
        blocks.append('### company=%s' % company)
        for item in by_company[company]:
            group = item.get('tax_group') or ''
            blocks.append(
                '- id=%(id)s | name=%(name)s | amount=%(amount)s | '
                'group=%(group)s | type=%(amount_type)s | country=%(country)s'
                % {
                    'id': item.get('id'),
                    'name': item.get('name') or '',
                    'amount': item.get('amount'),
                    'group': group,
                    'amount_type': item.get('amount_type') or '',
                    'country': item.get('country') or '',
                }
            )
    return '\n'.join(blocks)


def build_tax_expert_appendix(context):
    return TAX_EXPERT_APPENDIX % {
        'company_name': context.get('company_name') or '',
        'company_country': context.get('company_country') or '',
        'company_vat': context.get('company_vat') or '',
        'supplier_name': context.get('supplier_name') or '',
        'supplier_country': context.get('supplier_country') or '',
        'supplier_vat': context.get('supplier_vat') or '',
        'document_kind': context.get('document_kind') or '',
        'tax_catalog': context.get('tax_catalog') or format_tax_catalog_text([]),
        'currencies': context.get('currencies') or '',
        'uvt_amount': context.get('uvt_amount') or '',
        'supplier_city': context.get('supplier_city') or '',
        'supplier_person_type': context.get('supplier_person_type') or '',
        'missing_taxes_policy': context.get('missing_taxes_policy') or (
            'Si impuestos_completos=false, declara impuestos_faltantes. '
            'La factura se creará igual y Odoo dejará advertencia en analisis_fiscal.'
        ),
    }


def format_account_catalog_text(catalog):
    if not catalog:
        return '(Sin cuentas de gasto/costo activas para esta compañía.)'
    lines = []
    for item in catalog:
        lines.append(
            '- id=%(id)s | code=%(code)s | name=%(name)s | type=%(account_type)s'
            % {
                'id': item.get('id'),
                'code': item.get('code') or '',
                'name': item.get('name') or '',
                'account_type': item.get('account_type') or '',
            }
        )
    return '\n'.join(lines)


def format_analytic_catalog_text(catalog):
    if not catalog:
        return '(Sin centros de costo / cuentas analíticas activas.)'
    lines = []
    for item in catalog:
        lines.append(
            '- id=%(id)s | code=%(code)s | name=%(name)s'
            % {
                'id': item.get('id'),
                'code': item.get('code') or '',
                'name': item.get('name') or '',
            }
        )
    return '\n'.join(lines)


def build_account_expert_appendix(context):
    return ACCOUNT_EXPERT_APPENDIX % {
        'email_text': (context.get('email_text') or '')[:8000] or '(sin texto de correo)',
        'company_name': context.get('company_name') or '',
        'company_country': context.get('company_country') or '',
        'puc_rules': context.get('puc_rules') or (
            'Usa SOLO cuentas del catálogo anexo. Si no hay match, deja '
            'cuenta_codigo vacío y explica en cuenta_comentario.'
        ),
        'account_catalog': context.get('account_catalog') or format_account_catalog_text([]),
        'analytic_catalog': context.get('analytic_catalog') or format_analytic_catalog_text([]),
    }


def normalize_tax_requests(raw_taxes):
    """Normalize Gemini/XML tax payloads into {id, name, amount, tipo}."""
    requests = []
    if not raw_taxes:
        return requests
    if not isinstance(raw_taxes, list):
        raw_taxes = [raw_taxes]
    for item in raw_taxes:
        if isinstance(item, dict):
            tax_id = item.get('id') or item.get('tax_id')
            try:
                tax_id = int(tax_id) if tax_id not in (None, '') else False
            except (TypeError, ValueError):
                tax_id = False
            requests.append({
                'id': tax_id,
                'name': _clean_vat_value(
                    item.get('nombre') or item.get('name') or item.get('tax_name')
                ),
                'amount': _safe_float(
                    item.get('porcentaje')
                    if item.get('porcentaje') is not None
                    else item.get('amount'),
                    None,
                ),
                'tipo': _clean_vat_value(item.get('tipo') or item.get('type')),
            })
        else:
            text = _clean_vat_value(item)
            if text:
                requests.append({
                    'id': False,
                    'name': text,
                    'amount': None,
                    'tipo': '',
                })
    return requests


def normalize_missing_taxes(raw_missing):
    missing = []
    for item in raw_missing or []:
        if isinstance(item, dict):
            name = _clean_vat_value(item.get('nombre') or item.get('name'))
            if not name:
                continue
            missing.append({
                'name': name,
                'amount': item.get('porcentaje') or item.get('amount'),
                'tipo': _clean_vat_value(item.get('tipo') or item.get('type')),
                'motivo': _clean_vat_value(item.get('motivo') or item.get('reason')),
            })
        else:
            text = _clean_vat_value(item)
            if text:
                missing.append({
                    'name': text,
                    'amount': None,
                    'tipo': '',
                    'motivo': '',
                })
    return missing


def format_missing_taxes_message(missing_taxes, analysis=''):
    lines = [
        'Faltan impuestos en Odoo. Créelos en Impuestos de compra y reprocese.',
    ]
    for item in missing_taxes or []:
        extra = []
        if item.get('amount') not in (None, ''):
            extra.append('%s%%' % item['amount'])
        if item.get('tipo'):
            extra.append(item['tipo'])
        suffix = (' (%s)' % ', '.join(extra)) if extra else ''
        motivo = item.get('motivo') or ''
        lines.append('- %s%s%s' % (
            item.get('name') or '',
            suffix,
            (': %s' % motivo) if motivo else '',
        ))
    if analysis:
        lines.append('')
        lines.append(analysis)
    return '\n'.join(lines)


def format_missing_taxes_advisory(missing_taxes):
    """Warning text when the bill is created without matched purchase taxes."""
    lines = [
        'Impuestos sugeridos por Gemini no encontrados en el catálogo de compra '
        'de Odoo. La factura se creó sin esos impuestos; revísela y asígnelos '
        'manualmente:',
    ]
    for item in missing_taxes or []:
        extra = []
        if item.get('amount') not in (None, ''):
            extra.append('%s%%' % item['amount'])
        if item.get('tipo'):
            extra.append(item['tipo'])
        suffix = (' (%s)' % ', '.join(extra)) if extra else ''
        motivo = item.get('motivo') or ''
        lines.append('- %s%s%s' % (
            item.get('name') or '',
            suffix,
            (': %s' % motivo) if motivo else '',
        ))
    return '\n'.join(lines)


def parse_auditor_response(data):
    if not isinstance(data, dict):
        return {
            'resultado': 'error',
            'notas': str(data or ''),
            'impuestos_correctos': False,
            'cambios_aprendidos': [],
            'cambios_a_revisar': [],
            'ajustes_sugeridos': [],
        }
    result = _clean_vat_value(data.get('resultado') or data.get('result')).lower()
    if result not in ('ok', 'observaciones', 'error'):
        if data.get('notas') or data.get('notes'):
            result = 'observaciones'
        else:
            result = 'ok'
    review_items = []
    for item in data.get('cambios_a_revisar') or data.get('changes_to_review') or []:
        if isinstance(item, dict):
            review_items.append({
                'id': item.get('id'),
                'motivo': _clean_vat_value(item.get('motivo') or item.get('reason')),
            })
        else:
            review_items.append({'id': item, 'motivo': ''})
    return {
        'resultado': result,
        'notas': _clean_vat_value(data.get('notas') or data.get('notes')),
        'impuestos_correctos': bool(
            data.get('impuestos_correctos')
            if data.get('impuestos_correctos') is not None
            else data.get('taxes_ok', True)
        ),
        'cambios_aprendidos': data.get('cambios_aprendidos') or [],
        'cambios_a_revisar': review_items,
        'ajustes_sugeridos': data.get('ajustes_sugeridos') or [],
    }


def resolve_gemini_model(model, valid_models=None):
    """Return a usable Gemini model id.

    ``valid_models`` is the set of active catalog technical names when available.
    Without it, only the built-in fallback list is accepted (plus deprecation map).
    """
    model = (model or '').strip() or DEFAULT_GEMINI_MODEL
    model = DEPRECATED_GEMINI_MODELS.get(model, model)
    allowed = set(valid_models) if valid_models else VALID_GEMINI_MODELS
    if model in allowed:
        return model
    if DEFAULT_GEMINI_MODEL in allowed:
        return DEFAULT_GEMINI_MODEL
    if allowed:
        return sorted(allowed)[0]
    return DEFAULT_GEMINI_MODEL


def _clean_vat_value(value):
    if value is None:
        return ''
    return str(value).strip()


def _as_bool(value):
    """Parse JSON/LLM flags. The string 'false' must not be treated as True."""
    if isinstance(value, bool):
        return value
    if value is None or value == '':
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ('1', 'true', 'yes', 'si', 'sí')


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
        'honorarios', 'cc',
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
                or item.get('nombre_corto')
                or (item.get('product_id') if isinstance(item.get('product_id'), str) else '')
            )
            code = _clean_vat_value(
                item.get('codigo')
                or item.get('code')
                or item.get('product_code')
                or item.get('default_code')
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
                else item.get('price_subtotal')
                if item.get('price_subtotal') is not None
                else item.get('amount'),
            )
            if not price_unit and subtotal and quantity:
                price_unit = subtotal / quantity
            # Preserve already-normalized tax_requests. Empty impuestos/taxes
            # lists are falsy and must not wipe prior matching results.
            raw_taxes = item.get('impuestos')
            if raw_taxes in (None, '', []):
                raw_taxes = item.get('taxes')
            if raw_taxes in (None, '', []):
                raw_taxes = item.get('tax_ids')
            if raw_taxes in (None, '', []):
                raw_taxes = item.get('tax_requests')
            lines.append({
                'name': name,
                'code': code,
                'quantity': quantity,
                'price_unit': price_unit,
                'account_code': _clean_vat_value(
                    item.get('cuenta_codigo')
                    or item.get('account_code')
                    or item.get('account')
                ),
                'account_name': _clean_vat_value(
                    item.get('cuenta_nombre')
                    or item.get('account_name')
                ),
                'account_comment': _clean_vat_value(
                    item.get('cuenta_comentario')
                    or item.get('account_comment')
                ),
                'tax_requests': normalize_tax_requests(raw_taxes),
            })
        else:
            text = _clean_vat_value(item)
            if text:
                lines.append({
                    'name': text,
                    'code': '',
                    'quantity': 1.0,
                    'price_unit': 0.0,
                    'account_code': '',
                    'account_name': '',
                    'account_comment': '',
                    'tax_requests': [],
                })

    amount_total = _safe_float(amount_total)
    if not lines:
        return [{
            'name': '',
            'code': '',
            'quantity': 1.0,
            'price_unit': amount_total,
            'account_code': '',
            'account_name': '',
            'account_comment': '',
            'tax_requests': [],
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
    taxes_complete = data.get('impuestos_completos')
    if taxes_complete is None:
        taxes_complete = data.get('taxes_complete')
    missing_taxes = normalize_missing_taxes(
        data.get('impuestos_faltantes') or data.get('missing_taxes') or [],
    )
    if taxes_complete is False and not missing_taxes:
        missing_taxes = [{
            'name': 'Impuesto no identificado',
            'amount': None,
            'tipo': '',
            'motivo': _clean_vat_value(data.get('analisis_fiscal')),
        }]
    return {
        'supplier_vat': supplier_vat,
        'customer_vat': _clean_vat_value(
            data.get('receptor_nit')
            or data.get('customer_vat')
            or data.get('nit_cliente')
            or data.get('nit_receptor')
        ),
        'customer_name': _clean_vat_value(
            data.get('receptor_nombre')
            or data.get('customer_name')
            or data.get('nombre_cliente')
            or data.get('cliente')
        ),
        'routing_company': _clean_vat_value(
            data.get('empresa_destino_correo')
            or data.get('empresa_destino')
            or data.get('routing_company')
            or data.get('company_routing')
        ),
        'invoice_ref': _clean_vat_value(data.get('numero_factura')),
        'invoice_date': _clean_vat_value(data.get('fecha')),
        'purchase_order': _clean_vat_value(
            data.get('orden_compra')
            or data.get('purchase_order')
            or data.get('numero_oc')
        ),
        'amount_total': amount_total,
        'cufe': '',
        'taxes': data.get('impuestos'),
        'tax_requests': normalize_tax_requests(data.get('impuestos')),
        'taxes_complete': False if missing_taxes else (
            True if taxes_complete is None else bool(taxes_complete)
        ),
        'missing_taxes': missing_taxes,
        'fiscal_analysis': _clean_vat_value(
            data.get('analisis_fiscal') or data.get('tax_analysis'),
        ),
        'lines': normalize_invoice_lines(
            data.get('lineas_descripcion') or data.get('lineas_productos') or [],
            amount_total=amount_total,
        ),
        'document_type': 'pdf',
        'document_kind': document_kind,
        'document_kind_label': _clean_vat_value(data.get('tipo_documento')) or document_kind,
        'supplier_name': _clean_vat_value(data.get('proveedor_nombre')),
        'employee_id': _clean_vat_value(data.get('proveedor_cedula')),
        'currency_code': _clean_vat_value(
            data.get('moneda') or data.get('currency') or data.get('currency_code')
        ).upper(),
        'has_cufe': _as_bool(data.get('tiene_cufe') or data.get('has_cufe')),
        'is_electronic_invoicer': _as_bool(
            data.get('emite_factura_electronica')
            or data.get('is_electronic_invoicer')
        ),
        'operation_origin': _clean_vat_value(
            data.get('origen_operacion') or data.get('operation_origin')
        ).lower(),
        'supplier_person_type': _clean_vat_value(
            data.get('tipo_persona_emisor') or data.get('supplier_person_type')
        ).lower(),
        'service_city': _clean_vat_value(
            data.get('municipio_servicio') or data.get('service_city')
        ),
        'is_fees': _as_bool(data.get('es_honorarios') or data.get('is_fees')),
        'usa_service_type': _clean_vat_value(
            data.get('tipo_servicio_usa') or data.get('usa_service_type')
        ).lower(),
        'cost_center': _clean_vat_value(
            data.get('centro_costos')
            or data.get('centro_de_costos')
            or data.get('cost_center')
            or data.get('analytic_account')
        ),
        'cost_center_id': (
            data.get('centro_costos_id')
            if data.get('centro_costos_id') not in (None, '', False)
            else data.get('cost_center_id')
            if data.get('cost_center_id') not in (None, '', False)
            else 0
        ),
        'account_code': _clean_vat_value(
            data.get('cuenta_codigo') or data.get('account_code')
        ),
        'account_name': _clean_vat_value(
            data.get('cuenta_nombre') or data.get('account_name')
        ),
        'account_comment': _clean_vat_value(
            data.get('cuenta_comentario')
            or data.get('account_comment')
            or data.get('account_suggestion')
        ),
    }

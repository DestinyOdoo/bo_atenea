{
    "name": "Factoring - Gestión de Cesión de Facturas",
    "summary": "Gestión del ciclo de vida de la cesión de derechos de cobro (factoring).",
    "description": """
Factoring - Cesión de Facturas
==============================
Permite:
- Seleccionar facturas por cobrar elegibles para factoring.
- Simular tasas de descuento, comisiones y fondos de reserva.
- Registrar la cesión/anticipo y generar los asientos contables asociados.
- Hacer seguimiento al estado de pago del cliente y liquidación del remanente.
    """,
    "author": "Destiny",
    "website": "https://destiny.co/",
    "category": "Accounting",
    "version": "17.0.1.0.0",
    "license": "OPL-1",
    "depends": [
        "base",
        "mail",
        "account",
        "account_accountant",
    ],
    "data": [
        "security/cf_factoring_security.xml",
        "security/ir.model.access.csv",
        "views/cf_factoring_views.xml",
        "views/cf_factoring_menus.xml",
    ],
    "application": True,
}


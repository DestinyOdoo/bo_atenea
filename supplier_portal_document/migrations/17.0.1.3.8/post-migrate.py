# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Mark existing portal registrations for signature workflow."""
    cr.execute("""
        UPDATE res_partner
           SET is_supplier_portal_registration = TRUE
         WHERE COALESCE(is_supplier_portal_registration, FALSE) = FALSE
           AND (
                supplier_registration_date IS NOT NULL
             OR supplier_registration_website_id IS NOT NULL
           )
    """)

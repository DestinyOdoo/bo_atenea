# -*- coding: utf-8 -*-


def migrate(cr, version):
    cr.execute("""
        UPDATE ir_model_fields
           SET translate = false
         WHERE model = 'res.partner'
           AND name = 'city'
           AND COALESCE(translate, false) = true
    """)

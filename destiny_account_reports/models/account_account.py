# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAccount(models.Model):
    _inherit = "account.account"

    transactional = fields.Boolean(
        string="Transactional",
        compute="_compute_transactional_from_code",
        store=True,
        help="Se marca automáticamente si el código tiene más de 6 dígitos."
    )
    level = fields.Selection(
        [
            ("class",      "Clase"),
            ("group",      "Grupo"),
            ("account",    "Cuenta"),
            ("subaccount", "Subcuenta"),
            ("auxiliar",   "Auxiliar"),
        ],
        string="Nivel",
        compute="_compute_level_from_code",
        store=True,
        help="Se calcula según la longitud de `code`:\n"
             "- 1 dígito → Clase\n"
             "- 2 dígitos → Grupo\n"
             "- 4 dígitos → Cuenta\n"
             "- 6 dígitos → Subcuenta\n"
             "- >6 dígitos → Auxiliar"
    )

    clase_id     = fields.Many2one(
        'account.account', string='Clase padre',
        compute='_compute_ancestros', store=True)
    grupo_id     = fields.Many2one(
        'account.account', string='Grupo padre',
        compute='_compute_ancestros', store=True)
    cuenta_id    = fields.Many2one(
        'account.account', string='Cuenta padre',
        compute='_compute_ancestros', store=True)
    subcuenta_id = fields.Many2one(
        'account.account', string='Subcuenta padre',
        compute='_compute_ancestros', store=True)
    last_structure_update = fields.Datetime(string="Última actualización jerárquica")

    @api.depends('code')
    def _compute_level_from_code(self):
        for rec in self:
            code = rec.code or ''
            ln = len(code)
            if ln == 1:
                rec.level = 'class'
            elif ln == 2:
                rec.level = 'group'
            elif ln == 4:
                rec.level = 'account'
            elif ln == 6:
                rec.level = 'subaccount'
            elif ln > 6:
                rec.level = 'auxiliar'
            else:
                rec.level = False

    @api.depends('code')
    def _compute_transactional_from_code(self):
        for rec in self:
            rec.transactional = bool(rec.code and len(rec.code) > 6)

    @api.depends('code', 'company_id')
    def _compute_ancestros(self):
        """
        No hay parent_id en account.account, así que buscamos
        cada nivel por prefijo de código dentro de la misma compañía.
        """
        for rec in self:
            code = rec.code or ''
            co   = rec.company_id.id
            Account = self.env['account.account']
            # Clase: primer dígito
            if len(code) >= 1:
                rec.clase_id = Account.search([
                    ('company_id','=',co),
                    ('code','=', code[:1])
                ], limit=1)
            else:
                rec.clase_id = False
            # Grupo: dos primeros dígitos
            if len(code) >= 2:
                rec.grupo_id = Account.search([
                    ('company_id','=',co),
                    ('code','=', code[:2])
                ], limit=1)
            else:
                rec.grupo_id = False
            # Cuenta: cuatro primeros dígitos
            if len(code) >= 4:
                rec.cuenta_id = Account.search([
                    ('company_id','=',co),
                    ('code','=', code[:4])
                ], limit=1)
            else:
                rec.cuenta_id = False
            # Subcuenta: seis primeros dígitos
            if len(code) >= 6:
                rec.subcuenta_id = Account.search([
                    ('company_id','=',co),
                    ('code','=', code[:6])
                ], limit=1)
            else:
                rec.subcuenta_id = False

    def action_calculate_structure(self):
        # Aquí llamas a tu lógica de reconstrucción jerárquica
        for record in self:
            record._compute_level_from_code()
            record._compute_transactional_from_code()
            # ... cualquier otra lógica
        self.write({'last_structure_update': fields.Datetime.now()})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Jerarquía actualizada',
                'type': 'success',
                'message': 'La jerarquía de cuentas se actualizó correctamente.',
                'sticky': False,
            }
        }
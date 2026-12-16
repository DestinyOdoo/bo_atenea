# -*- coding: utf-8 -*-
# models/pila_administradora.py

from odoo import models, fields, api


class PilaAFP(models.Model):
    """
    Administradoras de Fondos de Pensiones y Cesantías
    """
    _name = 'pila.afp'
    _description = 'Administradora de Pensión (AFP)'
    _order = 'name'
    
    code = fields.Char(
        string='Código',
        required=True,
        help='Código oficial de la AFP'
    )
    
    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    active = fields.Boolean(
        string='Activo',
        default=True
    )
    
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la AFP debe ser único')
    ]


class PilaEPS(models.Model):
    """
    Entidades Promotoras de Salud
    """
    _name = 'pila.eps'
    _description = 'Entidad Promotora de Salud (EPS)'
    _order = 'name'
    
    code = fields.Char(
        string='Código',
        required=True,
        help='Código oficial de la EPS'
    )
    
    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    active = fields.Boolean(
        string='Activo',
        default=True
    )
    
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la EPS debe ser único')
    ]


class PilaARL(models.Model):
    """
    Administradoras de Riesgos Laborales
    """
    _name = 'pila.arl'
    _description = 'Administradora de Riesgos Laborales (ARL)'
    _order = 'name'
    
    code = fields.Char(
        string='Código',
        required=True,
        help='Código oficial de la ARL'
    )
    
    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    active = fields.Boolean(
        string='Activo',
        default=True
    )
    
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la ARL debe ser único')
    ]


class PilaCCF(models.Model):
    """
    Cajas de Compensación Familiar
    """
    _name = 'pila.ccf'
    _description = 'Caja de Compensación Familiar (CCF)'
    _order = 'name'
    
    code = fields.Char(
        string='Código',
        required=True,
        help='Código oficial de la CCF'
    )
    
    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    active = fields.Boolean(
        string='Activo',
        default=True
    )
    
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la CCF debe ser único')
    ]

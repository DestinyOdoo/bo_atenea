# -*- coding: utf-8 -*-
# models/pila_export_record.py

from odoo import models, fields


class PilaExportRecord(models.Model):
    """
    Historial de archivos PILA generados
    Almacena los archivos generados para su descarga posterior
    """
    _name = 'pila.export.record'
    _description = 'Historial de Archivos PILA Generados'
    _order = 'date_generated desc'
    
    # ==================== CAMPOS ====================
    
    config_id = fields.Many2one(
        'pila.export.config',
        string='Configuración',
        required=True,
        ondelete='cascade',
        index=True
    )
    
    name = fields.Char(
        string='Nombre del Archivo',
        required=True,
        readonly=True
    )
    
    date_generated = fields.Datetime(
        string='Fecha de Generación',
        required=True,
        readonly=True,
        default=fields.Datetime.now
    )
    
    user_id = fields.Many2one(
        'res.users',
        string='Generado por',
        required=True,
        readonly=True,
        default=lambda self: self.env.user
    )
    
    file_data = fields.Binary(
        string='Archivo',
        required=True,
        readonly=True,
        attachment=True
    )
    
    file_name = fields.Char(
        string='Nombre',
        readonly=True
    )
    
    line_count = fields.Integer(
        string='Cantidad de Líneas',
        readonly=True
    )
    
    period = fields.Char(
        string='Período',
        readonly=True,
        help='Período en formato MM/YYYY'
    )
    
    company_id = fields.Many2one(
        related='config_id.company_id',
        string='Compañía',
        store=True,
        readonly=True
    )
    
    # ==================== ACCIONES ====================
    
    def action_download_file(self):
        """
        Acción para descargar el archivo generado
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/pila.export.record/{self.id}/file_data/{self.file_name}?download=true',
            'target': 'self',
        }

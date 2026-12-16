# models/payroll_bank_export_config.py
# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import base64
import io
import os
import tempfile
from datetime import datetime
from odoo.modules import get_module_path

try:
    import xlwt
except ImportError:
    xlwt = None

try:
    from PIL import Image
except ImportError:
    Image = None

class PayrollBankExportConfig(models.Model):
    _name = 'payroll.bank.export.config'
    _description = 'Configuración de Extracción de Pagos de Nómina'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    
    name = fields.Char(
        string='Número',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('Nuevo'),
        tracking=True
    )
    
    payslip_run_id = fields.Many2one(
        'hr.payslip.run',
        string='Lote de Nómina',
        required=True,
        states={'done': [('readonly', True)]},
        tracking=True,
        help='Seleccione el lote de nómina del cual extraer los pagos'
    )
    
    bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Cuenta Bancaria de Origen',
        required=True,
        states={'done': [('readonly', True)]},
        tracking=True,
        help='Cuenta bancaria de la compañía desde donde se realizarán los pagos'
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        required=True,
        readonly=True,
        default=lambda self: self.env.company
    )
    
    company_partner_id = fields.Many2one(
        'res.partner',
        string='Partner de la Compañía',
        related='company_id.partner_id',
        store=True
    )
    
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('preview', 'Previsualizado'),
        ('done', 'Generado')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    line_ids = fields.One2many(
        'payroll.bank.export.line',
        'config_id',
        string='Líneas de Previsualización',
        readonly=True
    )
    
    record_ids = fields.One2many(
        'payroll.bank.export.record',
        'config_id',
        string='Historial de Archivos Generados'
    )
    
    line_count = fields.Integer(
        string='Total de Líneas',
        compute='_compute_line_count',
        store=True
    )
    
    total_amount = fields.Float(
        string='Monto Total',
        compute='_compute_total_amount',
        store=True,
        digits='Payroll'
    )
    
    record_count = fields.Integer(
        string='Archivos Generados',
        compute='_compute_record_count'
    )
    
    payment_type = fields.Selection([
        ('bonus', 'Prima'),
        ('net_no_bonus', 'Neto sin prima'),
        ('full_net', 'Neto completo'),
        ('int_ces', 'Int. CESANTIAS')
    ], string='Tipo de Pago', 
       default='full_net', 
       required=True,
       tracking=True,
       readonly=False,
       states={'done': [('readonly', True)]})
    
    @api.depends('line_ids')
    def _compute_line_count(self):
        for record in self:
            record.line_count = len(record.line_ids)
    
    @api.depends('line_ids.amount')
    def _compute_total_amount(self):
        for record in self:
            record.total_amount = sum(record.line_ids.mapped('amount'))
    
    @api.depends('record_ids')
    def _compute_record_count(self):
        for record in self:
            record.record_count = len(record.record_ids)
    
    @api.onchange('company_id')
    def _onchange_company_id(self):
        if self.company_id:
            return {
                'domain': {
                    'bank_account_id': [
                        ('partner_id', '=', self.company_id.partner_id.id),
                        ('is_payroll_account', '=', True)
                    ]
                }
            }
        else:
            return {
                'domain': {
                    'bank_account_id': [('is_payroll_account', '=', True)]
                }
            }
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('Nuevo')) == _('Nuevo'):
                vals['name'] = self.env['ir.sequence'].next_by_code('payroll.bank.export.config') or _('Nuevo')
        return super().create(vals_list)
    
    def action_preview_payslips(self):
        """
        Botón: Previsualizar Nóminas
        Genera las líneas de previsualización a partir del lote de nómina seleccionado
        """
        self.ensure_one()
        
        if not self.payslip_run_id:
            raise UserError(_('Debe seleccionar un Lote de Nómina antes de previsualizar.'))
        
        if not self.bank_account_id:
            raise UserError(_('Debe seleccionar una Cuenta Bancaria de Origen antes de previsualizar.'))
        
        # Eliminar líneas anteriores si existen
        self.line_ids.unlink()
        
        # Obtener las nóminas del lote
        payslips = self.payslip_run_id.slip_ids.filtered(lambda p: p.state in ['done', 'verify'])
        
        if not payslips:
            raise UserError(_('No hay nóminas calculadas o confirmadas en el lote seleccionado.'))
        
        lines_to_create = []
        
        for payslip in payslips:
            employee = payslip.employee_id
            
            # Validar que el empleado tenga cuenta bancaria
            if not employee.bank_account_id:
                raise UserError(
                    _('El empleado %s no tiene una cuenta bancaria configurada.') % employee.name
                )
            
            amount = 0.0
            # Buscamos las líneas específicas por CÓDIGO (es más seguro que el nombre)
            # Ajusta 'NET' y 'PRIMA' según los códigos de tus reglas salariales
            
            line_neto = payslip.line_ids.filtered(lambda l: 'neto' in l.name.lower())
            line_prima = payslip.line_ids.filtered(lambda l: 'prima legal' in l.name.lower())
            line_int_ces = payslip.line_ids.filtered(lambda l: 'intereses de cesantias año anterior' in l.name.lower())
            
            neto_value = line_neto.total if line_neto else 0.0
            prima_value = line_prima.total if line_prima else 0.0
            int_ces_value = line_int_ces.total if line_int_ces else 0.0

            # Lógica según el campo payment_type
            if self.payment_type == 'bonus':
                amount = prima_value
                
            elif self.payment_type == 'net_no_bonus':
                # Neto menos la prima
                amount = neto_value - prima_value
                
            elif self.payment_type == 'full_net':
                # Neto completo
                amount = neto_value

            elif self.payment_type == 'int_ces':
                # Int. CESANTIAS
                amount = int_ces_value

            if not amount and self.payment_type != 'full_net':
                continue
            elif not amount:
                raise UserError(
                    _('No se encontró la línea de Neto en la nómina del empleado %s.') % employee.name
                )
            # Validar código bancario
            if not employee.bank_account_id.bank_id.bank_code:
                raise UserError(
                    _('El banco "%s" del empleado %s no tiene configurado el código bancario.') 
                    % (employee.bank_account_id.bank_id.name, employee.name)
                )
            
            # Determinar tipo de cuenta
            account_type = 'CH'  # Por defecto Cuenta de Ahorros
            
            lines_to_create.append({
                'config_id': self.id,
                'employee_id': employee.id,
                'identification': employee.identification_id or '',
                'beneficiary_name': employee.name,
                'account_type': account_type,
                'account_number': employee.bank_account_id.acc_number,
                'bank_code': employee.bank_account_id.bank_id.bank_code,
                'amount': amount,
                'concept': 'Nomina',
                'email': employee.work_email or '',
            })
        
        # Crear todas las líneas
        self.env['payroll.bank.export.line'].create(lines_to_create)
        
        # Cambiar estado a previsualizado
        self.state = 'preview'
        
        # Invalidar cache para forzar recarga
        self.invalidate_recordset()
        
        # Mensaje de confirmación
        self.message_post(
            body=_('Previsualización generada exitosamente: %d empleados procesados.') % len(lines_to_create)
        )
        
        # Retornar acción que recarga el formulario
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def action_generate_payment_file(self):
        """
        Botón: Generar Archivo de Pago
        Crea el archivo Excel XLS con el formato bancario y lo guarda en el historial
        """
        self.ensure_one()
        
        if not xlwt:
            raise UserError(_('La librería xlwt no está instalada. Por favor, instálela usando: pip install xlwt'))
        
        if not self.line_ids:
            raise UserError(_('No hay líneas de previsualización. Debe ejecutar "Previsualizar Nóminas" primero.'))
        
        # Crear el archivo Excel en memoria
        output = io.BytesIO()
        workbook = xlwt.Workbook(encoding='utf-8')
        worksheet = workbook.add_sheet('Pagos')

        # Color personalizado gris claro RGB(238, 237, 238) para filas pares
        xlwt.add_palette_colour("light_grey_cert", 0x21)
        workbook.set_colour_RGB(0x21, 238, 237, 238)
        
        # Definir formatos usando easyxf
        title_format = xlwt.easyxf(
            'font: name Calibri, height 560, bold on, color dark_blue;'
            'align: horiz left, vert center;'
        )
        
        header_format = xlwt.easyxf(
            'font: bold on, color dark_blue;'
            'pattern: pattern solid, fore_colour pale_blue;'
            'borders: left thin, right thin, top thin, bottom thin;'
            'align: horiz center, vert center, wrap on;'
        )
        
        # Formato para filas pares (gris claro RGB 238,237,238)
        cell_format_even = xlwt.easyxf(
            'pattern: pattern solid, fore_colour light_grey_cert;'
            'borders: left thin, right thin, top thin, bottom thin;'
            'align: horiz left, vert center;'
        )
        
        # Formato para filas impares (blanco)
        cell_format_odd = xlwt.easyxf(
            'borders: left thin, right thin, top thin, bottom thin;'
            'align: horiz left, vert center;'
        )
        
        # Formato numérico para filas pares
        number_format_even = xlwt.easyxf(
            'pattern: pattern solid, fore_colour light_grey_cert;'
            'borders: left thin, right thin, top thin, bottom thin;'
            'align: horiz right, vert center;',
            num_format_str='$#,##0'
        )
        
        # Formato numérico para filas impares
        number_format_odd = xlwt.easyxf(
            'borders: left thin, right thin, top thin, bottom thin;'
            'align: horiz right, vert center;',
            num_format_str='$#,##0'
        )
        
        # Escribir título fusionando celdas A1:B9
        worksheet.write_merge(0, 8, 0, 1, 'Masivo ACH', title_format)
        
        # Intentar insertar logo (xlwt solo soporta BMP 24-bit; PNG se convierte con PIL si está disponible)
        temp_bmp_path = None
        try:
            module_path = get_module_path('payroll_bank_export')
            logo_path = os.path.join(module_path, 'static', 'description', 'logo_alianza.png')
            if os.path.exists(logo_path) and xlwt:
                if Image is not None:
                    # Convertir PNG a BMP 24-bit; fondo blanco donde había transparencia (evita recuadro negro)
                    with Image.open(logo_path) as img:
                        if img.mode in ('RGBA', 'LA', 'P'):
                            background = Image.new('RGB', img.size, (255, 255, 255))
                            if img.mode == 'P':
                                img = img.convert('RGBA')
                            if img.mode in ('RGBA', 'LA'):
                                background.paste(img, mask=img.split()[-1])  # alpha como máscara
                                img_rgb = background
                            else:
                                img_rgb = img.convert('RGB')
                        else:
                            img_rgb = img.convert('RGB')
                        fd, temp_bmp_path = tempfile.mkstemp(suffix='.bmp')
                        os.close(fd)
                        img_rgb.save(temp_bmp_path, 'BMP')
                    worksheet.insert_bitmap(temp_bmp_path, 1, 5, scale_x=0.4, scale_y=0.4)  # F2: row 1, col 5
                else:
                    # Sin PIL: usar logo en BMP si existe en el mismo directorio
                    logo_bmp_path = os.path.join(module_path, 'static', 'description', 'logo_alianza.bmp')
                    if os.path.exists(logo_bmp_path):
                        worksheet.insert_bitmap(logo_bmp_path, 1, 5, scale_x=0.4, scale_y=0.4)  # F2: row 1, col 5
        except Exception:
            pass
        finally:
            if temp_bmp_path and os.path.exists(temp_bmp_path):
                try:
                    os.unlink(temp_bmp_path)
                except OSError:
                    pass
        
        # Ajustar ancho de columnas (en unidades de 1/256 del ancho de carácter)
        worksheet.col(0).width = 256 * 18  # Cuenta Origen
        worksheet.col(1).width = 256 * 15  # Subcuenta
        worksheet.col(2).width = 256 * 30  # Id Destino
        worksheet.col(3).width = 256 * 13  # Beneficiario
        worksheet.col(4).width = 256 * 18  # Tipo Cuenta
        worksheet.col(5).width = 256 * 16  # Cuenta Destino
        worksheet.col(6).width = 256 * 15  # Código Entidad
        worksheet.col(7).width = 256 * 15  # Valor
        worksheet.col(8).width = 256 * 15  # Concepto
        worksheet.col(9).width = 256 * 30  # Correo
        
        # Ajustar altura de las filas 1-9 (altura en unidades de 1/20 de punto)
        for row in range(0, 9):
            worksheet.row(row).height_mismatch = True
            worksheet.row(row).height = 20 * 20  # 20 puntos
        
        # Escribir encabezados en la fila 10 (índice 9)
        headers = [
            'Cuenta Origen',
            'Subcuenta',
            'Id Destino',
            'Beneficiario',
            'Tipo Cuenta',
            'Cuenta Destino',
            'Código Entidad',
            'Valor',
            'Concepto',
            'Correo'
        ]
        
        for col, header in enumerate(headers):
            worksheet.write(9, col, header, header_format)
        
        # Ajustar altura de la fila de encabezados
        worksheet.row(9).height_mismatch = True
        worksheet.row(9).height = 30 * 20  # 30 puntos
        
        # Escribir datos a partir de la fila 11 (índice 10)
        row = 10
        row_number = 0  # Para alternar colores
        
        for line in self.line_ids:
            # Determinar si es fila par o impar
            is_even = (row_number % 2 == 0)
            cell_fmt = cell_format_even if is_even else cell_format_odd
            number_fmt = number_format_even if is_even else number_format_odd
            
            # Columna A: Cuenta Origen
            worksheet.write(row, 0, line.source_account or '', cell_fmt)
            # Columna B: Subcuenta
            worksheet.write(row, 1, '', cell_fmt)
            # Columna C: Id Destino
            worksheet.write(row, 2, line.identification or '', cell_fmt)
            # Columna D: Beneficiario
            worksheet.write(row, 3, line.beneficiary_name or '', cell_fmt)
            # Columna E: Tipo Cuenta
            worksheet.write(row, 4, line.account_type or '', cell_fmt)
            # Columna F: Cuenta Destino
            worksheet.write(row, 5, line.account_number or '', cell_fmt)
            # Columna G: Código Entidad
            worksheet.write(row, 6, line.bank_code or '', cell_fmt)
            # Columna H: Valor
            worksheet.write(row, 7, line.amount, number_fmt)
            # Columna I: Concepto
            worksheet.write(row, 8, line.concept or '', cell_fmt)
            # Columna J: Correo
            worksheet.write(row, 9, line.email or '', cell_fmt)
            
            row += 1
            row_number += 1
        
        # Guardar el workbook en el buffer
        workbook.save(output)
        output.seek(0)
        file_data = base64.b64encode(output.read())
        output.close()
        
        # Generar nombre del archivo con extensión .xls
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        file_name = f'Pagos_Nomina_{self.name.replace("/", "-")}_{timestamp}.xls'
        
        # Crear registro en el historial
        record_vals = {
            'config_id': self.id,
            'name': file_name,
            'date_generated': fields.Datetime.now(),
            'user_id': self.env.user.id,
            'file_data': file_data,
            'file_name': file_name,
            'line_count': len(self.line_ids),
            'total_amount': self.total_amount,
        }
        
        record = self.env['payroll.bank.export.record'].create(record_vals)
        
        # Cambiar estado a generado
        self.state = 'done'
        
        # Invalidar cache para forzar recarga
        self.invalidate_recordset()
        
        # Mensaje de confirmación
        self.message_post(
            body=_('Archivo de pago generado exitosamente: %s') % file_name
        )
        
        # Descargar el archivo automáticamente
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/payroll.bank.export.record/{record.id}/file_data/{file_name}?download=true',
            'target': 'new',
        }
    
    def action_reset_to_draft(self):
        """
        Volver a Borrador
        """
        self.ensure_one()
        self.state = 'draft'
        self.line_ids.unlink()
        
        # Invalidar cache para forzar recarga
        self.invalidate_recordset()
        
        # Retornar acción que recarga el formulario
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

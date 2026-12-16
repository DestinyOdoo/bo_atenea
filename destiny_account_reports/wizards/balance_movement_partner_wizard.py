# -*- coding: utf-8 -*-
import io
import base64
import pandas as pd
from odoo import models, fields, api, _
from datetime import datetime, timedelta
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta
import logging
_logger = logging.getLogger(__name__)


class MovementByPartnerWizard(models.TransientModel):
    _name = 'movement.by.partner.wizard'
    _description = 'Reporte auxiliar de terceros'

    date_from = fields.Date(string='Desde', required=True, default=fields.Date.context_today)
    date_to = fields.Date(string='Hasta', required=True, default=fields.Date.context_today)
    company_ids = fields.Many2many(
        comodel_name='res.company',
        string='Compañías',
        default=lambda self: self.env.company,
        required=True
    )
    partner_ids = fields.Many2many(
        comodel_name='res.partner',
        string='Terceros'
    )
    account_ids = fields.Many2many(
        comodel_name='account.account',
        string='Cuentas contables'
    )
    file_data = fields.Binary(string="Archivo", readonly=True)
    file_name = fields.Char(string="Nombre archivo", readonly=True)

    def action_generate_report(self):
        self.ensure_one()
        dt0 = self.date_from
        dt1 = self.date_to

        if (self.date_to - self.date_from).days > 366:
            raise UserError(
                "⚠️ El rango de fechas no puede ser mayor a 1 año, "
                "por motivos de rendimiento del sistema."
            )

        # Detectar si es inicio de año para cuentas resultado/off_balance
        is_start_of_year = self.date_from.day == 1 and self.date_from.month == 1
        start_of_year = self.date_from.replace(month=1, day=1) - relativedelta(days=1)



        # Buscar movimientos del periodo
        domain = [
            ('company_id', 'in', self.company_ids.ids),
            ('date', '>=', dt0),
            ('date', '<=', dt1),
            ('move_id.state', '=', 'posted'),
        ]
        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))
        if self.account_ids:
            domain.append(('account_id', 'in', self.account_ids.ids))

        lines = self.env['account.move.line'].search(domain, order="partner_id, account_id, date, id")

        # Buscar movimientos previos al periodo (saldos iniciales)
        domain_ini = [
            ('company_id', 'in', self.company_ids.ids),
            ('date', '<', dt0),
            ('move_id.state', 'in', ('draft','posted')),
        ]
        if self.partner_ids:
            domain_ini.append(('partner_id', 'in', self.partner_ids.ids))
        if self.account_ids:
            domain_ini.append(('account_id', 'in', self.account_ids.ids))
        lines_ini = self.env['account.move.line'].search(domain_ini)

        # Buscar movimientos previos al periodo cuando no inicia en el primer día del año (saldos iniciales)
        domain_ini_dif = [
            ('company_id', 'in', self.company_ids.ids),
            ('date', '<', dt0),
            ('date', '>', start_of_year),
            ('move_id.state', 'in', ('draft','posted')),
        ]
        if self.partner_ids:
            domain_ini_dif.append(('partner_id', 'in', self.partner_ids.ids))
        if self.account_ids:
            domain_ini_dif.append(('account_id', 'in', self.account_ids.ids))
        lines_ini_dif = self.env['account.move.line'].search(domain_ini_dif)

        # Tipos de cuenta a forzar en cero SOLO al inicio de año
        tipos_cuenta_en_cero = {
            'income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost', 'off_balance'
        }
        # Diccionario rápido de tipo de cuenta por ID
        account_type_map = {}
        if self.account_ids:
            accounts_to_check = self.account_ids
        else:
            accounts_to_check = self.env['account.account'].search([('company_id', 'in', self.company_ids.ids)])
        for acct in accounts_to_check:
            account_type_map[acct.id] = acct.account_type

        # Calcular saldo inicial por (partner, account)
        saldo_ini_map = {}
        for l in lines_ini:
            key = (l.partner_id.id, l.account_id.id)
            saldo_ini_map.setdefault(key, 0.0)
            saldo_ini_map[key] += l.debit - l.credit

        # Calcular saldo inicial por (partner, account) cuando es diferente del 1 de enero
        saldo_ini_dif_map = {}
        for l in lines_ini_dif:
            key = (l.partner_id.id, l.account_id.id)
            saldo_ini_dif_map.setdefault(key, 0.0)
            saldo_ini_dif_map[key] += l.debit - l.credit

        # Agrupar líneas por (partner, account)
        from collections import defaultdict
        agrupado = defaultdict(list)
        for l in lines:
            key = (l.partner_id.id, l.account_id.id)
            agrupado[key].append(l)

        all_keys = set(agrupado.keys()) | set(saldo_ini_map.keys())
        all_keys_dif = set(agrupado.keys()) | set(saldo_ini_dif_map.keys())
        rows = []
        for key in sorted(all_keys):
            partner_id, account_id = key
            partner = self.env['res.partner'].browse(partner_id)
            account = self.env['account.account'].browse(account_id)
            acct_type = account_type_map.get(account_id, account.account_type)
            saldo_ini = saldo_ini_map.get(key, 0.0)
            saldo_ini_dif = saldo_ini_dif_map.get(key, 0.0)
            # Forzar saldo inicial a cero si es cuenta de resultado/off_balance SOLO si inicia año
            if acct_type in tipos_cuenta_en_cero and is_start_of_year:
                saldo_ini = 0.0
            elif acct_type in tipos_cuenta_en_cero:
                saldo_ini = saldo_ini_dif
            saldo_acumulado = saldo_ini

            # Fila de saldo inicial
            rows.append({
                'Identificación': partner.vat or '',
                'Suc': partner.ref or '',
                'Nombre tercero': partner.name or '',
                'Código contable': account.code or '',
                'Cuenta contable': account.name or '',
                'Comprobante': "Balance inicial",
                'Fecha elaboración': dt0.strftime('%d/%m/%Y'),
                'Saldo inicial': saldo_ini if saldo_ini else '',
                'Débito': '',
                'Crédito': '',
                'Saldo Movimiento': saldo_acumulado,
            })

            # Movimientos del rango
            for line in agrupado.get(key, []):
                saldo_acumulado += line.debit - line.credit
                rows.append({
                    'Identificación': partner.vat or '',
                    'Suc': partner.ref or '',
                    'Nombre tercero': partner.name or '',
                    'Código contable': account.code or '',
                    'Cuenta contable': account.name or '',
                    'Comprobante': line.move_id.name,
                    'Fecha elaboración': line.date.strftime('%d/%m/%Y'),
                    'Saldo inicial': '',  # Solo en la fila balance inicial
                    'Débito': line.debit,
                    'Crédito': line.credit,
                    'Saldo Movimiento': saldo_acumulado,
                })

        # Construir DataFrame
        df = pd.DataFrame(rows)
        cols = [
            'Identificación', 'Suc', 'Nombre tercero',
            'Código contable', 'Cuenta contable',
            'Comprobante', 'Fecha elaboración',
            'Saldo inicial', 'Débito', 'Crédito', 'Saldo Movimiento'
        ]
        if not df.empty:
            df = df[cols]
        else:
            df = pd.DataFrame(columns=cols)

        # Generar Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='AuxiliarPorTercero', startrow=5)
            wb = writer.book
            ws = writer.sheets['AuxiliarPorTercero']

            banner = wb.add_format({'bold': True, 'font_color': '#FFFFFF', 'bg_color': '#2196F3', 'align': 'center', 'font_size': 14})
            info = wb.add_format({'font_color': '#FFFFFF', 'bg_color': '#2196F3', 'align': 'center', 'font_size': 11})
            header = wb.add_format({'bold': True, 'bg_color': '#FFD966', 'border': 1, 'align': 'center'})
            money = wb.add_format({'num_format': '#,##0.00', 'border': 1})
            default = wb.add_format({'border': 1})
            date_fmt = wb.add_format({'num_format': 'dd/mm/yyyy', 'border': 1})

            def col_letter(index):
                result = ''
                while index >= 0:
                    result = chr(index % 26 + 65) + result
                    index = index // 26 - 1
                return result

            last_col_letter = col_letter(len(df.columns) - 1)
            company_names = ', '.join(
                self.company_ids.mapped(lambda c: f"{c.name} - {c.vat or 'N/A'}")
            )
            ws.merge_range(f'A1:{last_col_letter}1', 'Reporte auxiliar de terceros', banner)
            ws.merge_range(f'A2:{last_col_letter}2', f'Compañía(s): {company_names}', info)
            ws.merge_range(f'A3:{last_col_letter}3', f"Del {dt0.strftime('%d/%m/%Y')} al {dt1.strftime('%d/%m/%Y')}", info)
            ws.autofilter(f"A6:{last_col_letter}6")
            for col, name in enumerate(df.columns):
                ws.write(5, col, name, header)
                ws.set_column(col, col, 18)
            for i, row in df.iterrows():
                for j, val in enumerate(row):
                    col_name = df.columns[j]
                    if isinstance(val, (int, float)):
                        fmt = money
                    elif col_name == 'Fecha elaboración':
                        fmt = date_fmt
                    else:
                        fmt = default
                    ws.write(i + 6, j, val, fmt)

        output.seek(0)
        self.file_data = base64.b64encode(output.read())
        self.file_name = f"reporte_auxiliar_terceros_{dt0}_{dt1}.xlsx"

        return {
            'type': 'ir.actions.act_url',
            'url': f"/web/content?model={self._name}&id={self.id}&field=file_data&filename={self.file_name}&download=true",
            'target': 'self',
        }

# -*- coding: utf-8 -*-
import io
import base64
import pandas as pd
import logging
from collections import defaultdict
from odoo import api, fields, models
from odoo.exceptions import UserError
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)


class BalanceByPartnerWizard(models.TransientModel):
    _name = 'destiny.balance.by.partner.wizard'
    _description = 'Wizard para Reporte de Balance por tercero'

    company_ids = fields.Many2many(
        'res.company', string='Compañías',
        required=True,
        default=lambda self: self.env.company.ids
    )
    date_from = fields.Date(string='Fecha inicio', required=True)
    date_to = fields.Date(string='Fecha fin', required=True)

    file_data = fields.Binary(string="Archivo Excel", readonly=True)
    file_name = fields.Char(string="Nombre de archivo", readonly=True)

    def action_generate_report(self):
        self.ensure_one()
        dt0, dt1 = self.date_from, self.date_to

        # --- Validación de rango máximo 1 año ---
        if (dt1 - dt0).days > 366:
            raise UserError(
                "⚠️ El rango de fechas no puede ser mayor a 1 año, "
                "por motivos de rendimiento del sistema."
            )

        comps = tuple(self.company_ids.ids)
        _logger.info(
            "▶️ Iniciando reporte – Compañías %s • %s → %s",
            self.company_ids.mapped('name'), dt0, dt1
        )

        Account = self.env['account.account']
        cuentas = Account.search([('company_id', 'in', comps)])

        cr = self.env.cr

        is_start_of_year = self.date_from.day == 1 and self.date_from.month == 1
        start_of_year = self.date_from.replace(month=1, day=1)

        # 1) Saldos iniciales por cuenta y partner
        cr.execute("""
            SELECT company_id, account_id, partner_id,
                COALESCE(SUM(debit - credit), 0.0)
            FROM account_move_line
            WHERE date < %s AND company_id IN %s
            AND parent_state != 'cancel'
            GROUP BY company_id, account_id, partner_id
        """, (dt0, comps))
        inicio = {(c, a, p): v for c, a, p, v in cr.fetchall()}

        # 1.1) Saldos iniciales por cuenta y partner desde el inicio del año
        cr.execute("""
            SELECT company_id, account_id, partner_id,
                COALESCE(SUM(debit - credit), 0.0)
            FROM account_move_line
            WHERE date >= %s AND date < %s AND company_id IN %s
            AND parent_state != 'cancel'
            GROUP BY company_id, account_id, partner_id
        """, (start_of_year, dt0, comps))
        inicio_year = {(c, a, p): v for c, a, p, v in cr.fetchall()}

        # 2) Saldo inicial por cuenta (sin partner)
        cr.execute("""
            SELECT company_id, account_id,
                COALESCE(SUM(debit - credit), 0.0)
            FROM account_move_line
            WHERE date < %s AND company_id IN %s AND partner_id IS NULL
            AND parent_state != 'cancel'
            GROUP BY company_id, account_id
        """, (dt0, comps))
        saldo_sin_tercero = {(c, a): v for c, a, v in cr.fetchall()}

        # 3) Movimientos del periodo
        cr.execute("""
            SELECT company_id, account_id, partner_id,
                COALESCE(SUM(debit),0.0), COALESCE(SUM(credit),0.0)
            FROM account_move_line
            WHERE date >= %s AND date <= %s AND company_id IN %s
            AND parent_state != 'cancel'
            GROUP BY company_id, account_id, partner_id
        """, (dt0, dt1, comps))
        mov = {(c, a, p): (d, c_) for c, a, p, d, c_ in cr.fetchall()}

        # 4) Cuentas resultado/off-balance para saldo inicial en cero solo si inicia año
        resultado_types = {
            'income', 'income_other', 'expense', 'expense_depreciation',
            'expense_direct_cost', 'off_balance'
        }

        all_keys = set(inicio.keys()) | set(mov.keys())
        detalle = []
        Partner = self.env['res.partner']
        asignado_sin_tercero = {}

        for (c_id, a_id, p_id) in sorted(all_keys, key=lambda x: (x[0], x[1], (x[2] is None, x[2] or 0))):
            acct = cuentas.filtered(lambda r: r.id == a_id)
            if not acct:
                continue
            account_type = acct.account_type
            s0 = inicio.get((c_id, a_id, p_id), 0.0)
            # Si es resultado/off_balance y la fecha es 01-01, saldo inicial en cero
            if account_type in resultado_types and is_start_of_year:
                s0 = 0.0
            elif account_type in resultado_types:
                s0 = inicio_year.get((c_id, a_id, p_id), 0.0)
            # Sumar saldo_sin_tercero SOLO al primer partner que tenga movimientos (si no es resultado/off_balance)
            elif p_id and saldo_sin_tercero.get((c_id, a_id), 0.0) != 0.0 and (c_id, a_id) not in asignado_sin_tercero:
                s0 += saldo_sin_tercero[(c_id, a_id)]
                asignado_sin_tercero[(c_id, a_id)] = True

            d0, c0 = mov.get((c_id, a_id, p_id), (0.0, 0.0))
            sf = s0 + d0 - c0
            detalle.append({
                'level_code':    acct.level,
                'Nivel':         dict(acct._fields['level'].selection)[acct.level],
                'Transaccional': "Sí" if acct.transactional else "No",
                'code':          acct.code,
                'account_name':  acct.name,
                'partner':       Partner.browse(p_id).name or "",
                'identification':Partner.browse(p_id).vat or "",
                'company_name':  self.env['res.company'].browse(c_id).name,
                'saldo_ini':     s0,
                'debito':        d0,
                'credito':       c0,
                'saldo_fin':     sf,
            })

        # 4b) Agregados por prefijo (todos los niveles posibles según los códigos presentes)
        longitudes = set()
        for r in detalle:
            code = r['code']
            for L in range(1, len(code)):
                longitudes.add(L)
        longitudes = sorted(longitudes)

        agg = defaultdict(lambda: {
            'saldo_ini': 0, 'debito': 0, 'credito': 0, 'saldo_fin': 0
        })
        for row in detalle:
            code = row['code']
            for L in longitudes:
                if len(code) > L:
                    key = (L, code[:L])
                    agg[key]['saldo_ini'] += row['saldo_ini']
                    agg[key]['debito']    += row['debito']
                    agg[key]['credito']   += row['credito']
                    agg[key]['saldo_fin'] += row['saldo_fin']

        # 5) Construir jerarquía intercalada y ORDENADA correctamente (por número, no alfabético)
        def cuenta_sort_key(codigo):
            tramos = []
            i = 0
            while i < len(codigo):
                tramos.append(int(codigo[i:i+2]))
                i += 2
            return tramos + [0] * 10  # padding

        orden_aux = sorted({r['code'] for r in detalle}, key=cuenta_sort_key)
        jerarquia = []

        map_lvl = {
            1: 'class', 2: 'group', 4: 'account', 6: 'subaccount', 8: 'auxiliar', 10: 'auxiliar'
        }
        AccountLevel = Account._fields['level'].selection

        for code in orden_aux:
            # filas padre (agregados)
            for L in longitudes:
                key = (L, code[:L])
                if len(code) > L and key in agg:
                    parent = cuentas.filtered(lambda a: a.code == code[:L])[:1]
                    lvl_name = map_lvl.get(L, 'auxiliar')  # Si no existe, marca como auxiliar
                    jerarquia.append({
                        'level_code':    lvl_name,
                        'Nivel':         dict(AccountLevel).get(lvl_name, lvl_name.title()),
                        'Transaccional': "Sí" if parent and parent.transactional else "No",
                        'code':          code[:L],
                        'account_name':  parent.name if parent else "",
                        'partner':       "",
                        'company_name':  "",
                        'saldo_ini':     agg[key]['saldo_ini'],
                        'debito':        agg[key]['debito'],
                        'credito':       agg[key]['credito'],
                        'saldo_fin':     agg[key]['saldo_fin'],
                    })
            # filas detalle (terceros)
            for r in detalle:
                if r['code'] == code:
                    jerarquia.append(r)

        # --- DataFrame seguro (descarga aunque no haya datos) ---
        cols = [
            "Nivel", "Transaccional", "Código cuenta contable",
            "Nombre cuenta contable", "Nombre tercero", "Identificación", "Compañía",
            "Saldo inicial", "Movimiento débito",
            "Movimiento crédito", "Saldo final"
        ]
        rename_map = {
            'code':          'Código cuenta contable',
            'account_name':  'Nombre cuenta contable',
            'partner':       'Nombre tercero',
            'identification':'Identificación',
            'company_name':  'Compañía',
            'saldo_ini':     'Saldo inicial',
            'debito':        'Movimiento débito',
            'credito':       'Movimiento crédito',
            'saldo_fin':     'Saldo final',
        }
        if jerarquia:
            df = pd.DataFrame(jerarquia)
            df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
            for col in cols:
                if col not in df.columns:
                    df[col] = 0.0 if col in ['Saldo inicial', 'Movimiento débito', 'Movimiento crédito', 'Saldo final'] else ''
            df = df[cols]
        else:
            df = pd.DataFrame(columns=cols)

        # --- Excel y salida idéntica ---
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='BalancePorTercero', startrow=5)
            wb = writer.book
            ws = writer.sheets['BalancePorTercero']

            # formatos institucionales
            h_blue = wb.add_format({
                'bold': True, 'font_color': '#FFFFFF',
                'bg_color': '#2196F3', 'align': 'center', 'valign': 'vcenter',
                'font_size': 14
            })
            h_info = wb.add_format({
                'font_color': '#FFFFFF', 'bg_color': '#2196F3',
                'align': 'center', 'valign': 'vcenter', 'font_size': 11
            })
            h_yel = wb.add_format({
                'bold': True, 'bg_color': '#FFD966', 'border': 1,
                'align': 'center', 'valign': 'vcenter'
            })
            h_gry = wb.add_format({
                'bold': True, 'bg_color': '#D9D9D9', 'border': 1,
                'align': 'center', 'valign': 'vcenter'
            })
            d_yel = wb.add_format({
                'bg_color': '#FFD966', 'border': 1, 'valign': 'vcenter'
            })
            m_fmt      = wb.add_format({'num_format': '#,##0.00', 'border': 1})
            cell_plain = wb.add_format({'border': 1})

            # anchos
            ws.set_column('A:A', 12)
            ws.set_column('B:B', 15)
            ws.set_column('C:C', 20)
            ws.set_column('D:D', 30)
            ws.set_column('E:E', 25)
            ws.set_column('F:F', 25)
            ws.set_column('G:K', 18, m_fmt)

            # Título y encabezado del reporte
            ws.merge_range('A1:K1', 'Balance de prueba por tercero', h_blue)

            company_info = ', '.join(
                f"{c.name} – NIT: {c.vat or 'N/A'}"
                for c in self.company_ids
            )
            ws.merge_range('A2:K2', company_info, h_info)
            ws.merge_range('A3:K3', f"De {dt0:%d/%m/%Y} a {dt1:%d/%m/%Y}", h_info)

            # Ajustar altura de las filas del banner
            ws.set_row(0, 30)
            ws.set_row(1, 20)
            ws.set_row(2, 20)

            # encabezados fila 6
            for c, hdr in enumerate(cols):
                fmt = h_yel if c < 2 else h_gry
                ws.write(5, c, hdr, fmt)

            # cuerpo (outline mantiene nivel, pero C/D sin indent)
            indent_map = {
                'class': 0, 'group': 1, 'account': 2,
                'subaccount': 3, 'auxiliar': 4
            }
            for i, row in enumerate(jerarquia or [], start=6):
                lvl = indent_map.get(row.get('level_code'), 0)
                if row.get('partner'):
                    lvl += 1
                ws.set_row(i, None, None, {'level': lvl})
                ws.write(i, 0, row.get('Nivel', ''), d_yel)
                ws.write(i, 1, row.get('Transaccional', ''), d_yel)
                ws.write(i, 2, row.get('code', ''), cell_plain)
                ws.write(i, 3, row.get('account_name', ''), cell_plain)
                ws.write(i, 4, row.get('partner', ''), cell_plain)
                ws.write(i, 5, row.get('identification', ''), cell_plain)
                ws.write(i, 6, row.get('company_name', ''), cell_plain)
                ws.write(i, 7, row.get('saldo_ini', 0.0), m_fmt)
                ws.write(i, 8, row.get('debito', 0.0), m_fmt)
                ws.write(i, 9, row.get('credito', 0.0), m_fmt)
                ws.write(i, 10, row.get('saldo_fin', 0.0), m_fmt)

        # 7) Descarga automática
        output.seek(0)
        data = output.read()
        fname = f"balance_terceros-{dt0}_{dt1}.xlsx"
        self.file_data = base64.b64encode(data)
        self.file_name = fname

        return {
            'type': 'ir.actions.act_url',
            'url': (
                f"/web/content?model={self._name}"
                f"&field=file_data&id={self.id}"
                f"&filename={fname}&download=true"
            ),
            'target': 'self',
        }

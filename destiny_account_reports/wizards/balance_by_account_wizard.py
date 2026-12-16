# -*- coding: utf-8 -*-
import io
import base64
import pandas as pd
import logging
from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class BalanceByAccountWizard(models.TransientModel):
    _name = 'destiny.balance.by.account.wizard'
    _description = 'Wizard para Reporte de Balance por Cuenta'

    company_ids = fields.Many2many(
        'res.company', string='Compañías',
        required=True, default=lambda self: self.env.company.ids)
    date_from = fields.Date(string='Fecha inicio', required=True)
    date_to = fields.Date(string='Fecha fin', required=True)

    file_data = fields.Binary(string="Archivo Excel", readonly=True)
    file_name = fields.Char(string="Nombre de archivo", readonly=True)

    def action_generate_report(self):
        self.ensure_one()
        dt0, dt1 = self.date_from, self.date_to
        comps = tuple(self.company_ids.ids)
        _logger.info("▶️ Generando Balance por Cuenta • %s → %s • %s",
                    self.company_ids.mapped('name'), dt0, dt1)

        if (self.date_to - self.date_from).days > 366:
            raise UserError(
                "⚠️ El rango de fechas no puede ser mayor a 1 año, "
                "por motivos de rendimiento del sistema."
            )

        cr = self.env.cr

        # Detectar si es inicio de año para cuentas de resultado y off_balance
        is_start_of_year = self.date_from.day == 1 and self.date_from.month == 1
        start_of_year = self.date_from.replace(month=1, day=1)

        # 1) Saldo inicial (hasta el día anterior)
        cr.execute("""
            SELECT aml.account_id,
                COALESCE(SUM(aml.debit), 0) AS debe,
                COALESCE(SUM(aml.credit), 0) AS haber
            FROM account_move_line aml
            JOIN account_move am ON aml.move_id = am.id
            WHERE aml.date < %s AND aml.company_id IN %s
            AND aml.parent_state != 'cancel'
            GROUP BY aml.account_id
        """, (dt0, comps))
        saldo_ini = {row[0]: (row[1], row[2]) for row in cr.fetchall()}

        # 1.1) Saldos iniciales por cuenta y partner desde el inicio del año
        cr.execute("""
            SELECT aml.account_id,
                COALESCE(SUM(aml.debit), 0) AS debe,
                COALESCE(SUM(aml.credit), 0) AS haber
            FROM account_move_line aml
            JOIN account_move am ON aml.move_id = am.id
            WHERE aml.date >= %s AND aml.date < %s AND aml.company_id IN %s
            AND aml.parent_state != 'cancel'
            GROUP BY aml.account_id
        """, (start_of_year, dt0, comps))
        inicio_year =  {row[0]: (row[1], row[2]) for row in cr.fetchall()}

        # 2) Movimientos en el período (fecha inicio INCLUIDA)
        cr.execute("""
            SELECT aml.account_id,
                COALESCE(SUM(aml.debit), 0) AS debe,
                COALESCE(SUM(aml.credit), 0) AS haber
            FROM account_move_line aml
            JOIN account_move am ON aml.move_id = am.id
            WHERE aml.date >= %s AND aml.date <= %s
            AND aml.company_id IN %s
            AND aml.parent_state != 'cancel'
            GROUP BY aml.account_id
        """, (dt0, dt1, comps))
        movs = {row[0]: (row[1], row[2]) for row in cr.fetchall()}

        # 3) Cuentas base y jerarquía
        Account = self.env['account.account']
        accounts = Account.search([('company_id', 'in', comps)], order="code asc")
        nivel_dict = dict(Account._fields['level'].selection)
        raw_rows = []

        # -- TIPOS que no llevan saldo inicial SOLO si inicia el año
        resultado_types = (
            'income', 'income_other', 'expense', 'expense_depreciation', 'expense_direct_cost', 'off_balance'
        )

        for acct in accounts:
            ini_debe, ini_haber = saldo_ini.get(acct.id, (0.0, 0.0))
            mov_debe, mov_haber = movs.get(acct.id, (0.0, 0.0))
            account_type = acct.account_type
            # SOLO saldo inicial en cero para tipos resultado si el reporte inicia año
            if acct.account_type in resultado_types and is_start_of_year:
                saldo_inicial = 0.0
            elif account_type in resultado_types:
                ini_debe_1, ini_haber_1 = inicio_year.get(acct.id, (0.0, 0.0))
                saldo_inicial = ini_debe_1 - ini_haber_1
            else:
                saldo_inicial = ini_debe - ini_haber
            saldo_final = (saldo_inicial + mov_debe) - mov_haber
            raw_rows.append({
                'level_code': acct.level,
                'Nivel': nivel_dict.get(acct.level, ""),
                'Transaccional': 'Sí' if getattr(acct, 'transactional', False) else 'No',
                'code': acct.code,
                'account_name': acct.name or "",
                'Nombre tercero': "",
                'Compañía': "",
                'Saldo inicial': saldo_inicial,
                'Movimiento débito': mov_debe,
                'Movimiento crédito': mov_haber,
                'Saldo final': saldo_final,
            })

        # 4) Agregados por prefijo (jerarquía)
        from collections import defaultdict
        agg = defaultdict(lambda: {
            'Saldo inicial': 0, 'Movimiento débito': 0,
            'Movimiento crédito': 0, 'Saldo final': 0
        })

        for row in raw_rows:
            code = row['code']
            for L, lvl in [(1, 'class'), (2, 'group'), (4, 'account'), (6, 'subaccount')]:
                if len(code) > L:
                    key = (lvl, code[:L])
                    for campo in agg[key].keys():
                        agg[key][campo] += row.get(campo, 0.0)

        # 5) Construcción jerárquica
        final_rows = []
        cuentas_dict = {r['code']: r for r in raw_rows}
        accounts_by_code = {a.code: a for a in accounts}
        indent_map = {'class': 0, 'group': 1, 'account': 2, 'subaccount': 3, 'auxiliar': 4}
        map_lvl = {1: 'class', 2: 'group', 4: 'account', 6: 'subaccount'}

        def tiene_datos(row):
            return any([
                round(row.get('Saldo inicial', 0), 2) != 0,
                round(row.get('Movimiento débito', 0), 2) != 0,
                round(row.get('Movimiento crédito', 0), 2) != 0,
                round(row.get('Saldo final', 0), 2) != 0,
            ])

        codigos_con_datos = [r['code'] for r in raw_rows if tiene_datos(r)]
        jerarquias_insertadas = set()

        def insertar_padres(code):
            for L, lvl in [(1, 'class'), (2, 'group'), (4, 'account'), (6, 'subaccount')]:
                if len(code) > L:
                    prefix = code[:L]
                    key = (lvl, prefix)
                    if key not in jerarquias_insertadas and prefix in accounts_by_code:
                        acc = accounts_by_code[prefix]
                        final_rows.append({
                            'level_code': lvl,
                            'Nivel': nivel_dict.get(lvl, ""),
                            'Transaccional': 'Sí' if getattr(acc, 'transactional', False) else "No",
                            'code': prefix,
                            'account_name': acc.name or "",
                            'Nombre tercero': "",
                            'Compañía': "",
                            'Saldo inicial': agg[key]['Saldo inicial'],
                            'Movimiento débito': agg[key]['Movimiento débito'],
                            'Movimiento crédito': agg[key]['Movimiento crédito'],
                            'Saldo final': agg[key]['Saldo final'],
                        })
                        jerarquias_insertadas.add(key)

        for code in codigos_con_datos:
            insertar_padres(code)
            row = cuentas_dict.get(code)
            if row and tiene_datos(row):
                final_rows.append(row)

        # 6) Columnas finales alineadas a Odoo estándar
        cols = [
            'Nivel', 'Transaccional', 'Código cuenta contable', 'Nombre cuenta contable',
            'Nombre tercero', 'Compañía',
            'Saldo inicial', 'Movimiento débito', 'Movimiento crédito', 'Saldo final'
        ]

        rename_map = {
            'code': 'Código cuenta contable',
            'account_name': 'Nombre cuenta contable',
        }

        if final_rows:
            df = pd.DataFrame(final_rows)
            df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
            for col in cols:
                if col not in df.columns:
                    df[col] = "" if col in ['Nombre tercero', 'Compañía', 'Nivel', 'Transaccional', 'Nombre cuenta contable'] else 0.0
            df = df[cols]
        else:
            df = pd.DataFrame(columns=cols)

        # 7) Exportar Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='BalancePorCuenta', startrow=5)
            wb = writer.book
            ws = writer.sheets['BalancePorCuenta']

            # Estilos y encabezado (idénticos)
            banner = wb.add_format({'bold': True, 'font_color': '#FFFFFF', 'bg_color': '#2196F3', 'align': 'center', 'valign': 'vcenter', 'font_size': 14})
            info = wb.add_format({'font_color': '#FFFFFF', 'bg_color': '#2196F3', 'align': 'center', 'valign': 'vcenter', 'font_size': 11})
            hyel = wb.add_format({'bold': True, 'bg_color': '#FFD966', 'border': 1, 'align': 'center'})
            hgry = wb.add_format({'bold': True, 'bg_color': '#D9D9D9', 'border': 1, 'align': 'center'})
            dyel = wb.add_format({'bg_color': '#FFD966', 'border': 1})
            m_fmt = wb.add_format({'num_format': '#,##0.00', 'border': 1})
            default = wb.add_format({'border': 1})

            ws.set_column('A:A', 12)
            ws.set_column('B:B', 15)
            ws.set_column('C:C', 20)
            ws.set_column('D:D', 30)
            ws.set_column('E:J', 18, m_fmt)

            def col_letter(index):
                result = ''
                while index >= 0:
                    result = chr(index % 26 + 65) + result
                    index = index // 26 - 1
                return result

            last_col_letter = col_letter(len(df.columns) - 1)
            company_names = ', '.join(self.company_ids.mapped(lambda c: f"{c.name} - {c.vat or 'N/A'}"))
            ws.merge_range(f'A1:{last_col_letter}1', 'Balance por Cuenta', banner)
            ws.merge_range(f'A2:{last_col_letter}2', f'Compañía(s): {company_names}', info)
            ws.merge_range(f'A3:{last_col_letter}3', f"Del {dt0.strftime('%d/%m/%Y')} al {dt1.strftime('%d/%m/%Y')}", info)

            for r in range(3):
                ws.set_row(r, 30 if r == 0 else 20)

            # Encabezado columnas
            for col, hdr in enumerate(cols):
                fmt = hyel if col < 2 else hgry
                ws.write(5, col, hdr, fmt)

            # Indentación visual
            for i, row in enumerate(df.itertuples(index=False), start=6):
                indent = indent_map.get(getattr(row, 'level_code', ''), 0)
                ws.set_row(i, None, None, {'level': indent})
                for c, val in enumerate(row):
                    if c in (0, 1):
                        fmt = dyel
                    elif c >= 6:
                        fmt = m_fmt
                    else:
                        fmt = default
                    ws.write(i, c, val, fmt)

        output.seek(0)
        data = output.read()
        fname = f"balance_cuenta-{dt0}_{dt1}.xlsx"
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

    def action_open_pivot(self):
        self.ensure_one()
        domain = [
            ('company_id', 'in', self.company_ids.ids),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]
        return {
            'type': 'ir.actions.act_window',
            'name': 'Pivot – Balance por Cuenta',
            'res_model': 'account.move.line',
            'view_mode': 'pivot',
            'domain': domain,
            'context': {
                'search_default_group_account_id': 1,
                'pivot_measures': ['debit', 'credit'],
            },
            'target': 'current',
        }

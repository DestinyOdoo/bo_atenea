from odoo import api, fields, models, _


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    contract_completion_id = fields.Many2one('hr.contract.completion')

    def _is_settlement_only_payslip(self):
        """Liquidación en mes posterior a la terminación (sin días trabajados)."""
        self.ensure_one()
        completion = self.contract_completion_id
        return bool(completion and self.date_from > completion.date)

    def _apply_settlement_worked_days(self):
        """Fuerza 0 días trabajados en nóminas de liquidación del mes siguiente."""
        for payslip in self:
            if not payslip._is_settlement_only_payslip():
                continue
            lines = payslip._get_settlement_worked_day_lines()
            payslip.worked_days_line_ids = [
                (5, 0, 0)] + [(0, 0, line) for line in lines]

    def _get_settlement_worked_day_lines(self):
        """Líneas de días trabajados en 0 para liquidación sin periodo laborado."""
        self.ensure_one()
        lines = super()._get_worked_day_lines()
        work100_lines = [line for line in lines if line.get('code') == 'WORK100']
        other_lines = [line for line in lines if line.get('code') != 'WORK100']
        if work100_lines:
            work100_lines[0]['number_of_days'] = 0
            work100_lines[0]['number_of_hours'] = 0
            return [work100_lines[0]] + other_lines

        contract = self.contract_id
        hours_per_day = 8.0
        if contract and contract.resource_calendar_id:
            hours_per_day = contract.resource_calendar_id.hours_per_day or 8.0
        work_entry_type = self.env.ref(
            'hr_work_entry.work_entry_type_attendance', raise_if_not_found=False)
        if not work_entry_type:
            return lines
        return [{
            'name': _('Worked Days'),
            'code': 'WORK100',
            'work_entry_type_id': work_entry_type.id,
            'sequence': 1,
            'number_of_days': 0,
            'number_of_hours': 0,
        }] + other_lines

    def _get_worked_day_lines(self, domain=None, check_out_of_contract=True):
        if self._is_settlement_only_payslip():
            return self._get_settlement_worked_day_lines()
        return super()._get_worked_day_lines(
            domain=domain, check_out_of_contract=check_out_of_contract)

    def calculate_time_worked(self, start, end):
        if len(self) == 1 and self._is_settlement_only_payslip():
            return 0
        return super().calculate_time_worked(start, end)

    @api.model
    def create(self, vals):
        res = super(HrPayslip, self).create(vals)
        contract = res.get_contract(res.employee_id, res.date_from, res.date_to)
        if contract:
            contract_id = self.env['hr.contract'].browse(contract[0])
            novelty = self.env['hr.novelty'].search([
                ('contract_terminated_id', '=', res.contract_completion_id.id),
            ], limit=1)  # Ensure only one record is retrieved

            if novelty:
                contract_id.write({
                    'hr_contract_completion_withdrawal_reason_id': novelty.reason_talent_id.id if novelty.reason_talent_id else False,
                    'motivo_talento_id': novelty.motivo_talento_id.id if novelty.motivo_talento_id else False
                })
        return res

    


    def action_payslip_done(self):
        for rec in self:
            res = super(HrPayslip, rec).action_payslip_done()
            if rec.contract_completion_id:
                # Tras el +1.25 de nómina, volver a dejar vacaciones en 0.
                rec.contract_completion_id._zero_vacation_balance_on_completion()
                rec.contract_completion_id.state = 'paid'
                # Disable employee and its user
                rec.contract_completion_id.employee_id.active = False
                if rec.contract_completion_id.employee_id.user_id:
                    rec.contract_completion_id.employee_id.user_id.active = False
                contract_ids = self.env['hr.contract'].search([
                    ('employee_id', '=', rec.contract_completion_id.employee_id.id),
                    ('state', '=', 'open')])
                for contract_id in contract_ids:
                    contract_id.write({
                        'state': 'close', 'date_end': fields.Date.today() or False})
                rec.contract_id.active = False
    
            hr_novelty_rec = self.env['hr.novelty'].search(
                [('start_date', '>=', rec.date_from),
                 ('start_date', '<=', rec.date_to),
                 ('state', 'in', ['wait', 'wait_comments']),
                 ('employee_id', '=', rec.employee_id.id),
                 ('subtype_id', '!=', rec.env.ref(
                     'hr_novelty.novelty_subtype_FIJ').id)])
            for novelty in hr_novelty_rec:
                if novelty.check_approver():
                    novelty.action_approve()
            hr_novelty_rec = rec.env['hr.novelty'].search(
                [('start_date', '>=', rec.date_from),
                 ('start_date', '<=', rec.date_to),
                 ('state', '=', 'approved'),
                 ('employee_id', '=', rec.employee_id.id),
                 # ('is_user_appr', '!=', False),
                 ('subtype_id', '!=', rec.env.ref(
                     'hr_novelty.novelty_subtype_FIJ').id)])
            for novelty in hr_novelty_rec:
                novelty.action_process()
        return res

    @api.onchange('contract_id')
    def onchange_contract(self):
        if self.contract_id and self.contract_id.struct_id:
            self.journal_id = self.contract_id.struct_id.journal_id.id
        else:
            self.journal_id = False  # Reset if no structure is found


    # TODO move this function into hr_contract module, on hr.employee object
    @api.model
    def get_contract(self, employee, date_from, date_to):
        """
        @param employee: recordset of employee
        @param date_from: date field
        @param date_to: date field
        @return: returns the ids of all the contracts for the given employee that need to be considered for the given dates
        """
        # a contract is valid if it ends between the given dates
        clause_1 = ['&', ('date_end', '<=', date_to), ('date_end', '>=', date_from)]
        # OR if it starts between the given dates
        clause_2 = ['&', ('date_start', '<=', date_to), ('date_start', '>=', date_from)]
        # OR if it starts before the date_from and finish after the date_end (or never finish)
        clause_3 = ['&', ('date_start', '<=', date_from), '|', ('date_end', '=', False), ('date_end', '>=', date_to)]
        clause_final = [('employee_id', '=', employee.id), ('state', '=', 'open'), '|', '|'] + clause_1 + clause_2 + clause_3
        return self.env['hr.contract'].search(clause_final).ids
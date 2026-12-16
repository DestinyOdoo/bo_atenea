from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools.float_utils import float_compare, float_round
from datetime import datetime, time

num2words = {1: 'Uno', 2: 'Dos', 3: 'Tres', 4: 'Cuatro', 5: 'Cinco', \
             6: 'Seis', 7: 'Siete', 8: 'Ocho', 9: 'Nueve', 10: 'Diez', \
            11: 'Once', 12: 'Doce', 13: 'Trece', 14: 'Catorce', \
            15: 'Quince', 16: 'Dieciséis', 17: 'Diecisiete', 18: 'Dieciocho', \
            19: 'Diecinueve', 20: 'Veinte', 21: 'Veintiuno', 22: 'Veintidós', \
            23: 'Veintitrés', 24: 'Veinticuatro', 25: 'Veinticinco', \
            26: 'Veintiseis', 27: 'Veintisiete', 28: 'Veintiocho',\
            29: 'Veintinueve', 30: 'Treinta', 31: 'Treinta y uno',\
            40: 'Cuarenta', \
            50: 'Cincuenta', 60: 'Sesenta', 70: 'Setenta', 80: 'Ochenta', \
            90: 'Noventa', 0: 'Cero',
            'January': 'enero', 'February': 'febrero', 'March': 'marzo', \
            'April': 'abril', 'May': 'Mayo', 'June': 'junio', \
            'July': 'mes de julio', 'August': 'agosto', \
            'September': 'septiembre', 'October': 'octubre', \
            'November': 'noviembre', 'December': 'diciembre'}


class HrContractCompletion(models.Model):
    _name = 'hr.contract.completion'
    _inherit = [
        'mail.thread', 'mail.activity.mixin'
    ]
    _description = 'HR Contract Completion'
    _rec_name = 'employee_id'

    @api.depends('payslip_ids', 'payslip_ids.number')
    def _compute_reference(self):
        for rec in self:
            reference = False
            for payslip in rec.payslip_ids:
                if payslip.number:
                    if reference:
                        reference += ', ' + payslip.number
                    if not reference:
                        reference = payslip.number
            rec.reference = reference

    employee_id = fields.Many2one(
        'hr.employee', required=True, readonly=True,
        domain=[('is_required_you', '=', False)])
    date = fields.Date(
        required=True, readonly=True)
    withdrawal_reason_id = fields.Many2one(
        'hr.contract.completion.withdrawal_reason',
        readonly=True)
    unjustified = fields.Boolean(
        readonly=True)
    transfer_employee = fields.Boolean(
        readonly=True,
        copy=False)
    state = fields.Selection([('draft', 'Draft'),
                              ('wait', 'Wait'),
                              ('approved', 'Approved'),
                              ('rejected', 'Rejected'),
                              ('paid', 'Paid'),
                              ('reversed', 'Reversed')],
                             default='draft',
                             tracking=True)
    payslip_ids = fields.One2many(
        'hr.payslip', 'contract_completion_id',
        string='Payslips', readonly=True)
    no_debts_proof = fields.Binary(
        'No debts proof',
        readonly=True)
    no_debts_proof_filename = fields.Char(
        'No debts proof filename', compute="get_filename")
    reverse_reason = fields.Text()
    novelty_id = fields.Many2one('hr.novelty', 'Novelty')
    contract_id = fields.Many2one('hr.contract', 'Contract')
    reference = fields.Text(compute="_compute_reference")
    description = fields.Text()
    medical_entity_partner_id = fields.Many2one(
        'res.partner', 'Medical Entity')
    vacation_zero_leave_id = fields.Many2one(
        'hr.leave',
        string='Ausencia ajuste vacaciones',
        copy=False,
        readonly=True,
        help='Ausencia creada al aprobar la liquidación para dejar el saldo '
             'de vacaciones en 0 (asignaciones − ausencias).',
    )
    vacation_days_zeroed = fields.Float(
        string='Días vacaciones ajustados',
        copy=False,
        readonly=True,
        digits=(16, 2),
    )

    @api.constrains('contract_id')
    def _check_contract_id(self):
        for rec in self:
            if not rec.contract_id:
                raise ValidationError(_(
                    "The employee don't have contract available"))


    def name_get(self):
        result = []
        for rec in self:
            name = '%s: %s' % (
                rec.employee_id.name, rec.withdrawal_reason_id.name)
            result.append((rec.id, name))
        return result

    @api.depends('employee_id.name')
    def get_filename(self):
        for record in self:
            if record.employee_id:
                record.no_debts_proof_filename = \
                    record.employee_id.name.replace(' ', '') + _('_NoDebtsProof.pdf')
            else:
                record.no_debts_proof_filename = _('NoDebtsProof.pdf')

    def action_wait(self):
        self.state = 'wait'


    def action_draft(self):
        self.state = 'draft'

    @api.onchange('employee_id', 'date')
    def onchange_employee_date_id(self):
        """Assign Contract."""
        contracts = 0
        if not self.employee_id or not self.date:
            self.contract_id = ''
        if self.employee_id and self.date:
            contract = self.env['hr.payslip'].get_contract(
                self.employee_id, self.date.replace(day=1), self.date)
            if contract:
                contracts = len(contract)
                self.contract_id = contract[0]
            else:
                self.contract_id = ''
        if contracts > 1:
            return {
                'warning': {
                    'title': "Message", 'message':
                    _("This user has %s contracts" % contracts)},
            }


    def _payslip_is_reusable_for_settlement(self, payslip):
        """Solo reutilizar nóminas en borrador; las listas ya no se tocan."""
        return payslip and payslip.state == 'draft'

    def _get_settlement_payslip_dates(self, termination_date):
        """Return payslip dates; use next month when payroll already exists."""
        date_from = termination_date.replace(day=1)
        date_to = termination_date
        settlement_next_month = False

        slip_obj = self.env['hr.payslip']
        exact_payslip = slip_obj.search([
            ('employee_id', '=', self.employee_id.id),
            ('date_from', '=', date_from),
            ('date_to', '=', date_to),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if self._payslip_is_reusable_for_settlement(exact_payslip):
            return date_from, date_to, exact_payslip, settlement_next_month

        monthly_payslip = slip_obj.search([
            ('employee_id', '=', self.employee_id.id),
            ('date_from', '=', date_from),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if monthly_payslip:
            if date_from.month == 12:
                next_month, next_year = 1, date_from.year + 1
            else:
                next_month, next_year = date_from.month + 1, date_from.year
            date_from = date_from.replace(month=next_month, year=next_year)
            date_to = date_from
            settlement_next_month = True

        return date_from, date_to, slip_obj.browse(), settlement_next_month

    def action_approve(self):
        slip_obj = self.env['hr.payslip']
        for rec in self:
            date_from = rec.date.replace(day=1)
            date_to = rec.date
            contract = slip_obj.get_contract(
                rec.employee_id, date_from, date_to)
            contract_rec = (
                self.env['hr.contract'].browse(contract[0])
                if contract else self.env['hr.contract']
            )

            existing_payslip = rec.payslip_ids.filtered(
                lambda p: p.state != 'cancel'
            )[:1]
            settlement_next_month = False
            if not existing_payslip:
                (date_from, date_to, existing_payslip,
                 settlement_next_month) = rec._get_settlement_payslip_dates(
                    rec.date)

            payslip = existing_payslip
            if existing_payslip:
                existing_payslip.write({
                    'contract_completion_id': rec.id,
                })
            elif contract_rec:
                if (date_from.month == contract_rec.date_start.month
                        and date_from.year == contract_rec.date_start.year):
                    date_from = contract_rec.date_start
                payslip = slip_obj.with_context(
                    contract_completion=True,
                ).create({
                    'employee_id': rec.employee_id.id,
                    'date_from': date_from,
                    'date_to': date_to,
                    'name': "Contract Completion for %s" % rec.employee_id.name,
                    'contract_completion_id': rec.id,
                    'contract_id': contract_rec.id,
                    'pay_annual': False if rec.transfer_employee else True,
                    'pay_biannual': False if rec.transfer_employee else True,
                    'unjustified': rec.unjustified,
                    'transfer_employee': rec.transfer_employee,
                    'struct_id': contract_rec.struct_id.id,
                })
                payslip.onchange_employee()
            else:
                payslip = slip_obj.with_context(
                    contract_completion=True,
                ).create({
                    'employee_id': rec.employee_id.id,
                    'date_from': date_from,
                    'date_to': date_to,
                    'name': "Contract Completion for %s" % rec.employee_id.name,
                    'contract_completion_id': rec.id,
                    'pay_annual': True,
                    'pay_biannual': True,
                    'unjustified': rec.unjustified,
                    'transfer_employee': rec.transfer_employee,
                })

            if payslip and settlement_next_month:
                payslip._apply_settlement_worked_days()

            if contract_rec:
                contract_rec.write({
                    'state': 'close',
                    'date_end': rec.date or False,
                })

            rec.state = 'approved'
            # Disable employee and its user
            rec.employee_id.active = False
            if rec.employee_id.user_id:
                rec.employee_id.user_id.active = False

    def _get_vacation_leave_type(self):
        """Tipo de ausencia Vacaciones usado en asignaciones / ausencias Destiny."""
        LeaveType = self.env['hr.leave.type']
        leave_type = LeaveType.search([
            ('name', '=', 'Vacaciones'),
            ('autocalculate_leave', '=', True),
        ], limit=1)
        if not leave_type:
            leave_type = LeaveType.search([
                ('name', '=', 'Vacaciones'),
            ], limit=1)
        return leave_type

    def _get_vacation_allocation_and_taken_days(self, leave_type):
        """Return (allocated_days, taken_days) for validated vacation records."""
        self.ensure_one()
        employee = self.employee_id
        allocations = self.env['hr.leave.allocation'].search([
            ('employee_id', '=', employee.id),
            ('holiday_status_id', '=', leave_type.id),
            ('state', '=', 'validate'),
        ])
        leaves = self.env['hr.leave'].search([
            ('employee_id', '=', employee.id),
            ('holiday_status_id', '=', leave_type.id),
            ('state', '=', 'validate'),
        ])
        allocated = float_round(
            sum(allocations.mapped('number_of_days')),
            precision_digits=2,
        )
        taken = float_round(
            sum(leaves.mapped('number_of_days')),
            precision_digits=2,
        )
        return allocated, taken

    def _zero_vacation_balance_on_completion(self):
        """Create a validated vacation leave for remaining days (alloc − taken).

        Leaves the vacation balance at 0 so a later contract starts clean.
        Skips employee transfers (balance may move with the transfer).
        """
        for rec in self:
            if rec.transfer_employee:
                continue
            leave_type = rec._get_vacation_leave_type()
            if not leave_type:
                rec.message_post(
                    body=_(
                        'No se ajustó el saldo de vacaciones: no existe un tipo '
                        'de ausencia llamado "Vacaciones".'
                    ),
                    subtype_xmlid='mail.mt_note',
                )
                continue

            allocated, taken = rec._get_vacation_allocation_and_taken_days(leave_type)
            remaining = float_round(allocated - taken, precision_digits=2)
            if float_compare(remaining, 0.0, precision_digits=2) <= 0:
                if not rec.vacation_zero_leave_id:
                    rec.message_post(
                        body=_(
                            'Saldo de vacaciones ya en 0 o negativo '
                            '(asignaciones: %(alloc)s, ausencias: %(taken)s). '
                            'No se creó ausencia de ajuste.'
                        ) % {'alloc': allocated, 'taken': taken},
                        subtype_xmlid='mail.mt_note',
                    )
                continue

            leave_date = rec.date or fields.Date.context_today(rec)
            date_from = datetime.combine(leave_date, time.min)
            date_to = datetime.combine(leave_date, time.max)
            employee = rec.employee_id.sudo()
            was_active = employee.active
            if not was_active:
                employee.write({'active': True})
            leave = self.env['hr.leave']
            try:
                leave = self.env['hr.leave'].with_context(
                    manual_duration=True,
                    tracking_disable=True,
                    mail_activity_automation_skip=True,
                    leave_fast_create=True,
                ).sudo().create({
                    'name': _(
                        'Ajuste saldo vacaciones por terminación de contrato'
                    ),
                    'holiday_status_id': leave_type.id,
                    'holiday_type': 'employee',
                    'employee_id': employee.id,
                    'request_date_from': leave_date,
                    'request_date_to': leave_date,
                    'date_from': fields.Datetime.to_string(date_from),
                    'date_to': fields.Datetime.to_string(date_to),
                    'number_of_days': remaining,
                })
                if leave.state == 'confirm':
                    leave.action_approve()
                if leave.state == 'validate1':
                    leave.action_validate()
                elif leave.state not in ('validate', 'refuse', 'cancel'):
                    leave.action_validate()
            except Exception as err:
                if leave:
                    leave.sudo().unlink()
                if not was_active and employee.active:
                    employee.write({'active': False})
                raise UserError(_(
                    'No fue posible validar la ausencia de ajuste de vacaciones '
                    '(%(days)s días) para %(employee)s: %(error)s'
                ) % {
                    'days': remaining,
                    'employee': employee.name,
                    'error': err,
                }) from err
            if not was_active:
                employee.write({'active': False})

            rec.write({
                'vacation_zero_leave_id': leave.id,
                'vacation_days_zeroed': float_round(
                    (rec.vacation_days_zeroed or 0.0) + remaining,
                    precision_digits=2,
                ),
            })
            if hasattr(employee, 'calculate_leaves_details'):
                employee.calculate_leaves_details()
            rec.message_post(
                body=_(
                    'Se creó la ausencia de ajuste de vacaciones '
                    '<a href="#" data-oe-model="hr.leave" data-oe-id="%(leave_id)s">'
                    '%(leave_name)s</a> por <strong>%(days)s</strong> día(s) '
                    '(asignaciones %(alloc)s − ausencias %(taken)s) para dejar '
                    'el saldo en 0.'
                ) % {
                    'leave_id': leave.id,
                    'leave_name': leave.display_name,
                    'days': remaining,
                    'alloc': allocated,
                    'taken': taken,
                },
                subtype_xmlid='mail.mt_note',
            )

    def _reverse_vacation_zero_leave(self):
        """Cancel/refuse vacation adjustment leaves created for this completion."""
        for rec in self:
            leaves = self.env['hr.leave'].sudo().search([
                ('employee_id', '=', rec.employee_id.id),
                ('name', '=', _(
                    'Ajuste saldo vacaciones por terminación de contrato'
                )),
                ('state', '=', 'validate'),
            ])
            if rec.vacation_zero_leave_id:
                leaves |= rec.vacation_zero_leave_id.sudo()
            for leave in leaves:
                try:
                    if leave.state == 'validate':
                        leave.action_refuse()
                    if leave.state not in ('refuse', 'cancel'):
                        leave.action_refuse()
                except Exception:
                    leave.write({'state': 'refuse'})
            if leaves or rec.vacation_zero_leave_id:
                rec.write({
                    'vacation_zero_leave_id': False,
                    'vacation_days_zeroed': 0.0,
                })
                if hasattr(rec.employee_id, 'calculate_leaves_details'):
                    rec.employee_id.sudo().calculate_leaves_details()
                rec.message_post(
                    body=_(
                        'Se revirtió la ausencia de ajuste de vacaciones creada '
                        'por la terminación de contrato.'
                    ),
                    subtype_xmlid='mail.mt_note',
                )

    def action_reverse(self):

        # Enable employee and its user
        self.employee_id.active = True
        if self.employee_id.user_id:
            self.employee_id.user_id.active = True

        self._reverse_vacation_zero_leave()

        # Reverse all draft payslips
        for payslip in self.payslip_ids:
            if payslip.state == 'draft':
                payslip.state = 'cancel'
            if payslip.contract_id:
                payslip.contract_id.write({'state': 'open', 'date_end': False})
        self.state = 'reversed'

        return {
            'type': 'ir.actions.act_window',
            'view_type': 'form',
            'view_mode': 'form',
            'res_model': 'hr.contract.completion.reverse.wizard',
            'target': 'new',
        }

    @api.model
    def n2w(self, n):
        try:
            return num2words[n]
        except KeyError:
            try:
                return num2words[n-n%10] + num2words[n%10].lower()
            except KeyError:
                return 'Number out of range'


class WithdrawalReason(models.Model):
    _name = 'hr.contract.completion.withdrawal_reason'
    _description = 'Contract Completion Withdrawal Reason'


    name = fields.Char()
    description = fields.Text()


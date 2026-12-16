from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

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
            if not existing_payslip:
                existing_payslip = slip_obj.search([
                    ('employee_id', '=', rec.employee_id.id),
                    ('date_from', '=', date_from),
                    ('date_to', '=', date_to),
                    ('state', '!=', 'cancel'),
                ], limit=1)

            if existing_payslip:
                # Reuse existing payslip; do not create a new one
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
                slip_obj.create({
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


    def action_reverse(self):

        # Enable employee and its user
        self.employee_id.active = True
        if self.employee_id.user_id:
            self.employee_id.user_id.active = True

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


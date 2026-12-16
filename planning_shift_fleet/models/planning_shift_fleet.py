from odoo import models, fields, api
from odoo.exceptions import UserError

class PlanningShiftFleet(models.Model):
    _name = 'planning.shift.fleet'
    _inherit = ['mail.thread']
    _description = 'Planning Shift Fleet'

    sequence = fields.Char(string='Secuencia', default=lambda self: self._generate_default_name())
    name = fields.Char(string='Referencia', required=True, inverse="_inverse_names")
    shift_type_id = fields.Many2one('shift.type', string='Turno', required=True)
    employee_id = fields.Many2one('hr.employee', string='Empleado', required=True)
    fleet_vehicle_id = fields.Many2one('fleet.vehicle',string="Vehiculo",  required=True)
    description = fields.Text(string='Descripcion', required=True, default="Todo Correcto")
    start_date = fields.Date(string='Fecha Inicio', required=True, default=fields.Date.today)
    end_date = fields.Date(string='Fecha fin', required=True, default=fields.Date.today)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('approved',    'Approved'),
        ('rejected', 'Rejected'),
        ('under_review', 'Under Review'),
    ], string='Status', default='draft', tracking=True)
    evidence = fields.Binary(string="Archivo Adjunto", required=True)
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')
    approver_id = fields.Many2one('res.users', string='Approver')
    is_approved_by_manager = fields.Boolean(string='Approved by Manager', default=False)
    # Check list
    vehicle_turns_on = fields.Boolean(string='Vehiculo enciende', default=True)
    Lights_turn_on = fields.Boolean(string='Luces encienden', default=True)
    board_status = fields.Boolean(string='Estado del tablero', default=True)
    car_body_condition = fields.Boolean(string='Buen estado de carrocería', default=True)
    correct_upholstery = fields.Boolean(string='Tapicería Correcta', default=True)
    hydraulic_level = fields.Boolean(string='Nivel de hidraulico', default=True)
    water_level = fields.Boolean(string='Nivel de agua', default=True)
    gas_level = fields.Boolean(string='Nivel de Gas', default=True)
    gasoline_level = fields.Boolean(string='Nivel de Gasolina', default=True)
    pressure_tire = fields.Boolean(string='Presión de llantas', default=True)
    state_wheels = fields.Boolean(string='Estado de Rines', default=True)
    treading_tire = fields.Boolean(string='Labrado de llantas', default=True)
    road_kit = fields.Boolean(string='kit de carretera', default=True)
    no_leaks = fields.Boolean(string='Sin fugas', default=True)
    property_card = fields.Boolean(string='Tarjeta de propiedad', default=True)
    soat = fields.Boolean(string='SOAT', default=True)
    technomechanics = fields.Boolean(string='Tecnomecanica', default=True)
    odometer = fields.Integer("Odometro")
    # Cash
    petty_cash = fields.Float("Caja", default=100000)
    gas_tanking = fields.Float("Gas")
    gasoline_tanking = fields.Float("Gasolina")
    others = fields.Float("Others")
    des_others = fields.Char(string='Descripción otros gastos')
    uber_cash_before = fields.Float("Efectivo Uber Turno Anterior", compute="_calculate_before_uber_cash", store=True)
    uber_cash_before1 = fields.Float("Efectivo Uber Turno Anterior")
    uber_cash = fields.Float("Efectivo Uber")
    total = fields.Float("Total", compute="_calculate_total", store=True)
    total1 = fields.Float("Total1")
    uber_balance = fields.Float("Ganancias Totales")
    money_delivered = fields.Float("Dinero Entregado")
    value_difference_cash = fields.Float("Diferencia", compute="_calculate_total", store=True)
    value_difference_cash1 = fields.Float("Diferencia1")
    uber_balance_before = fields.Float("Ganancias Turno Anterior", compute="_calculate_before_uber_credit", store=True)
    uber_balance_before1 = fields.Float("Saldo Uber Turno Anterior1")
    value_difference_balance = fields.Float("Ganancia del Turno", compute="_calculate_total", store=True)
    value_difference_balance1 = fields.Float("Diferencia en Uber1")
    uber_cash_shift = fields.Float("Efectivo Turno")
    total_produced = fields.Float("Total Producido")
    qr = fields.Float("QR")
    scheduled_services = fields.Float("Servicios programados")

    @api.onchange('employee_id')
    def _calculate_before_uber_cash(self):
        for rec in self:
            today = rec.start_date
            week_day = today.weekday()
            if week_day == 0:
                rec.uber_cash_before = 0
                rec.uber_cash_before1 = 0
            else:
                res = self.env['planning.shift.fleet'].search([('employee_id', '=', rec.employee_id.id),
                                                               ('start_date', '<', rec.start_date)], order='id desc')
                rec.uber_cash_before = res[0].uber_cash if res else 0
                rec.uber_cash_before1 = res[0].uber_cash if res else 0

    @api.onchange('employee_id')
    def _calculate_before_uber_credit(self):
        for rec in self:
            today = rec.start_date
            week_day = today.weekday()
            if week_day == 0:
                rec.uber_balance_before = 0
                rec.uber_balance_before1 = 0
            else:
                res = self.env['planning.shift.fleet'].search([('employee_id', '=', rec.employee_id.id),
                                                               ('start_date', '<', rec.start_date)], order='id desc')
                rec.uber_balance_before = res[0].uber_balance if res else 0
                rec.uber_balance_before1 = res[0].uber_balance if res else 0

    @api.onchange('petty_cash', 'gas_tanking', 'gasoline_tanking', 'others', 'uber_cash', 'money_delivered', 'uber_balance', 'uber_balance_before', 'uber_cash_before', 'qr', 'scheduled_services')
    def _calculate_total(self):
        for rec in self:
            rec.total = rec.petty_cash - rec.gas_tanking - rec.gasoline_tanking - rec.others - rec.uber_cash_before + rec.uber_cash
            rec.total1 = rec.petty_cash - rec.gas_tanking - rec.gasoline_tanking - rec.others - rec.uber_cash_before + rec.uber_cash
            rec.value_difference_cash = rec.total - rec.money_delivered - rec.qr
            rec.value_difference_cash1 = rec.total - rec.money_delivered - rec.qr
            rec.value_difference_balance = rec.uber_balance - rec.uber_balance_before - rec.uber_cash_shift - rec.qr
            rec.value_difference_balance1 = rec.uber_balance - rec.uber_balance_before - rec.uber_cash_shift - rec.qr
            rec.uber_cash_shift = rec.uber_cash - rec.uber_cash_before - rec.qr
            rec.total_produced = rec.uber_cash_shift + rec.value_difference_balance + rec.qr + rec.scheduled_services

    @api.onchange('shift_type_id', 'employee_id', 'start_date', 'end_date')
    def _inverse_names(self):
        for rec in self:
            rec.name =  f"Turno de {rec.shift_type_id.name if rec.shift_type_id else ' '}," + \
                        f" {rec.employee_id.name if rec.employee_id else ' '}," + \
                        f" {rec.start_date if rec.start_date else ' '}" + \
                        f" - {rec.end_date if rec.end_date else ' '}"             

    def create(self, vals):
        if 'sequence' not in vals or vals.get('sequence') == 'New':
            vals['sequence'] = self.env['ir.sequence'].next_by_code('planning.shift.fleet') or 'New'
        return super(PlanningShiftFleet, self).create(vals)

    def _generate_default_name(self):
        return self.env['ir.sequence'].next_by_code('planning.shift.fleet.sequence') or 'New'

    def action_submit(self):
        for record in self:
            if not record.employee_id or not record.employee_id.parent_id:
                raise UserError("The employee does not have a manager assigned.")
            record.status = 'under_review'
            record.send_approval_request()

    def action_draft(self):
        return True

    def action_calculate_all(self):
        self._calculate_total()
        return True

    def action_approve(self):
        for record in self:
            record.status = 'approved'
            record.is_approved_by_manager = True
            record.approver_id = self.env.user
            template_id = self.env.ref('planning_shift_fleet.template_planning_shift_fleet_approved').id
            template = self.env['mail.template'].browse(template_id)
            template.send_mail(self.id, force_send=True)

    def action_reject(self):
        for record in self:
            record.status = 'rejected'
            template_id = self.env.ref('planning_shift_fleet.template_planning_shift_fleet_rejected').id
            template = self.env['mail.template'].browse(template_id)
            template.send_mail(self.id, force_send=True)

    def send_approval_request(self):
        template_id = self.env.ref('planning_shift_fleet.email_template_approval_request').id
        template = self.env['mail.template'].browse(template_id)
        template.send_mail(self.id, force_send=True)




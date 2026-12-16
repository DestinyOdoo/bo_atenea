from odoo import models, fields, api
from datetime import date

class FleetDetailedReport(models.Model):
    _name = 'fleet.detailed.report'
    _description = 'Detailed Fleet Report'

    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', required=True, ondelete='cascade')
    state_id = fields.Many2one('fleet.vehicle.state', string='State 🔲', related='vehicle_id.state_id', store=True, readonly=True, group_expand='_read_group_stage_ids')
    driver_id = fields.Many2one('res.partner', string='Driver 👨🏼‍✈️', related='vehicle_id.driver_id', store=True, readonly=True)
    license_plate = fields.Char(string='License Plate ✅', related='vehicle_id.license_plate', store=True, readonly=True)
    model_id = fields.Many2one('fleet.vehicle.model', string='Vehicle Model 🚗', related='vehicle_id.model_id', store=True, readonly=True)
    service_count = fields.Integer(string='Number of Services', compute='_compute_service_count', store=True)
    color = fields.Char(string='Color 🎨',related='vehicle_id.color',store=True,readonly=True)


    service_ids = fields.One2many(
        string='Services',
        comodel_name='fleet.vehicle.log.services',
        inverse_name='vehicle_id',
        compute='_compute_services_and_contracts',
        store=False
    )

    contract_ids = fields.One2many(
        string='Contracts',
        comodel_name='fleet.vehicle.log.contract',
        inverse_name='vehicle_id',
        compute='_compute_services_and_contracts',
        store=False
    )

    upcoming_contract_expiration = fields.Date(string='Upcoming Contract Expiration', compute='_compute_upcoming_contract', store=False)
    upcoming_contract_cost = fields.Float(string='Upcoming Contract Cost', compute='_compute_upcoming_contract', store=False)
    company_currency = fields.Many2one('res.currency', string='Currency', compute='_compute_company_currency', store=True)
    upcoming_contract_status = fields.Char(string='Contract Status', compute='_compute_upcoming_contract', store=False)
    upcoming_contract_delta = fields.Char(string='Contract Time Info', compute='_compute_upcoming_contract', store=False)
    upcoming_contract_type = fields.Char(string='Contract Type', compute='_compute_upcoming_contract', store=False)
    upcoming_contract_status_icon = fields.Char(string='Contract Status with Icon',compute='_compute_upcoming_contract',store=False)


    @api.depends('vehicle_id')
    def _compute_services_and_contracts(self):
        for rec in self:
            rec.service_ids = self.env['fleet.vehicle.log.services'].search([('vehicle_id', '=', rec.vehicle_id.id)])
            rec.contract_ids = self.env['fleet.vehicle.log.contract'].search([('vehicle_id', '=', rec.vehicle_id.id)])

    @api.depends("vehicle_id")
    def _compute_service_count(self):
        for rec in self:
            rec.service_count = self.env['fleet.vehicle.log.services'].search_count([('vehicle_id', '=', rec.vehicle_id.id)])

    @api.depends('vehicle_id')
    def _compute_company_currency(self):
        for rec in self:
            rec.company_currency = rec.env.company.currency_id

    @api.model
    def _read_group_stage_ids(self, stages, domain, order):
        return self.env['fleet.vehicle.state'].search([], order=order)

    @api.model
    def generate_report_data(self):
        existing_vehicle_ids = self.search([]).mapped('vehicle_id.id')
        vehicles = self.env['fleet.vehicle'].search([('active', '=', True), ('id', 'not in', existing_vehicle_ids)])
        for vehicle in vehicles:
            self.create({'vehicle_id': vehicle.id})

    @api.model
    def init(self):
        self.generate_report_data()


    @api.depends('vehicle_id')
    def _compute_upcoming_contract(self):
        today = fields.Date.today()
        Contract = self.env['fleet.vehicle.log.contract']

        for record in self:
            vehicle_id = record.vehicle_id.id

            # 1. Buscar contrato activo (no expirado y en el futuro)
            upcoming_contract = Contract.search([
                ('vehicle_id', '=', vehicle_id),
                ('state', '!=', 'expired'),
                ('expiration_date', '>=', today)
            ], order='expiration_date asc', limit=1)

            contract_status = "Activo"
            delta_text = ""
            contract_type = ""

            # 2. Si no hay contrato activo, buscar el vencido más reciente
            if not upcoming_contract:
                upcoming_contract = Contract.search([
                    ('vehicle_id', '=', vehicle_id),
                    ('expiration_date', '<', today)
                ], order='expiration_date desc', limit=1)
                contract_status = "Vencido" if upcoming_contract else ""
        
            # 3. Calcular diferencia de fechas
            if upcoming_contract and upcoming_contract.expiration_date:
                days_diff = (upcoming_contract.expiration_date - date.today()).days
                if days_diff > 0:
                    delta_text = f"Vence en {days_diff} día(s)"
                elif days_diff == 0:
                    delta_text = "Vence hoy"
                else:
                    delta_text = f"Venció hace {abs(days_diff)} día(s)"

                contract_type = upcoming_contract.cost_subtype_id.name or ""

            # 4. Asignar los valores
            record.upcoming_contract_expiration = upcoming_contract.expiration_date if upcoming_contract else False
            record.upcoming_contract_cost = upcoming_contract.amount if upcoming_contract else 0.0
            record.upcoming_contract_status = contract_status
            record.upcoming_contract_delta = delta_text
            record.upcoming_contract_type = contract_type

            if contract_status == "Activo":
                record.upcoming_contract_status_icon = "🟢 Activo"
            elif contract_status == "Vencido":
                record.upcoming_contract_status_icon = "🔴 Vencido"
            else:
                record.upcoming_contract_status_icon = "⚪ Sin contrato"


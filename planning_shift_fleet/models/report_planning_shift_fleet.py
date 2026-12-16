from odoo import models, fields, api


class FleetReport(models.Model):
    _name = 'fleet.report'
    _description = 'Fleet Report'

    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', required=True, ondelete='cascade')
    state_id = fields.Many2one('fleet.vehicle.state',string='State 🔲',related='vehicle_id.state_id',store=True,readonly=True,group_expand='_read_group_stage_ids')
    driver_id = fields.Many2one('res.partner',string='Driver 👨🏼‍✈️',related='vehicle_id.driver_id',store=True,readonly=True)
    license_plate = fields.Char(string='License Plate ✅',related='vehicle_id.license_plate',store=True,readonly=True)
    model_id = fields.Many2one('fleet.vehicle.model',string='Vehicle Model 🚗',related='vehicle_id.model_id',store=True,readonly=True)
    color = fields.Char(string='Color 🎨',related='vehicle_id.color',store=True,readonly=True)
    total_vehicle_count = fields.Integer(string='Total Vehicles',compute='_compute_total_vehicle_count',store=False)
    service_ids = fields.One2many(string='Services',comodel_name='fleet.vehicle.log.services',inverse_name='vehicle_id',compute='_compute_service_ids',store=False)

    last_service_date = fields.Date(string='Last Service Date', compute='_compute_last_service', store=False)
    last_service_type = fields.Char(string='Last Service Description', compute='_compute_last_service', store=False)
    last_service_cost = fields.Float(string='Last Service Cost', compute='_compute_last_service', store=False)
    last_service_stage = fields.Selection(
        [('new', 'New'), ('running','Running'),('done', 'Done'), ('cancelled','Cancelled')],
        string='Last Service Stage',
        compute='_compute_last_service',
        store=False
    )

    def _compute_total_vehicle_count(self):
        total = self.env['fleet.vehicle'].search_count([]) # Contamos todos los vehículos para el total general
        for record in self:
            record.total_vehicle_count = total

    @api.model
    def _read_group_stage_ids(self, stages, domain, order):
        return self.env['fleet.vehicle.state'].search([], order=order)

    @api.model
    def generate_report_data(self):
        vehicles = self.env['fleet.vehicle'].search([('state_id', '!=', False)])
        for vehicle in vehicles:
            if not self.env['fleet.report'].search([('vehicle_id', '=', vehicle.id)]):
                self.env['fleet.report'].create({'vehicle_id': vehicle.id})

    @api.model
    def init_report_record(self):
        self.generate_report_data()

    @api.depends('vehicle_id')
    def _compute_service_ids(self):
        for rec in self:
            rec.service_ids = self.env['fleet.vehicle.log.services'].search([
                ('vehicle_id', '=', rec.vehicle_id.id)
            ])

    @api.depends("vehicle_id")
    def _compute_last_service(self):
        for record in self:
            last_service = self.env['fleet.vehicle.log.services'].search([
                ('vehicle_id', '=', record.vehicle_id.id)
            ], order='date desc', limit=1)
            
            record.last_service_date = last_service.date if last_service else False
            record.last_service_type = last_service.service_type_id.name if last_service and last_service.service_type_id else ''
            record.last_service_cost = last_service.amount if last_service else 0.0
            record.last_service_stage = last_service.state if last_service else False



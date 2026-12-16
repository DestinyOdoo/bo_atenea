

from odoo import api, fields, models


class HrContract(models.Model):
    """Hr Contract."""

    _inherit = "hr.contract"


    def create(self, vals_list):
        """Fill employee based on the identification in batch."""
        # Create all records
        records = super(HrContract, self).create(vals_list)
        
        for res in records:
            if res.identification_id_fill and not res.employee_id:
                # Find the related partner
                partner_rec_rec = self.env['res.partner'].search(
                    [('vat', '=', res.identification_id_fill)], limit=1)
                
                if partner_rec_rec:
                    # Find the related employee
                    employee_rec = self.env['hr.employee'].search(
                        [('address_home_id', '=', partner_rec_rec.id)],
                        limit=1)
                    
                    if employee_rec:
                        # Assign the employee and trigger the onchange
                        res.employee_id = employee_rec.id
                        res._onchange_employee_id()
        
        return records

    @api.depends('employee_id.address_home_id.vat')
    def _compute_identification_id(self):
        for rec in self:
            if rec.employee_id.address_home_id.vat:
                rec.identification_id = rec.employee_id.address_home_id.vat

    leave_generate_id = fields.Many2one(
        'hr.leaves.generate', 'Leave Generate')
    identification_id = fields.Char(
        compute='_compute_identification_id', string='Identification No',
        store=True)
    identification_id_fill = fields.Char('Identification No Fill')

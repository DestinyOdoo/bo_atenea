from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class Partner(models.Model):
    """Added the postulant details in the partner."""
    _inherit = "res.partner"

    def create_employee(self):
        partner_id = self.id

        return {
            'type': 'ir.actions.act_window',
            'view_type': 'form',
            'view_mode': 'form',
            'res_model': 'hr.create.employee.wizard',
            'target': 'new',
            'context': {
                'default_partner_id': partner_id,
                'default_country_id': self.country_id.id,
                'default_work_email': self.email,
                'default_gender': self.gender,
                'default_identification_number': self.vat,
            },
        }

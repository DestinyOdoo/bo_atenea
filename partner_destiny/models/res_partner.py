
from lxml import etree
import json

from odoo import api, fields, models


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    type = fields.Selection([
        ('savings', 'Savings'),
        ('current', 'Current')], "Acc Type")
    description = fields.Text()
    print_to_invoice = fields.Boolean(
        string='Print on invoice',
        default=False,
        help='If enabled, this bank account is shown on customer invoice PDFs.',
    )


class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner']

    agency = fields.Boolean('Agency?')
    company = fields.Boolean('Company?')
    agency_type = fields.Selection([
        ('production', 'Production'),
        ('media', 'Media'),
        ('creative', 'Creativity'),
        ('financial', 'Financial'),
        ('automotive', 'Automotive'),
        ('real_state', 'Real State'),
        ('client', 'Client'),
        ('other', 'Other'),
    ], 'Agency Type')
    webhook_json = fields.Text(tracking=True)


    # def link_to_employee(self):
    #     """Link Partner in Employee Model."""
    #     for rec in self:
    #         if rec.name:  # Use name instead of display_name for better consistency
    #             employee_rec = self.env['hr.employee'].search([
    #                 ('name', '=', rec.name),
    #                 ('address_home_id', '=', False)
    #             ], limit=1)
    #             if employee_rec:
    #                 employee_rec.address_home_id = rec.id

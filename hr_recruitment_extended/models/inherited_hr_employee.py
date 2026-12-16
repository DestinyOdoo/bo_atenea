from odoo import fields, models, api

class HrEmployee(models.Model):
    """Extends HR Employee."""
    _inherit = "hr.employee"
    
    macro_area_id = fields.Many2one(
        'macro.area', 'Macro Area', tracking=True)
    work_group_id = fields.Many2one(
        'work.group', 'Work Group', tracking=True)
    function_executed_id = fields.Many2one(
        'function.executed', 'Function Executed', tracking=True)

    partner_id = fields.Many2one('res.partner', string='Related Contact', 
                                help="Link to the partner record")
    identification_id = fields.Char(related="partner_id.vat")
    ident_type = fields.Many2one('l10n_latam.identification.type', string="Document Type", related="partner_id.l10n_latam_identification_type_id")
    private_street = fields.Char(related="partner_id.street")
    private_street2 = fields.Char(related="partner_id.street2")
    private_city = fields.Char(related="partner_id.city")
    private_zip = fields.Char(related="partner_id.zip")
    private_state_id = fields.Many2one("res.country.state", related="partner_id.state_id")
    private_country_id = fields.Many2one("res.country", related="partner_id.country_id")
    private_vat = fields.Char(related="partner_id.vat")
    private_postal_id = fields.Many2one('l10n_co_edi_jorels.postal', related="partner_id.postal_id")
    private_postal_municipality_id = fields.Many2one('l10n_co_edi_jorels.municipalities', related="partner_id.municipality_id")
    bank_account_id = fields.Many2one(
        'res.partner.bank', 'Bank Account Number',
        compute="_compute_bank_account_id",
        domain="[('partner_id', '=', work_contact_id), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        groups="hr.group_hr_user",
        tracking=True,
        help='Employee bank account to pay salaries',
        store=True)
    
    @api.depends('partner_id')
    def _compute_bank_account_id(self):
        for rec in self:
            if rec.partner_id and rec.partner_id.bank_ids:
                rec.bank_account_id = rec.partner_id.bank_ids[0].id
            else:
                rec.bank_account_id = False

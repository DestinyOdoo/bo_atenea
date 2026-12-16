
from dateutil.relativedelta import relativedelta
from datetime import datetime
from odoo import fields, models, api


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    eps_id = fields.Many2one(
        'res.partner', 'EPS',
        domain="[('is_eps', '=', True)]", tracking=True,
        )
    ohc_id = fields.Many2one(
        'res.partner', 'Occupational Health Clinic',
        domain="[('is_ohc', '=', True)]", tracking=True,
        )
    pension_fund_id = fields.Many2one(
        'res.partner', 'Pension Fund', domain="[('is_afp', '=', True)]", tracking=True,
        )
    unemployment_fund_id = fields.Many2one(
        'res.partner', 'Unemployment Fund',
        domain="[('is_unemployee_fund', '=', True)]", tracking=True,
        )
    arl_id = fields.Many2one(
        'res.partner', 'ARL',
        domain="[('is_arl', '=', True)]", tracking=True)
    prepaid_medicine_id = fields.Many2one(
        'res.partner', 'Prepaid Medicine',
        domain="[('is_prepaid_medicine', '=', True)]", tracking=True
    )
    prepaid_medicine2_id = fields.Many2one(
        'res.partner', 'Prepaid Medicine 2',
        domain="[('is_prepaid_medicine', '=', True)]", tracking=True
    )
    afc_id = fields.Many2one(
        'res.partner', 'AFC',
        domain="[('is_afc', '=', True)]", tracking=True)
    voluntary_contribution_id = fields.Many2one(
        'res.partner', 'Voluntary Contribution',
        domain="[('is_voluntary_contribution', '=', True)]", tracking=True
        )
    voluntary_contribution2_id = fields.Many2one(
        'res.partner', 'Voluntary Contribution2',
        domain="[('is_voluntary_contribution', '=', True)]", tracking=True
        )
    arl_percentage = fields.Float(
        'ARL Percentage', digits=(32, 6), tracking=True )
    medic_exam_attach = fields.Binary('Medica Exam Attachment')
    identification_id = fields.Char(tracking=True)
    ident_type = fields.Many2one('l10n_latam.identification.type')
    ident_issuance_date = fields.Date(
        'Identification Issuance Date', tracking=True)
    ident_issuance_city_id = fields.Many2one(
        'res.city', 'Identification Issuance City', tracking=True)
    permit_expire = fields.Date(tracking=True)
    attachments_count = fields.Integer(
        compute="_compute_attachments_count", string="Attachments Count")
    entry_date = fields.Date('Entry Date', tracking=True)
    seniority = fields.Char(compute="_compute_seniority")
    found_layoffs_id = fields.Many2one(
        'res.partner', 'Found Layoffs',
        domain="[('is_found_layoffs', '=', True)]", tracking=True )
    blood_type = fields.Selection([
        ('A+', 'A+'),
        ('A-', 'A-'),
        ('B+', 'B+'),
        ('B-', 'B-'),
        ('AB+', 'AB+'),
        ('AB-', 'AB-'),
        ('O+', 'O+'),
        ('O-', 'O-'),
    ], tracking=True)
    class_llibreta_militar = fields.Char(
        'Class Llibreta Militar', tracking=True )
    number_of_llibreta_militar = fields.Char(
        'Number of Llibreta Militar', tracking=True)
    type_of_housing = fields.Selection([
        ('propia', 'Propia'),
        ('familiar', 'Familiar'),
        ('arrendada', 'Arrendada')], 'Type of Housing', default='propia', tracking=True
        )
    stratum = fields.Char('Stratum', tracking=True)
    state_of_birth_id = fields.Many2one(
        'res.country.state',
        'State of Birth',
        domain="[('country_id', '=', country_of_birth)]",
        tracking=True)
    place_of_birth_id = fields.Many2one(
        'res.city',
        'Place of Birth',
        domain="[('country_id', '=', country_of_birth),"
               " ('state_id', '=', state_of_birth_id)]", tracking=True
        )
    birthday = fields.Date(
        'Date of Birth', groups="hr.group_hr_user", tracking=True
        )
    country_of_birth = fields.Many2one(
        'res.country', string="Country of Birth", groups="hr.group_hr_user", tracking=True
        )
    country_id = fields.Many2one(
        'res.country', 'Nationality (Country)', groups="hr.group_hr_user", tracking=True
        )
    emergency_contact = fields.Char(
        "Emergency Contact", groups="hr.group_hr_user", tracking=True
        )

    def _compute_attachments_count(self):
        for employee in self:
            domain = [('res_id', '=', employee.id),
                      ('res_model', '=', 'hr.employee')]
            attachment_obj = self.env['ir.attachment'].sudo()
            employee.attachments_count = attachment_obj.search_count(domain)


    @api.depends('entry_date')
    def _compute_seniority(self):
        for employee in self:
            if employee.entry_date:
                today = fields.Date.today()
                entry_date = employee.entry_date
                start = datetime.strptime(str(entry_date), '%Y-%m-%d')
                end = datetime.strptime(str(today), '%Y-%m-%d')
                diff = relativedelta(end, start)
                # Format the seniority string properly
                diff_str = "%d years %d months %d days" % (
                    diff.years, diff.months, diff.days)
                employee.seniority = diff_str
            else:
                # Assign an empty string or any default value when entry_date is not set
                employee.seniority = ''

    compensation_box_id = fields.Many2one(
        'res.partner', 'Compensation Box',
        domain="[('is_compensation_box', '=', True)]", tracking=True )


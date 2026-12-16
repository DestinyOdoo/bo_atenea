from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    marital_status_id = fields.Many2one('hr.marital.status', string="Marital", tracking=True)
    photos_white_background = fields.Binary(string='Photos White Background')
    photo_black_white = fields.Binary(string='Photos Black White')
    photocopy_document_indentity = fields.Binary(
        string='Photocopy Document Indentity')
    photocopy_militar_card = fields.Binary(string='Photocopy Militar Card')
    cut_past = fields.Binary(string='Cut Past')
    photocopy_of_the_certificate = fields.Binary(
        string='Photocopy of the Certificate')
    format_referencing_last_job = fields.Binary(
        string='Format Referencing Last Job')
    photocopy_last_job = fields.Binary(string='Photocopy Last Job')
    photocopy_of_the_eps_certificate = fields.Binary(
        string='Photocopy of the EPS Certificate')
    photocopies_pensiones = fields.Binary(string='Photocopies Pensiones')
    photocopy_layoffs = fields.Binary(string='Photocopy Layoffs')
    bank_certification = fields.Binary(string='Bank Certification')
    certificate_income_withholdings = fields.Binary(
        string='Certificate  Income Withholdings')
    renta_estado = fields.Binary(string='Renta Estado Declaración de renta')
    format_references = fields.Binary(string='Format References')
    required_restriction = fields.Boolean('Required Restriction', default=True, tracking=True)


    def check_previous_attachment(self, attachment_obj, vals, field_name):
        name = self._fields[field_name].string
        previous_attachment_id = attachment_obj.search([
            ('name',    '=', name),
            ('res_id', '=', self.id),
            ('res_model', '=', 'hr.employee')])
        previous_attachment_id.unlink()


    def create_document_attachments(self, attachment_obj, vals, field_name):
        name = self._fields[field_name].string
        image = vals[field_name]
        self.check_previous_attachment(attachment_obj, vals, field_name)
        attachment_obj.create({
            'name': name,
            'datas': image,
            # 'datas_fname': name,
            'res_model': 'hr.employee',
            'res_id': self.id,
        })


    def create_update_attachment(self, vals):
        attachment_obj = self.env['ir.attachment']
        document_list = [
            'photos_white_background', 'photo_black_white',
            'photocopy_document_indentity', 'photocopy_militar_card',
            'cut_past', 'photocopy_of_the_certificate',
            'format_referencing_last_job', 'photocopy_last_job',
            'photocopy_of_the_eps_certificate', 'photocopies_pensiones',
            'photocopy_layoffs', 'bank_certification',
            'certificate_income_withholdings', 'renta_estado',
            'format_references']
        for field in document_list:
            if vals.get(field):
                self.create_document_attachments(attachment_obj, vals, field)
            elif field in vals.keys():
                self.check_previous_attachment(attachment_obj, vals, field)

    def create(self, vals):
        res = super(HrEmployee, self).create(vals)
        res.create_update_attachment(vals)
        return res


    def write(self, vals):
        self.create_update_attachment(vals)
        return super(HrEmployee, self).write(vals)


    @api.onchange('user_id')
    def _onchange_user(self):
        if self.user_id:
            self.update(self._sync_user(self.user_id))

    def _sync_user(self, user, has_image=False):
        vals = dict()
        if user.tz:
            vals['tz'] = user.tz
        return vals


    def create_user(self):
        """
        Create a user for the employee with proper error handling and partner management.
        Returns the created or existing user record.
        """
        user_obj = self.env['res.users']

        # Check if a user already exists with this email
        if not self.work_email:
            raise ValidationError(_("The employee must have a valid email address to create a user."))

        existing_user = user_obj.search([('login', '=', self.work_email)], limit=1)
        if existing_user:
            return existing_user

        # Ensure the email is unique across employees
        duplicate_employee = self.env['hr.employee'].search([
            ('work_email', '=', self.work_email), ('id', '!=', self.id)], limit=1)
        if duplicate_employee:
            raise ValidationError(_("Email for Employee (%s) already exists on another employee.") % self.work_email)

        try:
            # Use existing partner (to avoid duplication)
            partner = self.address_home_id or self.env['res.partner'].search([
                ('email', '=', self.work_email)], limit=1)

            # Prepare user creation values
            user_vals = {
                'name': self.name,
                'login': self.work_email,
                'partner_id': partner.id if partner else False,  # Prevent auto-creation of another partner
            }

            # Create user without resetting the password
            user_id = user_obj.with_context(no_reset_password=True).create(user_vals)

            # Link the created user to the employee
            self.write({'user_id': user_id.id})

            return user_id

        except Exception as e:
            raise ValidationError(_("Failed to create user for employee %s: %s") % (self.name, str(e)))

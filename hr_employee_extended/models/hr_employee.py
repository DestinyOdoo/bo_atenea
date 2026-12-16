
import odoo
from odoo import http
import logging
from odoo import models, fields, api, tools, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError
import json

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    last_update = fields.Date('Last Updated', tracking=True)
    update_info = fields.Boolean('Update Info?', tracking=True)
    address_id = fields.Many2one(
        'res.partner', 'Work Address', tracking=True)
    work_phone = fields.Char('Work Phone', tracking=True)
    mobile_phone = fields.Char('Work Mobile', tracking=True)
    work_email = fields.Char('Work Email', tracking=True)
    work_location = fields.Char('Work Location', tracking=True)
    job_id = fields.Many2one('hr.job', 'Job Position', tracking=True)
    department_id = fields.Many2one(
        'hr.department', 'Department', tracking=True)
    parent_id = fields.Many2one(
        'hr.employee', 'Manager', tracking=True)
    coach_id = fields.Many2one(
        'hr.employee', 'Coach', tracking=True)
    manager = fields.Boolean(string='Is a Manager', tracking=True)
    resource_calendar_id = fields.Many2one(
        'resource.calendar', 'Working Hours',
        default=lambda self: self.env[
            'res.company']._company_default_get().resource_calendar_id,
        index=True,
        related='resource_id.calendar_id', store=True,
        readonly=False, tracking=True)
    tz = fields.Selection(
        string='Timezone', related='resource_id.tz', readonly=False,
        help="This field is used in order to define in which "
        "timezone the resources will work.", tracking=True)
    country_id = fields.Many2one(
        'res.country', 'Nationality (Country)',
        groups="hr.group_hr_user", tracking=True)
    passport_id = fields.Char(
        'Passport No', groups="hr.group_hr_user", tracking=True)
    address_home_id = fields.Many2one(
        'res.partner', 'Private Address',
        help='Enter here the private address of the employee, '
        'not the one linked to your company.',
        groups="hr.group_hr_user", tracking=True)
    bank_account_id = fields.Many2one(
        'res.partner.bank', 'Bank Account Number',
        groups="hr.group_hr_user", readonly=False,
        help='Employee bank salary account', tracking=True)
    emergency_contact = fields.Char(
        "Emergency Contact", groups="hr.group_hr_user", tracking=True
        )
    emergency_phone = fields.Char(
        "Emergency Phone", groups="hr.group_hr_user", tracking=True
        )
    km_home_work = fields.Integer(
        string="Km home-work", groups="hr.group_hr_user", tracking=True
        )
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other')
    ], groups="hr.group_hr_user", default="male", tracking=True)
    marital = fields.Selection([
        ('single', 'Single'),
        ('married', 'Married'),
        ('cohabitant', 'Legal Cohabitant'),
        ('widower', 'Widower'),
        ('divorced', 'Divorced')
    ], string='Marital Status', groups="hr.group_hr_user",
        default='single', tracking=True)
    children = fields.Integer(
        string='Number of Children',
        groups="hr.group_hr_user", tracking=True)
    country_of_birth = fields.Many2one(
        'res.country', string="Country of Birth",
        groups="hr.group_hr_user", tracking=True)
    birthday = fields.Date(
        'Date of Birth', groups="hr.group_hr_user", tracking=True)
    permit_no = fields.Char(
        'Work Permit No', groups="hr.group_hr_user", tracking=True)
    visa_no = fields.Char(
        'Visa No', groups="hr.group_hr_user", tracking=True)
    visa_expire = fields.Date(
        'Visa Expire Date', groups="hr.group_hr_user", tracking=True
        )
    certificate = fields.Selection([
        ('graduate', 'Graduate'),
        ('bachelor', 'Bachelor'),
        ('master', 'Master'),
        ('doctor', 'Doctor'),
        ('other', 'Other'),
    ], 'Certificate Level', default='master', groups="hr.group_hr_user", tracking=True)
    study_field = fields.Char(
        "Field of Study",
        groups="hr.group_hr_user", tracking=True)
    study_school = fields.Char(
        "School", groups="hr.group_hr_user", tracking=True)
    google_drive_link = fields.Char(
        string="Employee Documents",
        groups="hr.group_hr_user", tracking=True)
    additional_note = fields.Text(
        string='Additional Note', groups="hr.group_hr_user", tracking=True
        )
    Interface_salary_type = fields.Char(tracking=True)
    employment_relationship_id = fields.Many2one(
        'hr.employment.relationship', tracking=True)
    code_office = fields.Char(tracking=True)
    salary_effective_date = fields.Date(tracking=True)
    unity_id = fields.Many2one(
        'hr.employee.unity', tracking=True)
    zone_id = fields.Many2one('hr.employee.zone', tracking=True)
    cost_center_id = fields.Many2one(
        'hr.cost.center', tracking=True)
    cost_line_id = fields.Many2one(
        'hr.cost.line', tracking=True)
    functional_boss = fields.Char(
        'Functional Boss', tracking=True)
    is_required_you = fields.Boolean(
        'Required You', tracking=True)
    planning_task_wproject = fields.Boolean(
        'Planning Task W-Project?', tracking=True)
    specialization_id = fields.Many2one(
        'hr.job.specialization', 'Specialization', tracking=True)
    #name = fields.Char(related='resource_id.name', store=True, oldname='name_related', readonly=False, tracking=True)

    @api.depends('work_contact_id', 'work_contact_id.mobile', 'work_contact_id.email')
    def _compute_work_contact_details(self):
        for employee in self:
            if employee.work_contact_id:
                employee.mobile_phone = employee.work_contact_id.mobile

    def _inverse_work_contact_details(self):
        employees_without_work_contact = self.env['hr.employee']
        for employee in self:
            if not employee.work_contact_id:
                employees_without_work_contact += employee
            else:
                employee.work_contact_id.sudo().write({
                    'mobile': employee.mobile_phone,
                })
        if employees_without_work_contact:
            employees_without_work_contact.sudo()._create_work_contacts()

    @api.model
    def default_get(self, fields):
        """Default timezone  America/Bogota."""
        rec = super(HrEmployee, self).default_get(fields)
        rec.update({'tz': 'America/Bogota'})
        return rec

    @api.model
    def _normalize_employee_match_value(self, value):
        return (value or '').strip()

    @api.model
    def _find_existing_employee(self, vals):
        """Find employee already created by work email or name."""
        email = self._normalize_employee_match_value(vals.get('work_email'))
        name = self._normalize_employee_match_value(vals.get('name'))
        Employee = self.with_context(active_test=False)

        if email:
            existing = Employee.search([
                ('work_email', '=ilike', email),
            ], limit=1)
            if existing:
                return existing

        if name:
            existing = Employee.search([
                ('name', '=ilike', name),
            ], limit=1)
            if existing:
                return existing
        return self.browse()

    @api.model
    def _force_resource_creation_on_employee_vals(self, vals_list):
        """Drop resource_id so resource.mixin always creates resource.resource."""
        for vals in vals_list:
            vals.pop('resource_id', None)

    @api.model
    def _ensure_employee_resource(self, employee):
        """Create resource.resource if the employee has none."""
        if not employee or employee.resource_id:
            return employee
        calendar = (
            employee.resource_calendar_id
            or employee.company_id.resource_calendar_id
            or self.env.company.resource_calendar_id
        )
        resource = self.env['resource.resource'].sudo().create({
            'name': employee.name,
            'calendar_id': calendar.id if calendar else False,
            'company_id': employee.company_id.id or self.env.company.id,
            'tz': employee.tz or 'America/Bogota',
            'resource_type': 'user',
        })
        employee.with_context(mail_notrack=True).write({
            'resource_id': resource.id,
        })
        return employee

    @api.model
    def _prepare_existing_employee_update_vals(self, employee, vals):
        """Fill only empty stored fields on an already existing employee."""
        write_vals = {}
        for key, value in vals.items():
            if key == 'resource_id' or key not in employee._fields:
                continue
            if not value:
                continue
            field = employee._fields[key]
            if field.compute or field.related or field.readonly:
                continue
            current = employee[key]
            if not current:
                write_vals[key] = value
        return write_vals

    @api.model_create_multi
    def create(self, vals_list):
        """
        Force resource creation and reuse employees matched by email or name.
        """
        self._force_resource_creation_on_employee_vals(vals_list)

        result = [None] * len(vals_list)
        to_create_vals = []
        to_create_indexes = []

        for index, vals in enumerate(vals_list):
            existing = self._find_existing_employee(vals)
            if existing:
                write_vals = self._prepare_existing_employee_update_vals(
                    existing, vals,
                )
                if write_vals:
                    existing.write(write_vals)
                self._ensure_employee_resource(existing)
                result[index] = existing
                _logger.info(
                    "Reusing existing employee %s (id=%s) matched by email/name.",
                    existing.display_name,
                    existing.id,
                )
            else:
                to_create_indexes.append(index)
                to_create_vals.append(vals)

        if to_create_vals:
            created = super().create(to_create_vals)
            for offset, record in enumerate(created):
                self._ensure_employee_resource(record)
                result[to_create_indexes[offset]] = record

        return self.browse([record.id for record in result])

        """
        Activates or deactivates the employee and associated user across all databases
        where the process is allowed.
        
        Args:
            flag (bool): The active state to set (True for active, False for inactive).
            email (str): The work email of the employee/user to update.
        """
        try:
            # Get the list of databases
            db_list = odoo.service.db.list_dbs(True)
            current_db = self._cr.dbname

            _logger.info("Available databases: %s", db_list)

            for db in db_list:
                # Filter databases based on Odoo's configuration
                if not http.db_filter([db]) or db == current_db:
                    continue

                _logger.info("Processing database: %s", db)

                try:
                    # Connect to the database
                    new_db = odoo.sql_db.db_connect(db)
                    with new_db.cursor() as cr:
                        # Check if the company allows cross-database updates
                        cr.execute(
                            'SELECT id FROM res_company WHERE generate_process_in_other_db=True'
                        )
                        company_result = cr.fetchone()

                        _logger.info("Company result in DB %s: %s", db, company_result)

                        if not company_result:
                            continue

                        # Check if the `hr.employee` model exists in the target database
                        cr.execute("SELECT id FROM ir_model WHERE model='hr.employee'")
                        if not cr.fetchone():
                            continue

                        # Update the `hr.employee` active state
                        cr.execute(
                            '''
                            UPDATE hr_employee 
                            SET active = %s 
                            WHERE work_email = %s
                            ''',
                            (flag, email)
                        )

                        # Check for an associated user ID in the employee record
                        cr.execute(
                            '''
                            SELECT user_id 
                            FROM hr_employee 
                            WHERE work_email = %s
                            ''',
                            (email,)
                        )
                        user_id = cr.fetchone()

                        # Update the `res_users` active state
                        if user_id and user_id[0]:
                            cr.execute(
                                '''
                                UPDATE res_users 
                                SET active = %s 
                                WHERE id = %s
                                ''',
                                (flag, user_id[0])
                            )
                        else:
                            # If no user is linked, find by login
                            cr.execute(
                                '''
                                SELECT id 
                                FROM res_users 
                                WHERE login = %s
                                ''',
                                (email,)
                            )
                            user_id = cr.fetchone()
                            if user_id and user_id[0]:
                                cr.execute(
                                    '''
                                    UPDATE res_users 
                                    SET active = %s 
                                    WHERE id = %s
                                    ''',
                                    (flag, user_id[0])
                                )

                except Exception as e:
                    _logger.error("Error processing database %s: %s", db, str(e))
                    raise UserError(_('Error updating records in database %s: %s') % (db, tools.ustr(e)))

                finally:
                    # Ensure the connection to the database is closed
                    odoo.sql_db.close_db(db)

        except Exception as e:
            _logger.error("Unexpected error: %s", str(e))
            raise UserError(_('Unexpected error: %s') % tools.ustr(e))



    # def write(self, vals):
    #     """
    #     Handles writing to the employee model and syncing with the user model.
    #     Ensures relationships and partner updates are handled correctly.
    #     """
    #     # Sync profile image URL with partners if email or profile image changes
    #     if vals.get('profile_image_url') or vals.get('work_email'):
    #         pi_url = vals.get('profile_image_url') or self.profile_image_url
    #         email = vals.get('work_email') or self.work_email
    #         partner_ids = self.env['res.partner'].search([('email', '=', email)])
    #         for partner in partner_ids:
    #             partner.write({'image_url': pi_url})

    #     # Update the last update date
    #     if not vals.get('update_info'):
    #         vals.update({
    #             'last_update': fields.Date.today(),
    #             'update_info': False,
    #         })

    #     # Handle activation/deactivation of related user records
    #     active = vals.get('active')
    #     for rec in self:
    #         user_id = vals.get('user_id') or rec.user_id.id
    #         email = vals.get('work_email') or rec.work_email or False

    #         if active is False:
    #             if user_id:
    #                 self._cr.execute(
    #                     'UPDATE res_users SET active=%s WHERE id=%s',
    #                     (False, user_id)
    #                 )
    #             if email:
    #                 rec.active_or_inactive_employee_user(False, email)

    #         elif active is True:
    #             if user_id:
    #                 self._cr.execute(
    #                     'UPDATE res_users SET active=%s WHERE id=%s',
    #                     (True, user_id)
    #                 )
    #             if email:
    #                 rec.active_or_inactive_employee_user(True, email)

    #         # Unlink user from employee if user_id is explicitly set to False
    #         if user_id is False and rec.user_id:
    #             rec.user_id.write({'employee_id': False})

    #     # Call the super method to update the records
    #     res = super(HrEmployee, self).write(vals)

    #     # Ensure user and employee relationship is maintained
    #     for rec in self:
    #         if rec.user_id:
    #             rec.user_id.write({'employee_id': rec.id})
    #         else:
    #             # Search for a user by email and link if found
    #             user = self.env['res.users'].search([('login', '=', rec.work_email)], limit=1)
    #             if user:
    #                 rec.write({'user_id': user.id})

    #     return res


    # def create(self, vals):
    #     """
    #     Handles creation of employees and sets default values if needed.
    #     """
    #     if not vals.get('update_info'):
    #         vals.update({
    #             'last_update': fields.Date.today(),
    #             'update_info': False,
    #         })
    #     return super(HrEmployee, self).create(vals)




    
    # def check_update_status(self):
    #     months = int(self.env['ir.config_parameter'].sudo().get_param(
    #         'month', default=6))
    #     check_date = fields.Date.today() - relativedelta(months=months)
    #     employee_ids = self.env['hr.employee'].search([
    #         ('last_update', '<=', check_date)])
    #     for employee_id in employee_ids:
    #         if check_date > employee_id.last_update:
    #             self.env['webhook.history'].create({
    #                 'from_emp_id': employee_id.parent_id.id,
    #                 'to_emp_id': employee_id.id,
    #                 'webhook_type': 6,
    #                 'email_from': json.dumps({
    #                     'emp_name': employee_id.parent_id.name,
    #                     'email': employee_id.parent_id.work_email,
    #                     'employee_id': employee_id.parent_id.id,
    #                     'token': ''
    #                 }),
    #                 'email_to': json.dumps({
    #                     'emp_name': employee_id.name,
    #                     'email': employee_id.work_email,
    #                     'employee_id': employee_id.id,
    #                     'token': ''
    #                 }),
    #                 'json_data': json.dumps({
    #                     'message': "You must update your profile because you"
    #                                " don't update your profile for the "
    #                                "last three months."})
    #             })
    #             employee_id.update_info = True
    #     return True

    @api.onchange('address_home_id')
    def onchange_address_home_id(self):
        """Change name as per Private Address."""
        if self.address_home_id:
            self.name = self.address_home_id.name
            # self.work_email = self.address_home_id.email


    @api.constrains('work_email')
    def check_work_email(self):
        """No Duplication."""
        for rec in self:
            if rec.work_email and \
                    len(self.env['hr.employee'].search(
                        [('work_email', '=', rec.work_email)])) > 1:
                raise UserError(
                    _("Email for Employee (%s) already exist!.") % (
                        rec.work_email))

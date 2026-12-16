import pytz
import datetime
from datetime import timedelta, date
from dateutil.relativedelta import relativedelta
from odoo.tools.misc import DEFAULT_SERVER_DATETIME_FORMAT
from odoo.tools import float_compare
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError, RedirectWarning
from ip2geotools.databases.noncommercial import DbIpCity
from odoo.http import request
import logging
import base64
import socket
import requests


_logger = logging.getLogger(__name__)


class HrNovelty(models.Model):
    _name = "hr.novelty"
    _description = "Novelty"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    @api.depends("employee_id.identification_id")
    def _compute_identification_id(self):
        for rec in self:
            if rec.employee_id.identification_id:
                rec.identification_id = rec.employee_id.identification_id

    # Compute for stored fields
    @api.depends("employee_id")
    def _compute_stored_wage(self):
        for rec in self:
            if not rec.employee_id:
                _logger.warning(
                    f"Employee ID is missing for hr.novelty record {rec.id}. Skipping computation."
                )
                continue

            # Search for a valid contract
            contract = self.env["hr.contract"].search(
                [
                    ("state", "not in", ["close", "cancel"]),
                    ("employee_id", "=", rec.employee_id.id),
                ],
                limit=1,
            )

            if contract:
                rec.wage = contract.wage  # Stored field
                rec.fix_wage_amount = contract.fix_wage_amount  # Stored field
            else:
                _logger.warning(
                    f"No active contract found for employee {rec.employee_id.name}. Skipping wage assignment."
                )

    # Compute for non-stored fields
    @api.depends("employee_id")
    def _compute_non_stored_wage(self):
        for rec in self:
            if not rec.employee_id:
                _logger.warning(
                    f"Employee ID is missing for hr.novelty record {rec.id}. Skipping computation."
                )
                continue

            # Search for a valid contract
            contract = self.env["hr.contract"].search(
                [
                    ("state", "not in", ["close", "cancel"]),
                    ("employee_id", "=", rec.employee_id.id),
                ],
                limit=1,
            )

            if contract:
                rec.flex_wage_amount = contract.flex_wage_amount  # Non-stored field
            else:
                _logger.warning(
                    f"No active contract found for employee {rec.employee_id.name}. Skipping wage assignment."
                )

    name = fields.Char(
        copy=False,
        required=True,
        default=lambda self: _("New"),
        help="Sequence Name",
        readonly=True,
        tracking=True,
    )
    type_id = fields.Many2one("hr.novelty.type", string="Type", tracking=True)
    subtype_id = fields.Many2one(
        "hr.novelty.type.subtype", string="Sub-Type", tracking=True
    )
    event_id = fields.Many2one("hr.novelty.event", string="Event", tracking=True)
    responsible_required = fields.Boolean(related="event_id.responsible_required")
    responsible_id = fields.Many2one(
        "hr.employee", string="Responsible", readonly=True, tracking=True
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        tracking=True,
        domain=[("is_required_you", "=", False)],
    )
    partner_id = fields.Many2one(
        "res.partner", tracking=True, help="third party who owns the debt"
    )
    partner_name = fields.Char(related="bank_account_id.acc_holder_name")
    start_date = fields.Datetime(
        required=True, default=lambda self: fields.datetime.now(), tracking=True
    )
    unit_half = fields.Boolean(string="Half Day", tracking=True)
    start_date_period = fields.Selection(
        [("am", "Morning"), ("pm", "Afternoon")], tracking=True
    )
    end_date = fields.Datetime(tracking=True)
    approved_date = fields.Datetime(readonly=True, tracking=True)
    total_days = fields.Float(
        compute="_compute_total_days", store=True, string="Total Days"
    )
    total_hours = fields.Float(
        compute="_compute_total_days", store=True, string="Total Hours"
    )
    amount = fields.Float(tracking=True, string="Amount")
    description = fields.Text(readonly=True, tracking=True)
    reject_reason = fields.Text(string="Reject Reason", tracking=True, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("wait", "Wait"),
            ("wait_comments", "Wait for comments"),
            ("wait_second_approval", "Waiting Second Approval"),
            ("approved", "Approved"),
            ("processed", "Processed"),
            ("cancel", "Cancel"),
            ("rejected", "Rejected"),
        ],
        default="draft",
        tracking=True,
        readonly=True,
    )
    is_user_appr = fields.Boolean(
        "Logged user is the approver", compute="compute_is_user_appr", store=False
    )
    is_sec_appr_user = fields.Boolean(
        "Logged user is the second approver",
        compute="compute_is_sec_appr_user",
        store=False,
    )
    company_only = fields.Boolean(related="event_id.company_only")
    is_aplica_fecha_final = fields.Boolean(related="event_id.is_aplica_fecha_final")
    leave_id = fields.Many2one("hr.leave", "Leave", tracking=True)
    file_name = fields.Char("File Name", tracking=True)
    support = fields.Binary("Support")
    support_name = fields.Char("Support Name", tracking=True)
    support_size = fields.Char("Support Size", tracking=True)
    identification_id = fields.Char(
        compute="_compute_identification_id", string="Identification No", store=True
    )
    hr_job_id = fields.Many2one("hr.job", string="HR Job", copy=False, tracking=True)
    recruitment_reason_id = fields.Many2one(
        "recruitment.reason", "Recruitment Reasons", copy=False
    )
    support_attachment_url = fields.Char("Support URL", tracking=True)
    is_requiere_adjunto = fields.Boolean(related="event_id.is_requiere_adjunto")
    is_recruitment = fields.Boolean(related="event_id.is_recruitment")
    is_motivo_de_retiro = fields.Boolean(related="event_id.is_motivo_de_retiro")
    motivo_talento_id = fields.Many2one(
        "motivo.talento", "Motivo Talento", tracking=True
    )
    is_h_e_procedimiento = fields.Boolean(related="event_id.is_h_e_procedimiento")
    h_e_procedimiento = fields.Selection(
        [
            ("1", "1"),
            ("2", "2"),
            ("3", "3"),
            ("4", "4"),
            ("5", "5"),
            ("6", "6"),
            ("7", "7"),
            ("8", "8"),
            ("9", "9"),
            ("10", "10"),
            ("11", "11"),
            ("12", "12"),
            ("13", "13"),
            ("14", "14"),
            ("15", "15"),
            ("16", "16"),
            ("17", "17"),
            ("18", "18"),
            ("19", "19"),
            ("20", "20"),
            ("21", "21"),
            ("22", "22"),
            ("23", "23"),
            ("24", "24"),
            ("25", "25"),
            ("26", "26"),
            ("27", "27"),
            ("28", "28"),
            ("29", "29"),
            ("30", "30"),
            ("31", "31"),
            ("32", "32"),
            ("33", "33"),
            ("34", "34"),
            ("35", "35"),
            ("36", "36"),
            ("37", "37"),
            ("38", "38"),
            ("39", "39"),
            ("40", "40"),
            ("41", "41"),
            ("42", "42"),
            ("43", "43"),
            ("44", "44"),
            ("45", "45"),
            ("46", "46"),
            ("47", "47"),
            ("48", "48"),
            ("49", "49"),
            ("50", "50"),
            ("51", "51"),
            ("52", "52"),
            ("53", "53"),
            ("54", "54"),
            ("55", "55"),
            ("56", "56"),
            ("57", "57"),
            ("58", "58"),
            ("59", "59"),
            ("60", "60"),
            ("61", "61"),
            ("62", "62"),
            ("63", "63"),
            ("64", "64"),
            ("65", "65"),
            ("66", "66"),
            ("67", "67"),
            ("68", "68"),
            ("69", "69"),
            ("70", "70"),
            ("71", "71"),
            ("72", "72"),
            ("73", "73"),
            ("74", "74"),
            ("75", "75"),
            ("76", "76"),
            ("77", "77"),
            ("78", "78"),
            ("79", "79"),
            ("80", "80"),
            ("81", "81"),
            ("82", "82"),
            ("83", "83"),
            ("84", "84"),
            ("85", "85"),
            ("86", "86"),
            ("87", "87"),
            ("88", "88"),
            ("89", "89"),
            ("90", "90"),
        ],
        string="H.E Procedimiento",
        tracking=True,
    )
    is_horas_fijas = fields.Boolean(related="event_id.is_horas_fijas")
    transfer_employee = fields.Boolean(related="event_id.transfer_employee")
    total_fix_hours = fields.Float(string="Total Fix Hours", tracking=True)
    total_horas_fijas = fields.Selection(
        [
            ("1", "1"),
            ("2", "2"),
            ("3", "3"),
            ("4", "4"),
            ("5", "5"),
            ("6", "6"),
            ("7", "7"),
            ("8", "8"),
            ("9", "9"),
            ("10", "10"),
            ("11", "11"),
            ("12", "12"),
            ("13", "13"),
            ("14", "14"),
            ("15", "15"),
            ("16", "16"),
            ("17", "17"),
            ("18", "18"),
            ("19", "19"),
            ("20", "20"),
            ("21", "21"),
            ("22", "22"),
            ("23", "23"),
            ("24", "24"),
            ("25", "25"),
            ("26", "26"),
            ("27", "27"),
            ("28", "28"),
            ("29", "29"),
            ("30", "30"),
            ("31", "31"),
            ("32", "32"),
            ("33", "33"),
            ("34", "34"),
            ("35", "35"),
            ("36", "36"),
            ("37", "37"),
            ("38", "38"),
            ("39", "39"),
            ("40", "40"),
            ("41", "41"),
            ("42", "42"),
            ("43", "43"),
            ("44", "44"),
            ("45", "45"),
            ("46", "46"),
            ("47", "47"),
            ("48", "48"),
            ("49", "49"),
            ("50", "50"),
            ("51", "51"),
            ("52", "52"),
            ("53", "53"),
            ("54", "54"),
            ("55", "55"),
            ("56", "56"),
            ("57", "57"),
            ("58", "58"),
            ("59", "59"),
            ("60", "60"),
            ("61", "61"),
            ("62", "62"),
            ("63", "63"),
            ("64", "64"),
            ("65", "65"),
            ("66", "66"),
            ("67", "67"),
            ("68", "68"),
            ("69", "69"),
            ("70", "70"),
            ("71", "71"),
            ("72", "72"),
            ("73", "73"),
            ("74", "74"),
            ("75", "75"),
            ("76", "76"),
            ("77", "77"),
            ("78", "78"),
            ("79", "79"),
            ("80", "80"),
            ("81", "81"),
            ("82", "82"),
            ("83", "83"),
            ("84", "84"),
            ("85", "85"),
            ("86", "86"),
            ("87", "87"),
            ("88", "88"),
            ("89", "89"),
            ("90", "90"),
        ],
        string="Total Horas Fijas",
        tracking=True,
    )
    is_tipo_de_incapacidad = fields.Boolean(related="event_id.is_tipo_de_incapacidad")
    is_eps = fields.Boolean(string="EPS", tracking=True)
    is_arl = fields.Boolean(string="ARL", tracking=True)
    is_adjunto_obligatorio = fields.Boolean(related="event_id.is_adjunto_obligatorio")
    is_ver_adjunto = fields.Boolean(related="event_id.is_ver_adjunto")
    currency_id = fields.Many2one(
        "res.currency",
        "Currency",
        default=lambda self: self.env.ref("base.COP"),
        tracking=True,
    )
    experience_id = fields.Many2one(
        "hr.experience.time", "Experience Time", tracking=True
    )
    hr_novelty_job_id = fields.Many2one("hr.novelty.job", "Recruitment", tracking=True)
    hr_novelty_job_id_state = fields.Selection(related="hr_novelty_job_id.state")
    language_level_ids = fields.One2many(
        "language.level.details", "novelty_id", "Language/Level Details"
    )
    leave_message = fields.Char("Leave Message", tracking=True)
    bank_account_id = fields.Many2one("res.partner.bank", "Bank Account", tracking=True)
    requered_account = fields.Boolean(related="event_id.requered_account")
    increase_salary = fields.Boolean(related="event_id.increase_salary", store=True)
    requered_attachment_lic = fields.Boolean(related="event_id.requered_attachment_lic")
    show_you = fields.Boolean(related="event_id.show_you")
    wage = fields.Float(compute="_compute_stored_wage", store=True)
    fix_wage_amount = fields.Float(compute="_compute_stored_wage", store=True)
    flex_wage_amount = fields.Float(compute="_compute_non_stored_wage", store=True)
    birth_certificate = fields.Binary()
    certificate_born_alive = fields.Binary()
    certificate_week_of_gestation = fields.Binary()
    original_maternity_leave = fields.Binary()
    relationship_id = fields.Many2one(
        "hr.family.relationship", "Family Relationship", tracking=True
    )
    leave_code_id = fields.Many2one("hr.leave.code", "Leave Code", tracking=True)
    approved_by = fields.Many2one("res.users", "Approved By", copy=False)
    confidential = fields.Boolean()
    hiring_type = fields.Selection(
        [("direct", "Direct"), ("temporary", "Temporary")], default="direct"
    )
    work_group_id = fields.Many2one("work.group", "Work Group")
    observation_recruitment = fields.Text()
    project_type = fields.Text()
    observation_increase = fields.Text()
    date = fields.Datetime(tracking=True)
    location = fields.Char("Location", tracking=True)
    ip_from = fields.Char("IP From", tracking=True)
    approved_ip_date = fields.Datetime(tracking=True, string="Approved Date")
    approved_location = fields.Char("Approved Location", tracking=True)
    approved_ip_from = fields.Char("Approved IP From", tracking=True)
    contact_id = fields.Many2one("res.partner", "Contact", copy=False)
    contract_id = fields.Many2one("hr.contract", "Contract", copy=False)
    wage_assign = fields.Float()
    Fix_wage_assing = fields.Float()
    subcontract = fields.Boolean(related="contract_id.subcontract")
    is_end_business_day = fields.Boolean(related="event_id.is_end_business_day")
    end_business_day = fields.Datetime()
    upc = fields.Boolean(related="event_id.upc")
    family_id = fields.Many2one(
        "hr.cv.family.employee",
        "HR CV Family",
        domain="[('employee_id', '=', employee_id)]",
    )

    confidential = fields.Boolean(copy=False)
    bill_id = fields.Many2one("res.partner", "Bill", copy=False)
    specific_knowledge = fields.Text("Required Knowledge", copy=False)
    start_of_work = fields.Datetime(copy=False)

    temporary_contract = fields.Boolean(copy=False)
    contract_end_date = fields.Datetime(copy=False)

    hr_payroll_structure_id = fields.Many2one(
        "hr.payroll.structure", "Payroll Structure"
    )

    hr_salary_structure_type_id = fields.Many2one(
        "hr.salary.structure.type", "Salary Structure"
    )
    hr_salary_structure_type_id_name = fields.Char(
        related="hr_salary_structure_type_id.name", string="Salary Structure"
    )
    functions_job = fields.Text("Functions Job")
    studies_ids = fields.One2many(
        "novelty.studies", "hr_novelty_id", "Level of Studies"
    )
    requires_knowledge_tests = fields.Boolean()
    hr_job_salary_id = fields.Many2one(
        "hr.job.salary", domain="[('job_id', '=', hr_job_id)]"
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company.id
    )

    def search(self, args, offset=0, limit=None, order=None):
        # Call the superclass's search method without the 'count' parameter
        res = super(HrNovelty, self).search(
            args, offset=offset, limit=limit, order=order
        )

        if not self._context.get("novelty_approve"):
            return res

        if isinstance(res, int):
            return res

        login_user = self.env.user

        def filter_by_approver(approver):
            return res.filtered(lambda novelty: novelty.event_id.approver == approver)

        novelty_combination = self.env["hr.novelty"]

        if login_user.has_group("base_destiny.group_daf"):
            novelty_combination |= filter_by_approver("daf")
        if login_user.has_group("base_destiny.group_bp"):
            novelty_combination |= filter_by_approver("bp")
        if login_user.has_group("base_destiny.group_sst"):
            novelty_combination |= filter_by_approver("sst")

        remaining_novelty = res - novelty_combination

        for novelty in remaining_novelty:
            if novelty.event_id:
                if (
                    novelty.event_id.is_optional_approver
                    and novelty.event_id.optional_approver_group_id
                    and login_user.has_group(
                        novelty.event_id.optional_approver_group_id.xml_id
                    )
                ):
                    novelty_combination |= novelty
                elif (
                    novelty.event_id.is_optional_approver_2
                    and novelty.event_id.optional_approver2_group_id
                    and login_user.has_group(
                        novelty.event_id.optional_approver2_group_id.xml_id
                    )
                ):
                    novelty_combination |= novelty

        return novelty_combination

    @api.constrains("total_days", "start_date", "end_date", "subtype_id")
    def limit_total_days(self):
        if self.event_id:
            min_days = self.event_id.min_days
            max_days = self.event_id.max_days
            # if (self.total_days < min_days) or ((self.total_days > max_days) and self.subtype_id.name != 'Fija'):
            #     raise UserError(_("The amount of days exceeds (default or excess) the event limit."))
        else:
            return False

        """
		if self.start_date and self.end_date:
			tz_name = self._context.get('tz') or self.env.user.tz or 'UTC'
			start_utc = pytz.timezone('UTC').localize(
				self.start_date, is_dst=False)
			context_start = start_utc.astimezone(pytz.timezone(tz_name))
			end_utc = \
				pytz.timezone('UTC').localize(self.end_date, is_dst=False)
			context_end = end_utc.astimezone(pytz.timezone(tz_name))a
			if context_start.date() == context_end.date() and \
					self.total_hours > 5.0:
				raise UserError(_("Total Hours must not exceed 5 hours."))
		"""

    @api.constrains("employee_id", "start_date", "end_date")
    def _check_date(self):
        for item in self:
            if (
                item.subtype_id.name not in ("Fija", "Ocasional")
                and not item.event_id.is_horas_fijas
                and not item._context.get("check_duplicate", "")
            ):
                item_ids = self.search(
                    [
                        ("start_date", "<=", item.end_date),
                        ("end_date", ">=", item.start_date),
                        ("employee_id", "=", item.employee_id.id),
                        ("id", "<>", item.id),
                        (
                            "subtype_id",
                            "=",
                            self.env.ref("hr_novelty.novelty_subtype_AUS").id,
                        ),
                        ("state", "not in", ("rejected", "cancel")),
                    ]
                )
                if item_ids:
                    raise UserError(
                        _(
                            "You cannot create two novelty with the same "
                            "Employee and Start Date and End Date mix."
                        )
                    )
        return True

    @api.depends("start_date", "end_date", "unit_half", "total_fix_hours")
    def _compute_total_days(self):
        for rec in self:
            if rec.event_id.is_horas_fijas and rec.total_fix_hours:
                rec.total_days = float((rec.total_fix_hours) / 8)
            else:
                if rec.start_date and rec.end_date:
                    start_date = rec.start_date - datetime.timedelta(hours=5)
                    end_date = rec.end_date - datetime.timedelta(hours=5)
                    rec.total_days = rec.event_id.get_total_days(
                        rec.start_date, rec.end_date, rec.employee_id
                    )
                    rec.total_hours = rec.total_days * 8
                    global_leave_days = 0
                    if rec.event_id.calendar_type == "employee":
                        global_leave_days = self.env[
                            "resource.calendar.leaves"
                        ].search_count(
                            [
                                (
                                    "calendar_id",
                                    "=",
                                    rec.employee_id.resource_calendar_id.id,
                                ),
                                ("resource_id", "=", False),
                                ("date_from", ">=", start_date),
                                ("date_to", "<=", end_date),
                            ]
                        )
                elif rec.start_date and rec.unit_half:
                    rec.total_days = "0.5"
                else:
                    rec.unit_half = 0
        return True

    @api.onchange("event_id", "employee_id")
    def onchange_event_id_change(self):
        self.type_id = self.subtype_id = False
        if self.event_id:
            self.type_id = self.event_id.type_id
            self.subtype_id = self.event_id.subtype_id
        """Domain on employee based on the event."""
        if not self.event_id and self.employee_id:
            self.employee_id = ""
        if (
            self.event_id
            and self.event_id.name == "Licencia de Maternidad"
            and self.employee_id
            and self.employee_id.gender != "female"
        ):
            self.employee_id = ""
        if (
            self.event_id
            and self.event_id.name == "Licencia de Paternidad"
            and self.employee_id
            and self.employee_id.gender != "male"
        ):
            self.employee_id = ""
        if self.event_id and self.event_id.name == "Licencia de Maternidad":
            return {
                "domain": {
                    "employee_id": [
                        ("gender", "=", "female"),
                        ("is_required_you", "=", False),
                    ]
                }
            }
        if self.event_id and self.event_id.name == "Licencia de Paternidad":
            return {
                "domain": {
                    "employee_id": [
                        ("gender", "=", "male"),
                        ("is_required_you", "=", False),
                    ]
                }
            }
        return {"domain": {"employee_id": [("is_required_you", "=", False)]}}

    @api.onchange("unit_half")
    def onchange_unithalf(self):
        self.end_date = ""

    @api.constrains("start_date", "end_date")
    def check_dates(self):
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError(_("The start date cannot " "occur after end date"))

    @api.onchange("support")
    def _onchange_support(self):
        """
        Automatically sets the support name and size when the support field changes.
        """
        if self.support:
            # Set the size in human-readable format
            file_size = len(base64.b64decode(self.support))
            self.support_size = self._human_readable_size(file_size)
        else:
            self.support_size = False

    @staticmethod
    def _human_readable_size(size):
        """
        Converts a size in bytes to a human-readable format.
        """
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{size:.2f} TB"

    @api.onchange("support")
    def _onchange_support_name(self):
        """
        Automatically sets a default name if no name is provided.
        """
        if self.support and not self.support_name:
            self.support_name = "Uploaded File"

    """
	@api.constrains('type_id', 'employee_id', 'start_date')
	def novelty_validations(self):
		if self.type_id == self.env.ref('hr_novelty.novelty_event_10'):
			self._check_worked_years()
	"""

    # Reason for comment this method is above method is commented
    # which used this method
    # def _check_worked_years(self):
    #     if self.seniority >= 1:
    #         return True
    #     else:
    #         raise UserError(_("The employee hasn't a completed "
    #                           "a Year in the Company"))

    """
	@api.constrains('event_id')
	def _check_event(self):
		if self.event_id == self.env.ref('hr_novelty.novelty_event_12'):
			if self.total_days > 3:
				message = _("Warning, this novelty exceeds the 3 days limit!")
				self.message_post(body=messages,
								  subtype='mail.mt_comment',
								  message_type='email',
								  partner_ids=self.message_follower_ids.mapped('partner_id.id'))
	"""

    def action_wait(self):
        if self.event_id.attachment_required:
            self.check_exist_attachment()
        vals = {}
        if self.name == _("New"):
            vals["name"] = self.env["ir.sequence"].next_by_code("hr.novelty")
        vals["state"] = "wait"
        self.write(vals)

    def check_exist_attachment(self):
        att_ids = self.env["ir.attachment"].search(
            [("res_model", "=", "hr.novelty"), ("res_id", "=", self.id)]
        )
        if not att_ids:
            raise UserError(_("This event requires an attachment"))

    def action_wait_comments(self):
        self.state = "wait_comments"

    def action_recruitment(self):
        for rec in self:
            if rec.hr_job_id:
                rec.hr_job_id.write(
                    {"no_of_recruitment": rec.hr_job_id.no_of_recruitment + 1}
                )
                hr_novelty_job_id = self.env["hr.novelty.job"].create(
                    {
                        "novelty_id": rec.id,
                        "job_id": rec.hr_job_id.id,
                        "recruitment_reason_id": rec.recruitment_reason_id.id,
                        "employee_id": rec.employee_id.id or "",
                        "state": rec.hr_job_id.state,
                    }
                )
                rec.write({"hr_novelty_job_id": hr_novelty_job_id.id})

    def action_approve(self, boss_employee=False):
        res = {}

        # Validation for ARL or EPS selection
        if self.is_tipo_de_incapacidad and not self.is_eps and not self.is_arl:
            raise UserError(_("You must select ARL or EPS in this type of novelties."))

        # Approve based on whether boss_employee is provided and conditions on approver
        if boss_employee and self.event_id.approver == "jd":
            if self.employee_id.id == boss_employee:
                if not self.event_id.is_aplica_fecha_final:
                    if self.event_id.second_approver_required:
                        self.state = "wait_second_approval"
                    else:
                        # Record creation and state update
                        res = self._create_record()
                        self.state = "approved"
                        self.approved_date = str(fields.Datetime.now())
                        self.approved_by = self.env.uid
                else:
                    if not self.end_date and not self.is_horas_fijas:
                        raise UserError(_("Please fill end date."))
                    else:
                        if self.event_id.second_approver_required:
                            self.state = "wait_second_approval"
                        else:
                            res = self._create_record()
                            self.state = "approved"
                            self.approved_date = str(fields.Datetime.now())
                            self.approved_by = self.env.uid
        else:
            # Handle non-boss_employee approval flow
            if not self.event_id.is_aplica_fecha_final:
                if self.event_id.second_approver_required:
                    self.state = "wait_second_approval"
                else:
                    res = self._create_record()
                    self.state = "approved"
                    self.approved_date = str(fields.Datetime.now())
                    self.approved_by = self.env.uid
            else:
                if not self.end_date and not self.is_horas_fijas:
                    raise UserError(_("Please fill end date."))
                else:
                    if self.event_id.second_approver_required:
                        self.state = "wait_second_approval"
                    else:
                        res = self._create_record()
                        self.state = "approved"
                        self.approved_date = str(fields.Datetime.now())
                        self.approved_by = self.env.uid

        # IP Address and location tracking (no changes here)
        try:
            ip_addr = request.httprequest.environ.get(
                "HTTP_X_FORWARDED_FOR", ""
            ).rsplit(",", 1)[0]
            if ip_addr:
                self.approved_ip_from = ip_addr
                response = DbIpCity.get(ip_addr, api_key="free")
                self.approved_location = (
                    f"Latitude:-{response.latitude} Longitude:-{response.longitude}"
                )
                country = response.country
                country_tz = pytz.country_timezones(country)
                if country_tz:
                    local = country_tz[0]
                    naive = datetime.datetime.strptime(
                        fields.Datetime.to_string(fields.Datetime.now()),
                        DEFAULT_SERVER_DATETIME_FORMAT,
                    )
                    local_time = naive.astimezone(pytz.timezone(local))
                    utc_time = local_time.astimezone(pytz.utc)
                    self.approved_ip_date = utc_time.strftime(
                        DEFAULT_SERVER_DATETIME_FORMAT
                    )
        except Exception as e:
            pass  # Handle exception if necessary

        return res

    def action_massive_approval(self):
        """Massive Approval Novelty."""
        flag = False
        novelties = ""
        for approval in self:
            if approval.state in ["wait", "wait_comments"] and approval.is_user_appr:
                try:
                    approval.action_approve()
                except:
                    raise ValidationError(
                        _(
                            "Novelty:- "
                            + str(approval.name)
                            + " has a problem for approval"
                        )
                    )
            else:
                flag = True
                if not novelties:
                    novelties += str(approval.name)
                else:
                    novelties += ", " + str(approval.name)
        if flag:
            raise ValidationError(
                _(
                    "Some Novelties are not in the Wait/Wait for Comments or may "
                    "be Logged user is the approver is False.\n Novelties:- "
                    + novelties
                )
            )

    def action_second_approval(self):
        if not self.employee_id:
            raise UserError(_("Please enter Employee"))
        if self.is_sec_appr_user:
            self._create_record()
            self.state = "approved"
            self.approved_date = str(fields.Date.today())
        else:
            raise UserError(
                _(
                    "This user can't approve. He/She is not in the "
                    "group %s" % self.event_id.second_approver_group_id.name
                )
            )

    def action_draft(self):
        for rec in self:
            if rec.state in ("approved", "proccesed"):
                if not self.env.user.has_group('base.group_system'):
                    raise UserError("You do not have permission to redraft an approved or processed record.")
            if rec.leave_id:
                if rec.leave_id.state == "validate":
                    rec.leave_id.action_refuse()
                    rec.leave_id.action_draft()
                rec.leave_id.unlink()
            rec.state = "draft"

    def action_cancel(self):
        for rec in self:
            if rec.leave_id:
                if rec.leave_id.state == "validate":
                    rec.leave_id.action_refuse()
                    rec.leave_id.action_draft()
                rec.leave_id.unlink()
            rec.state = "cancel"

    def _create_record(self):
        """Override this method from new modules"""

        if (
            self.subtype_id == self.env.ref("hr_novelty.novelty_subtype_AUS")
            and self.employee_id
        ):
            self.create_leave()

            # Ensure start_date and end_date are valid
            if not self.start_date or not self.end_date:
                raise ValueError(
                    _("Start date or end date is missing. Please check the record.")
                )

            # Convert string dates to datetime objects if necessary
            if isinstance(self.start_date, str):
                self.start_date = datetime.strptime(self.start_date, "%Y-%m-%d")
            if isinstance(self.end_date, str):
                self.end_date = datetime.strptime(self.end_date, "%Y-%m-%d")

            # Get user's timezone
            tz_name = self._context.get("tz") or self.env.user.tz or "UTC"
            utc_tz = pytz.timezone("UTC")

            # Convert to UTC
            st_utc = utc_tz.localize(self.start_date, is_dst=False)
            en_utc = utc_tz.localize(self.end_date, is_dst=False)

            # Convert to user's timezone
            start_date_local = st_utc.astimezone(pytz.timezone(tz_name)).date()
            end_date_local = en_utc.astimezone(pytz.timezone(tz_name)).date()

            if (
                start_date_local != self.leave_id.request_date_from
                or end_date_local != self.leave_id.request_date_to
            ):
                self.leave_message = _(
                    "The leave was created with Start Date (%s) and End Date (%s)!"
                ) % (self.leave_id.request_date_from, self.leave_id.request_date_to)

                view_id = self.env.ref("hr_novelty.check_date_wizard").id
                return {
                    "name": _("Mismatch Date"),
                    "type": "ir.actions.act_window",
                    "view_mode": "form",
                    "res_model": "hr.novelty.check.date.wizard",
                    "view_id": view_id,
                    "target": "new",
                    "context": {"message": self.leave_message},
                }

        return True

    def create_leave(self):
        res = False
        if self.event_id.advance_holidays:
            res = self.create_leave_allocation()
        elif self.event_id.projection_vacation:
            res = self.create_projection_leave_allocation()

        tz_name = self._context.get("tz") or self.env.user.tz or "UTC"

        if not self.end_date and self.event_id.is_horas_fijas:
            self.end_date = self.start_date

        # ✅ Add a guard clause to check for leave type
        if not self.event_id.leave_type_id:
            raise UserError(
                _("Leave Type is not configured on the Event: %s") % self.event_id.name
            )

        if self.start_date and self.end_date and self.employee_id:
            st_utc = pytz.timezone("UTC").localize(self.start_date, is_dst=False)
            en_utc = pytz.timezone("UTC").localize(self.end_date, is_dst=False)

            leave_id = self.env["hr.leave"].with_context(manual_duration=True).create(
                {
                    "novelty_ref": self.name,
                    "name": self.description,
                    "holiday_status_id": self.event_id.leave_type_id.id,
                    "holiday_type": "employee",
                    "employee_id": self.employee_id.id,
                    "request_date_from": st_utc.astimezone(pytz.timezone(tz_name)),
                    "request_date_to": en_utc.astimezone(pytz.timezone(tz_name)),
                    "number_of_days": self.total_days,
                    "number_of_hours": self.total_fix_hours,
                    "report_note": self.description,
                    "is_arl": self.is_arl,
                    "is_eps": self.is_eps,
                    "date_from": self.start_date,
                    "date_to": self.end_date,
                }
            )

            # Validate leave depending on validation type
            if self.event_id.leave_type_id.leave_validation_type == "no_validation":
                leave_id.action_validate()
            else:
                leave_id.action_approve()

            self.leave_id = leave_id

            if res:
                res.action_refuse()
                self._cr.execute(
                    "DELETE FROM hr_leave_allocation WHERE id=%s", (res.id,)
                )

        return "A new Leave has been created in HR Leaves"

    def create_leave_allocation(self):
        """Allocates new leaves to employees based on Limit Advance in Novelty Event."""
        for rec in self:
            # Fetch remaining leave balance for the employee and leave type
            leave_balance = self.env["hr.leave"].search(
                [
                    ("employee_id", "=", rec.employee_id.id),
                    ("holiday_status_id", "=", rec.event_id.leave_type_id.id),
                ],
                limit=1,
            )

            print("Leave Balance Record:", leave_balance)

            # Use the appropriate field for remaining leave balance
            virtual_remaining_leaves = (
                leave_balance.remaining_leaves if leave_balance else 0
            )

            if (
                float_compare(
                    virtual_remaining_leaves, rec.total_days, precision_digits=2
                )
                == -1
            ):
                # Insufficient leave days, validate against Limit Advance
                if (
                    rec.total_days - virtual_remaining_leaves
                    > rec.event_id.limit_advance
                ):
                    raise UserError(
                        _(
                            "Novelty Event doesn't have enough Limit Advance Days: %d assigned. "
                            "Please review the process before continuing."
                            % rec.event_id.limit_advance
                        )
                    )
                elif float_compare(
                    rec.total_days - virtual_remaining_leaves,
                    rec.event_id.limit_advance,
                    precision_digits=2,
                ) in [-1, 0]:
                    if not rec.event_id.leave_type_id:
                        raise UserError(
                            _("No Time Off Type (Leave Type) is set for this Event.")
                        )
                    # Create leave allocation for the deficit
                    leave_allocation_id = self.env["hr.leave.allocation"].create(
                        {
                            "name": rec.name,
                            "holiday_status_id": rec.event_id.leave_type_id.id,
                            "holiday_type": "employee",
                            "employee_id": rec.employee_id.id,
                            "number_of_days": rec.total_days - virtual_remaining_leaves,
                        }
                    )

                    # Approve or validate the leave allocation based on Odoo workflow
                    if hasattr(leave_allocation_id, "action_validate"):
                        leave_allocation_id.action_validate()
                    else:
                        leave_allocation_id.write({"state": "validate"})

                    return leave_allocation_id

    def create_projection_leave_allocation(self):
        """Allocates New Leaves to Employees based on Projection for
        Advance Months - Darshan
        :param self:     Novelty.
        :return:         Leave Allocation."""
        for rec in self:
            leave_days = rec.event_id.leave_type_id.get_days(rec.employee_id.id)[
                rec.event_id.leave_type_id.id
            ]
            if (
                float_compare(
                    leave_days["virtual_remaining_leaves"],
                    rec.total_days,
                    precision_digits=2,
                )
                == -1
            ):
                # today = date.today()
                date1 = rec.start_date.strftime(DEFAULT_SERVER_DATETIME_FORMAT)
                date1 = datetime.datetime.strptime(
                    date1, DEFAULT_SERVER_DATETIME_FORMAT
                )
                current_date = (
                    datetime.date.today()
                    .replace(day=1)
                    .strftime(DEFAULT_SERVER_DATETIME_FORMAT)
                )
                current_date = datetime.datetime.strptime(
                    current_date, DEFAULT_SERVER_DATETIME_FORMAT
                )
                month_diff = relativedelta(date1, current_date).months
                if month_diff:
                    projected_leave = month_diff * 1.25
                    if (
                        rec.total_days
                        > leave_days["virtual_remaining_leaves"] + projected_leave
                    ):
                        raise UserError(
                            _(
                                "Novelty Event doesn't have enough Projection "
                                "Vacation leaves. Please review the process "
                                "before continue."
                            )
                        )
                    leave_allocation_id = self.env["hr.leave.allocation"].create(
                        {
                            "name": rec.name,
                            "holiday_status_id": rec.event_id.leave_type_id.id,
                            "holiday_type": "employee",
                            "employee_id": rec.employee_id.id,
                            "number_of_days": rec.total_days
                            - leave_days["virtual_remaining_leaves"],
                        }
                    )
                    leave_allocation_id.action_approve()
                    return leave_allocation_id

    def action_process(self):
        if not self.env.user.has_group("hr_novelty.group_novelty_process"):
            raise ValidationError(_("You are not allowed for this process!"))
        if not self.event_id.is_aplica_fecha_final:
            self.state = "processed"
        else:
            payslip = self.env["hr.payslip"].search_count(
                [
                    ("state", "in", ["done", "paid"]),
                    ("employee_id", "=", self.employee_id.id),
                    ("date_from", "<=", self.end_date),
                    ("date_to", ">=", self.end_date),
                ]
            )
            if self.end_date:
                if (
                    fields.Date.today().month >= self.end_date.month
                    and fields.Date.today().year >= self.end_date.year
                ):
                    self.state = "processed"

    def action_set_to_approve(self):
        self.state = "approved"

    def action_reject(self):
        return {
            "type": "ir.actions.act_window",
            "view_type": "form",
            "view_mode": "form",
            "res_model": "hr.novelty.reject.wizard",
            "target": "new",
        }

    def add_follower_id(self, res_id, model, partner_id):
        follower_obj = self.env["mail.followers"]
        subtype = self.env["mail.message.subtype"].search(
            [("name", "=", "Discussions")], limit=1
        )
        exist_partner = follower_obj.search(
            [
                ("res_id", "=", res_id),
                ("res_model", "=", model),
                ("partner_id", "=", partner_id),
            ]
        )
        if not exist_partner:
            follower_id = False
            reg = {"res_id": res_id, "res_model": model, "partner_id": partner_id}
            if subtype:
                reg.update({"subtype_ids": [(6, 0, [subtype.id])]})
            follower_id = self.env["mail.followers"].create(reg)
            return follower_id
        else:
            return False

    # def create(self, vals):
    # 	if self._check_duplicate(vals):
    # 		return False

    # 	self._set_name(vals)
    # 	# self._set_ip_and_location(vals)
    # 	self.update_device_location()

    # 	res = super(HrNovelty, self).create(vals)

    # 	self._add_followers(res, vals)
    # 	self._check_state(vals)
    # 	self._add_event_followers(res, vals)
    # 	self._post_creation_message(res)
    # 	# self._check_user_rights(res)
    # 	self._send_contract_completion_email(res)

    # 	return res

    def _check_duplicate(self, vals):
        if all(
            key in vals for key in ["employee_id", "start_date", "end_date"]
        ) and self._context.get("check_duplicate"):
            novelty_count = self.search_count(
                [
                    ("start_date", "<=", vals["end_date"]),
                    ("end_date", ">=", vals["start_date"]),
                    ("employee_id", "=", vals["employee_id"]),
                ]
            )
            return novelty_count > 0
        return False

    def _set_name(self, vals_list):
        """Ensure each record gets a unique name."""
        if not self.env.context.get("transfer", False):
            for vals in vals_list:
                vals["name"] = self.env["ir.sequence"].next_by_code("hr.novelty")

    @api.model_create_multi
    def create(self, vals_list):
        """Override the create method to update location details automatically."""

        # Check for duplicate records
        if self._check_duplicate(vals_list):
            return False

        # Set the name before creating the records
        self._set_name(vals_list)

        # Create the records
        res = super(HrNovelty, self).create(vals_list)

        # Update the device location after creating the records
        for record in res:
            record.update_device_location()

        # Additional post-creation actions
        for record, vals in zip(res, vals_list):
            self._add_followers(record, vals)
            self._check_state(vals)
            self._add_event_followers(record, vals)
            self._post_creation_message(record)
            #self._send_contract_completion_email(record)

        return res

    def _get_device_location(self):
        """Fetch the device's public IP address and location details."""
        try:
            # Get the public IP address
            public_ip = requests.get("https://api.ipify.org", timeout=5).text

            # Fetch detailed location information using the public IP
            location_info = requests.get(
                f"https://ipapi.co/{public_ip}/json/", timeout=5
            ).json()

            latitude = location_info.get("latitude")
            longitude = location_info.get("longitude")

            if latitude is not None and longitude is not None:
                location = f"Latitude: {latitude}, Longitude: {longitude}"
            else:
                location = "Location data not available"

            return {
                "ip_from": public_ip,
                "location": location,
                "date": fields.Datetime.now(),
            }
        except requests.RequestException as e:
            # Handle any request-related errors
            return {
                "ip_from": "Unavailable",
                "location": f"Error fetching location: {str(e)}",
                "date": fields.Datetime.now(),
            }

    def update_device_location(self):
        """Update the device location fields for the record."""
        for record in self:
            location_data = record._get_device_location()
            if location_data:
                record.write(
                    {
                        "ip_from": location_data["ip_from"],
                        "location": location_data["location"],
                        "date": location_data["date"],
                    }
                )

    # def _set_ip_and_location(self, vals):
    # 	try:
    # 		# Fetch client IP
    # 		ip_addr = self._get_client_ip()
    # 		if ip_addr:
    # 			_logger.info(f"Client IP: {ip_addr}")
    # 			vals['ip_from'] = ip_addr

    # 			# Fetch location data from IP geolocation API
    # 			response = requests.get(f"https://ipapi.co/{ip_addr}/json/")
    # 			if response.status_code == 200:
    # 				data = response.json()
    # 				latitude = data.get('latitude', 'Unknown')
    # 				longitude = data.get('longitude', 'Unknown')
    # 				country_code = data.get('country', None)

    # 				vals['location'] = f'Latitude: {latitude}, Longitude: {longitude}'

    # 				# Handle timezone and convert local time to UTC
    # 				if country_code:
    # 					try:
    # 						local_tz = pytz.country_timezones[country_code][0]
    # 						local_time = datetime.now(pytz.timezone(local_tz))
    # 						vals['date'] = local_time.astimezone(pytz.utc).strftime('%Y-%m-%d %H:%M:%S')
    # 					except Exception as tz_error:
    # 						_logger.error(f"Error resolving timezone: {tz_error}")
    # 						vals['date'] = fields.Datetime.now()
    # 				else:
    # 					vals['date'] = fields.Datetime.now()
    # 			else:
    # 				_logger.error(f"Failed to fetch location data for IP {ip_addr}: {response.text}")
    # 		else:
    # 			vals['ip_from'] = 'Unknown'
    # 			vals['location'] = 'Unknown'
    # 			vals['date'] = fields.Datetime.now()

    # 	except Exception as e:
    # 		_logger.error(f"Error setting IP and location: {e}")
    # 		vals['ip_from'] = 'Unknown'
    # 		vals['location'] = 'Unknown'
    # 		vals['date'] = fields.Datetime.now()

    def _add_followers(self, record, vals):
        stage_followers = (
            self.env["hr.novelty.stage_followers"]
            .search([("stage", "=", vals.get("state", "draft"))])
            .mapped("partner_id")
        )
        BP_users = self.env.ref("base_destiny.group_bp").users.mapped("partner_id")
        followers = stage_followers + BP_users
        for follower in followers:
            self.add_follower_id(record.id, "hr.novelty", follower.id)

    def _check_state(self, vals):
        if vals.get("state") == "approved" and not self._context.get("check_duplicate"):
            raise ValidationError(
                _("Las novedades no se pueden cargar en estado aprobado.")
            )

    def _add_event_followers(self, record, vals):
        if vals.get("event_id"):
            event = self.env["hr.novelty.event"].browse(vals["event_id"])
            followers = event.grupo_de_seguidores_ids.mapped("users.partner_id")
            for follower in followers:
                self.add_follower_id(record.id, "hr.novelty", follower.id)

    def _post_creation_message(self, records):
        for record in records:
            # Ensure that the subtype is a valid XML ID or a record ID
            valid_subtype_id = self.env.ref(
                "mail.mt_comment"
            ).id  # Example of using the default 'mail.mt_comment' subtype

            # Post a message with a valid subtype
            record.message_post(
                body="This is a post creation message.",
                subject="Creation Message",
                subtype_id=valid_subtype_id,  # Make sure this is a valid subtype
                partner_ids=record.message_follower_ids.mapped("partner_id").ids,
            )

    def _check_user_rights(self, record):
        users = record.event_id.group_ids.mapped("users").ids
        if (
            self.env.context.get("uid")
            and self.env.user.id not in users
            and record.event_id
        ):
            raise ValidationError(_("This user has no access right to create Novelty."))

    def _send_contract_completion_email(self, record):
        contract_completion_events = [
            "Terminación de contrato/Renuncia Voluntaria",
            "Terminación de contrato/Pensión",
            "Terminación de contrato/Con Justa Causa",
            "Terminación de contrato/Sin Justa Causa",
            "Terminación de contrato/Mutuo Acuerdo",
            "Terminación de contrato/Aprendiz Lectiva",
        ]
        if record.event_id.name in contract_completion_events:
            template_ref = (
                "hr_novelty.email_template_novelty_notification_contract_completion_same_create"
                if record.employee_id.user_id.id == self.env.user.id
                else "hr_novelty.email_template_novelty_notification_contract_completion_different_create"
            )
            email_template = self.env.ref(template_ref)
            if email_template:
                email_template.with_context({"check_task_finish": True}).send_mail(
                    record.id, force_send=True, email_values={}
                )

    def write(self, vals):
        """Must contain group for user in event."""

        if vals.get("event_id", ""):
            event = self.env["hr.novelty.event"].browse(vals.get("event_id", ""))
            users = []
            if event.group_ids:
                for group in event.group_ids:
                    users += group.users.ids
            # Portal hiring requesters write with sudo-less ACLs and may not
            # belong to event.group_ids; allow the portal context or the
            # event's portal_allowed_user_ids list when that field exists.
            portal_allowed = False
            if self.env.context.get("bo_hiring_portal"):
                portal_allowed = True
            elif "portal_allowed_user_ids" in event._fields:
                portal_allowed = self.env.user.id in event.portal_allowed_user_ids.ids
            if self.env.user.id not in users and not portal_allowed and not self.env.su:
                raise ValidationError(
                    _("This user has no access right to create Novelty.")
                )
        return super(HrNovelty, self).write(vals)

        if self.state and vals.get("state", ""):
            self.message_post(
                body=_(self.state + " -> " + vals.get("state", "")),
                subtype="mail.mt_comment",
                message_type="email",
                partner_ids=self.message_follower_ids.mapped("partner_id.id"),
            )
        return super(HrNovelty, self).write(vals)

    @api.depends("event_id")
    def compute_is_user_appr(self):
        for rec in self:
            rec.is_user_appr = rec.check_approver()

    def check_approver(self):
        for rec in self:
            if rec.event_id.approver:
                if rec.event_id.approver == "daf" and self.env.user.has_group(
                    "base_destiny.group_daf"
                ):
                    return True
                elif rec.event_id.approver == "bp" and self.env.user.has_group(
                    "base_destiny.group_bp"
                ):
                    return True
                elif rec.event_id.approver == "sst" and self.env.user.has_group(
                    "base_destiny.group_sst"
                ):
                    return True
                elif (
                    rec.event_id.approver == "jd"
                    and rec.employee_id.parent_id in self.env.user.employee_ids
                ):
                    return True
            if (
                rec.event_id.is_optional_approver
                and rec.event_id.optional_approver_group_id
            ):
                event_group = self.event_id.optional_approver_group_id
                if event_group.id in self.env.user.groups_id.ids:
                    return True
            if (
                rec.event_id.is_optional_approver_2
                and rec.event_id.optional_approver2_group_id
            ):
                event_group = self.event_id.optional_approver2_group_id
                if event_group.id in self.env.user.groups_id.ids:
                    return True
            else:
                return False

    @api.depends("event_id")
    def compute_is_sec_appr_user(self):
        for record in self:
            event_group = record.event_id.second_approver_group_id
            if event_group.id in record.env.user.groups_id.ids:
                record.is_sec_appr_user = True
            else:
                record.is_sec_appr_user = False

    @api.onchange("motivo_talento_id")
    def onchange_motivo_talento_id(self):
        otro_rec = self.env["motivo.talento"].search([("name", "=", "Otro")], limit=1)
        if (
            otro_rec
            and self.motivo_talento_id
            and self.motivo_talento_id.id == otro_rec.id
        ):
            return {
                "warning": {
                    "title": "Message",
                    "message": _(
                        "Por favor indique en el campo descripción cual "
                        "es el motivo."
                    ),
                },
            }

    def novelty_create_subcontract(self):
        if self.contract_id and self.amount:
            contract_id = self.contract_id
            percentage = float(
                (((contract_id.wage) + self.amount) * 100) / contract_id.wage
            )
            new_subcontract_id = contract_id.copy()
            new_subcontract_id.with_context(from_novelty=True).write(
                {
                    "subcontract": True,
                    "father_contract_id": contract_id.id,
                    "wage": float(percentage * contract_id.wage) / 100,
                    "fix_wage_amount": float(percentage * contract_id.fix_wage_amount)
                    / 100,
                }
            )
            new_subcontract_id.onchange_fix_wage_amount()
            self.contract_id = new_subcontract_id.id

    @api.onchange("is_eps")
    def onchange_is_eps(self):
        if self.is_eps and self.leave_id and not self.leave_id.is_eps:
            self.leave_id.write({"is_eps": True})
        if not self.is_eps and self.leave_id and self.leave_id.is_eps:
            self.leave_id.write({"is_eps": False})

    @api.onchange("is_arl")
    def onchange_is_arl(self):
        if self.is_arl and self.leave_id and not self.leave_id.is_arl:
            self.leave_id.write({"is_arl": True})
        if not self.is_arl and self.leave_id and self.leave_id.is_arl:
            self.leave_id.write({"is_arl": False})

    def schedule_novelties_approval_reminder(self):
        today = fields.Date.today()
        if today.strftime("%A") == "Monday" or today.day == 19:
            for novelty in self.env["hr.novelty"].search(
                [
                    (
                        "state",
                        "in",
                        ["draft", "wait", "wait_comments", "wait_second_approval"],
                    )
                ]
            ):
                email_to = ""
                email_to_lst = []
                if self.env.ref(
                    "hr_novelty.novelties_approval_reminder_cron"
                ).res_groups_ids:
                    for group_id in self.env.ref(
                        "hr_novelty.novelties_approval_reminder_cron"
                    ).res_groups_ids:
                        email_to_lst += group_id.users.mapped("login")
                if (
                    novelty.event_id.approver == "jd"
                    and novelty.employee_id.parent_id.work_email
                ):
                    email_to_lst.append(novelty.employee_id.parent_id.work_email)
                if email_to_lst:
                    email_to = ",".join(list(set(email_to_lst)))
                if email_to:
                    mail_template_id = self.env.ref(
                        "hr_novelty.email_template_novelties_approval_reminder"
                    )
                    values = {
                        "email_to": email_to,
                    }
                    mail_template_id.with_context(
                        {"check_task_finish": True}
                    ).send_mail(novelty.id, email_values=values)

    @api.onchange("hr_job_id")
    def onchange_hr_job_id(self):
        """Domain hr_job_id."""
        if (
            self.hr_job_id
            and self.hr_job_salary_id
            and self.hr_job_salary_id.job_id.id != self.hr_job_id.id
        ):
            self.hr_job_salary_id = False


class HrNoveltyEvent(models.Model):
    _name = "hr.novelty.event"
    _description = "HR Novelty Event"
    _inherit = [
        "mail.thread",
    ]

    name = fields.Char(required=True, tracking=True)
    type_id = fields.Many2one("hr.novelty.type", string="Type", tracking=True)
    subtype_id = fields.Many2one(
        "hr.novelty.type.subtype", string="Sub-Type", tracking=True
    )
    leave_type_id = fields.Many2one(
        "hr.leave.type",
        string="Leave Type",
        help="Only if event is a leave",
        tracking=True,
    )
    responsible_required = fields.Boolean(tracking=True)
    approver = fields.Selection(
        [
            ("daf", "DAF"),
            ("bp", "BP"),
            ("sst", "SST"),
            ("jd", "Jefe Directo"),
        ],
        tracking=True,
    )
    second_approver_required = fields.Boolean(tracking=True)
    second_approver_group_id = fields.Many2one("res.groups", tracking=True)
    is_optional_approver = fields.Boolean("Optional Approver", tracking=True)
    optional_approver_group_id = fields.Many2one("res.groups", tracking=True)
    is_optional_approver_2 = fields.Boolean("Optional Approver 2", tracking=True)
    optional_approver2_group_id = fields.Many2one("res.groups", tracking=True)
    affectation = fields.Selection(
        [("allowance", "Allowance"), ("deduction", "Deduction")], tracking=True
    )
    restriction_day = fields.Date(
        tracking=True, help='Limit day of the month to create a "novedad" of this type'
    )
    min_days = fields.Float(
        tracking=True, help='Minimun limit for the days in the "Novedad"'
    )
    max_days = fields.Float(
        tracking=True, help='Maximun limit for the days in the "Novedad"'
    )
    calendar_type = fields.Selection(
        [("employee", "Employee"), ("full", "Full Calendar")],
        help="This is the way the total days are calculated:"
        "Based on Employee's Calendar or Full Calendar",
        tracking=True,
    )
    sara = fields.Char(tracking=True)
    description = fields.Text(tracking=True)
    company_only = fields.Boolean(tracking=True)
    attachment_required = fields.Boolean(tracking=True)
    group_ids = fields.Many2many("res.groups")
    grupo_de_seguidores_ids = fields.Many2many(
        "res.groups",
        "res_groups_grupo_de_seguidores_default_rel",
        "res_groups_id",
        "grupo_de_seguidores_id",
        string="Grupo de seguidores",
    )
    new_recruitment = fields.Boolean(tracking=True)
    is_recruitment = fields.Boolean("Recruitment", tracking=True)
    is_aplica_fecha_final = fields.Boolean("Aplica Fecha Final")
    active = fields.Boolean(string="Active", default=True)
    is_requiere_adjunto = fields.Boolean("Requiere Adjunto")
    is_adjunto_obligatorio = fields.Boolean("Adjunto Obligatorio")
    is_ver_adjunto = fields.Boolean(
        string="Ver Adjunto",
        help="Si está activo, muestra la sección de documentos en la novedad "
             "(igual que Adjunto Obligatorio), sin exigir el adjunto.",
    )
    is_motivo_de_retiro = fields.Boolean("Motivo de Retiro")
    is_h_e_procedimiento = fields.Boolean("H.E Procedimiento")
    is_horas_fijas = fields.Boolean("Horas Fijas")
    is_tipo_de_incapacidad = fields.Boolean("Tipo de Incapacidad")
    unjustified = fields.Boolean("Unjustified")
    transfer_employee = fields.Boolean(copy=False)
    requered_account = fields.Boolean("Requered Account")
    increase_salary = fields.Boolean()
    requered_attachment_lic = fields.Boolean()
    show_you = fields.Boolean()
    prepaid_medicine_id = fields.Many2one(
        "res.partner",
        "Prepaid Medicine",
        domain="[('is_prepaid_medicine', '=', True)]",
        tracking=True,
    )
    limit_advance = fields.Float("Limit Advance")
    advance_holidays = fields.Boolean("Advance Holidays")
    projection_vacation = fields.Boolean("Projection Vacation")
    you_model_id = fields.Many2one("hr.module.you", "YOU Model")
    is_end_business_day = fields.Boolean("End Business Day")
    upc = fields.Boolean("UPC")
    exhibit_event = fields.Boolean("Exhibit Event")
    restrict_by_gender = fields.Boolean(
        string="Restringir por género",
        default=False,
        tracking=True,
        help="Si está activo, el evento solo se mostrará a empleados del género seleccionado.",
    )
    gender = fields.Selection(
        [
            ("male", "Masculino"),
            ("female", "Femenino"),
            ("other", "Otro"),
        ],
        string="Género",
        tracking=True,
        help="Género al que se restringe el evento cuando 'Restringir por género' está activo.",
    )
    half_time_permission = fields.Boolean(
        string="Permisos medio tiempo",
        default=False,
        tracking=True,
        help="Si está activo, en el portal este evento usará la misma lógica que 'Permiso Extra Tiempo': "
             "solo fecha de inicio, selector de período (Mañana/Tarde) y medio día (unit_half). "
             "Permite replicar el comportamiento para otros eventos similares.",
    )

    def get_total_days(self, start_date, end_date, employee):
        if self.calendar_type == "employee":
            calendar = None  # Employee's default calendar
        else:
            calendar = self.env.ref("hr_novelty.resource_calendar_std_full")

        if employee:
            work_time = employee.list_work_time_per_day(
                start_date, end_date, calendar=calendar
            )

            # Check if work_time is a list or a dictionary
            if isinstance(work_time, list):
                # If it's a list, assume each element represents a day
                return len(work_time)
            elif isinstance(work_time, dict) and "days" in work_time:
                # If it's a dictionary with a 'days' key, return that value
                return work_time["days"]
            else:
                # If it's neither, log an error and return a default value
                _logger.error(
                    f"Unexpected return type from list_work_time_per_day: {type(work_time)}"
                )
                return 0
        else:
            return 30

    # @api.onchange('type_id')
    # def onchange_type(self):
    # 	self.subtype_id = ''

    @api.onchange("subtype_id")
    def onchange_subtype(self):
        self.leave_type_id = ""
        self.responsible_required = ""

    def write(self, vals):
        res = super(HrNoveltyEvent, self).write(vals)
        if not self.active and self.you_model_id:
            self.you_model_id.show = False
        return res


class HrNoveltyType(models.Model):
    _name = "hr.novelty.type"
    _description = "HR Novelty Type"
    _inherit = [
        "mail.thread",
    ]

    name = fields.Char(required=True, tracking=True)
    description = fields.Text(tracking=True)


class HrNoveltySubType(models.Model):
    _name = "hr.novelty.type.subtype"
    _description = "HR Novelty Subtype"
    _inherit = [
        "mail.thread",
    ]

    name = fields.Char(required=True, tracking=True)
    description = fields.Text(tracking=True)
    type_id = fields.Many2one("hr.novelty.type", string="Type", tracking=True)


class StageFollowers(models.Model):
    _name = "hr.novelty.stage_followers"
    _description = "HR Novelty Stage Followers"

    def stages(self):
        return self.env["hr.novelty"]._fields["state"].selection

    partner_id = fields.Many2one("res.partner", required=True, string="User")
    stage = fields.Selection(selection=stages, default="draft", string="Stage")

    def name_get(self):
        result = []
        name = "%s in %s" % (self.partner_id.name, self.stage)
        result.append((self.id, name))
        return result

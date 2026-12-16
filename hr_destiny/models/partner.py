
from odoo import api, fields, models, _, tools
from odoo.exceptions import UserError
import odoo
import logging
from odoo import http
_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
	"""Extend Partner."""

	_inherit = 'res.partner'

	is_found_layoffs = fields.Boolean(string='Found Layoffs')
	is_compensation_box = fields.Boolean(string='Compensation Box')
	is_eps = fields.Boolean(string='EPS')
	is_unemployee_fund = fields.Boolean(string='Unemployee Fund')
	is_arl = fields.Boolean(string='ARL')
	is_ohc = fields.Boolean(string='Occupational Health Clinic')
	is_prepaid_medicine = fields.Boolean(string='Prepaid Medicine')
	is_afc = fields.Boolean(string='AFS')
	is_voluntary_contribution = fields.Boolean(string='Voluntary Contribution')
	is_afp = fields.Boolean(string='AFP')
	is_sena = fields.Boolean(string='SENA')
	is_icbf = fields.Boolean(string='ICBF')
	sena_id = fields.Many2one(
        'res.partner', 'SENA Entity',
        domain="[('is_sena', '=', True)]", tracking=True)
	icbf_id = fields.Many2one(
        'res.partner', 'ICBF Entity',
        domain="[('is_icbf', '=', True)]", tracking=True)
	
	file_cv = fields.Binary(string='File', attachment=True)
	attachment_url = fields.Char("URL")
	file_cv_name = fields.Char(string='File CV Name')
	file_cv_size = fields.Char(string='File CV Size')
	linked_return_url = fields.Char(string='Linked Return Url')
	phone_country_code = fields.Char(string='Phone Country Code')
	l10n_co_document_type = fields.Selection([('rut', 'NIT'),
									 ('id_document', 'Cédula'),
									 ('id_card', 'Tarjeta de Identidad'),
									 ('passport', 'Pasaporte'),
									 ('foreign_id_card', 'Cédula Extranjera'),
									 ('external_id', 'ID del Exterior'),
									 ('diplomatic_card', 'Carné Diplomatico'),
									 ('residence_document', 'Salvoconducto de Permanencia'),
									 ('civil_registration', 'Registro Civil'),
									 ('national_citizen_id', 'Cédula de ciudadanía'),
									 ('NIT', 'N.I.T.'),
									 ('external_NIT', 'Nit Extranjería'),
									 ('external_society_without_NIT',
									  'Sociedad extranjera sin N.I.T. En Colombia'),
									 ('trust', 'Fideicomiso'),
									 ('natural_person_NIT', 'Nit persona natural')], string='Document Type',
									help='Indicates to what document the information in here belongs to.')

	function_id = fields.Many2one('hr.job', 'Job position')
	client_reference = fields.Integer('Client Reference')
	city = fields.Char(related="city_id.name")
	city_id = fields.Many2one('res.city', 'City')

	@api.depends("country_id")
	def _compute_mobile_country_code(self):
		"""Update mobile country code based on the selected country."""
		for record in self:
			if record.country_id and record.country_id.phone_code:
				record.mobile_country_code = f"+{record.country_id.phone_code}"
			else:
				record.mobile_country_code = ""

	@api.model
	def _get_country_code_selection(self):
		"""Fetch unique country codes dynamically for selection field"""
		countries = self.env['res.country'].search([('phone_code', '!=', False)])
		unique_codes = {f"+{country.phone_code}": f"+{country.phone_code} ({country.name})" for country in countries}
		return list(unique_codes.items())

	mobile_country_code = fields.Selection(
		selection=_get_country_code_selection,
		string="Mobile Country Code",
		compute="_compute_mobile_country_code",
		store=True
	)

	def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
		res = super(ResPartner, self).fields_view_get(view_id=view_id, view_type=view_type, toolbar=toolbar, submenu=submenu)

		if view_type == 'form':
			doc = etree.XML(res['arch'])
			for node in doc.xpath("//field[@name='city_id']"):
				# Add a domain filter: city.state_id == selected state_id
				domain = "[('state_id', '=', state_id)]"
				node.set("domain", domain)
			res['arch'] = etree.tostring(doc, encoding='unicode')
		return res


	# @api.model_create_multi
	# def create(self, vals_list):
	# 	# Iterate over each set of values in the list
	# 	for vals in vals_list:
	# 		# Handle the `attachment_url` and `linked_return_url` keys for each record
	# 		attachment_url = vals.pop('attachment_url', '')
	# 		linked_return_url = vals.pop('linked_return_url', '')
	# 		# Store these values back in the dictionary (if needed)
	# 		vals.update({
	# 			'attachment_url': attachment_url,
	# 			'linked_return_url': linked_return_url,
	# 		})

	# 	# Call the super method with the modified vals_list
	# 	records = super(ResPartner, self).create(vals_list)

	# 	# Update the created records with the additional fields (if necessary)
	# 	for record, vals in zip(records, vals_list):
	# 		if vals.get('attachment_url'):
	# 			record.attachment_url = vals['attachment_url']
	# 		if vals.get('linked_return_url'):
	# 			record.linked_return_url = vals['linked_return_url']

	# 	return records

class ResUsers(models.Model):
	"""Extend Users."""

	_inherit = "res.users"

	you_websocket_token = fields.Char(
		'You Websocket Token')
	birthdate = fields.Date(
		'Date of birth')
	wp_api_token = fields.Char(
		'W-Project API Token')
	cognito_sub = fields.Char(
		'Cognito Sub')


	def active_or_inactive_user(self, flag, email):
		db_list = odoo.service.db.list_dbs(True)
		current_cr = self._cr
		_logger.info(" db_list : %s", db_list)
		for db in db_list:
			if not http.db_filter([db]):
				continue
			_logger.info(" db : %s", db)
			try:
				if db == current_cr.dbname:
					continue
				try:
					new_db = odoo.sql_db.db_connect(db)
					with new_db.cursor() as cr:
						cr.execute('SELECT id from res_company where generate_process_in_other_db=True')
						result = cr.fetchone()
						if not result:
							_logger.info(" Fetch : %s", cr.fetchone())
							continue
						cr.execute(
							'UPDATE res_users SET active=%s WHERE login=%s', (
								flag, email))
				except Exception as e:
					raise UserError(_('Record update issues') % tools.ustr(e))
				odoo.sql_db.close_db(db)
			except:
				raise UserError(_(
					'There seems a problem in the database:- ' + str(db)))


	def write(self, vals):
		active = vals.get('active')

		for record in self:
			email = vals.get('login') or record.login
			if active is not None and email:
				record.active_or_inactive_user(active, email)

		return super(ResUsers, self).write(vals)


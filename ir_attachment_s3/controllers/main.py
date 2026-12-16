import logging
import werkzeug

import odoo
from odoo import http
from odoo.http import request, route
from odoo.addons.web.controllers.binary import Binary
# TODO some code can be part of ir_attachment_url

_logger = logging.getLogger(__name__)


class BinaryExtended(Binary):


	def redirect_to_url(self, url):
		return werkzeug.utils.redirect(url, code=301)

	@route()
	def content_image(self, xmlid=None, model='ir.attachment', id=None, field='datas', filename_field='datas_fname', unique=None, filename=None, mimetype=None, download=None, width=0, height=0, access_token=None):
		# Sanitize the `download` parameter
		if download not in ['0', '1', 'yes', 'no', 'true', 'false', 'on', 'off']:
			download = 'false'  # Default to 'false'

		res = super(BinaryExtended, self).content_image(
			xmlid, model, id, field, filename_field, unique, filename, mimetype, download, width, height
		)

		if not (res.status_code == 301 and (width or height)):
			return res

		# Get the environment
		env = request.env
		obj = None

		# Retrieve the object
		if xmlid:
			obj = env.ref(xmlid, False)
		elif id and model in env.registry:
			obj = env[model].browse(int(id))

		# Find the attachment
		attachment = None
		if model == 'ir.attachment':
			attachment = obj
		else:
			attachment = env['ir.http'].find_field_attachment(env, model, field, obj)

		if not attachment:
			_logger.error('Attachment is not found')
			return res

		# Resize dimensions
		height = int(height or 0)
		width = int(width or 0)
		width = min(width, 500)
		height = min(height, 500)

		# Check cache for resized image
		cache = env['ir.attachment.resized'].sudo().search([
			('attachment_id', '=', attachment.id),
			('width', '=', width),
			('height', '=', height),
		])
		if cache:
			url = cache.resized_attachment_id.url
			return self.redirect_to_url(url)

		# Resize and cache the image
		content = attachment.datas
		content = odoo.tools.image_resize_image(
			base64_source=content, size=(width or None, height or None), encoding='base64', filetype='PNG'
		)
		resized_attachment = env['ir.attachment'].with_context(force_s3=True).create({
			'name': '%sx%s %s' % (width, height, attachment.name),
			'datas': content,
		})

		env['ir.attachment.resized'].sudo().create({
			'attachment_id': attachment.id,
			'width': width,
			'height': height,
			'resized_attachment_id': resized_attachment.id,
		})

		url = resized_attachment.url
		return self.redirect_to_url(url)

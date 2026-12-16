# -*- coding: utf-8 -*-

import logging
import os

from odoo import _, api, models

_logger = logging.getLogger(__name__)

CV_EXTENSIONS = ('.pdf', '.doc', '.docx', '.odt', '.rtf', '.txt')
CV_MIMETYPES = {
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.oasis.opendocument.text',
    'application/rtf',
    'text/rtf',
    'text/plain',
}


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _bo_hiring_is_cv(self):
        self.ensure_one()
        name = (self.name or '').lower()
        extension = os.path.splitext(name)[1]
        if extension in CV_EXTENSIONS or (self.mimetype or '') in CV_MIMETYPES:
            return True
        text = (self.index_content or '').strip()
        return bool(text) and text not in ('image', 'audio', 'video', 'application') and len(text) > 40

    def _bo_hiring_rank_uploaded_cv(self):
        """Rank the applicant as soon as their resume file is stored."""
        if self.env.context.get('bo_hiring_auto_ranking') or self.env.context.get('install_mode'):
            return
        applicants = self.env['hr.applicant']
        for attachment in self:
            if attachment.res_model != 'hr.applicant' or not attachment.res_id:
                continue
            if not attachment._bo_hiring_is_cv():
                continue
            applicants |= self.env['hr.applicant'].browse(attachment.res_id).exists()
        applicants = applicants.filtered(lambda applicant: applicant.active and applicant.job_id)
        if not applicants:
            return
        ranked = applicants.with_context(
            bo_hiring_skip_group_check=True,
            bo_hiring_auto_ranking=True,
        )
        try:
            ranked.action_bo_hiring_rank()
        except Exception:
            _logger.exception('Automatic applicant ranking failed')
            applicants.message_post(
                body=_('The resume was saved, but the applicant could not be ranked automatically.'),
                subtype_xmlid='mail.mt_note',
            )

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        attachments._bo_hiring_rank_uploaded_cv()
        return attachments

    def write(self, vals):
        res = super().write(vals)
        if {'res_model', 'res_id', 'datas', 'raw'} & set(vals):
            self._bo_hiring_rank_uploaded_cv()
        return res

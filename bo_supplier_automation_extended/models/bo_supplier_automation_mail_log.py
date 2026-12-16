# -*- coding: utf-8 -*-

import logging

from odoo import fields, models

from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
    BoSupplierAutomationProcessor,
)

from .bo_supplier_automation_processor import BoSupplierAutomationPortalProcessor

_logger = logging.getLogger(__name__)


class BoSupplierAutomationMailLog(models.Model):
    _inherit = 'bo.supplier.automation.mail.log'

    def _get_processor(self):
        self.ensure_one()
        if self.source == 'portal':
            return BoSupplierAutomationPortalProcessor(self.env, self)
        return BoSupplierAutomationProcessor(self.env, self)

    def _process_supplier_mail(self):
        for record in self:
            if record.state == 'processing':
                continue
            record._sync_attachments_from_mail()
            record.write({
                'state': 'processing',
                'processing_started': fields.Datetime.now(),
                'processing_finished': False,
                'fail_reason_id': False,
                'fail_description': False,
            })
            try:
                record._get_processor().process()
            except Exception as exc:
                _logger.exception(
                    'Supplier automation failed for mail log %s', record.id,
                )
                reason = record.env.ref(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    raise_if_not_found=False,
                )
                record.write({
                    'state': 'failed',
                    'processing_finished': fields.Datetime.now(),
                    'fail_reason_id': reason.id if reason else False,
                    'fail_description': str(exc),
                })

# -*- coding: utf-8 -*-

import hashlib

from odoo import api, fields, models
from odoo.tools import html2plaintext


class BoSupplierAutomationMoveChange(models.Model):
    _name = 'bo.supplier.automation.move.change'
    _description = 'Supplier Bill Accountant Change Log'
    _order = 'date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(compute='_compute_name', store=True)
    date = fields.Datetime(
        string='Date',
        default=fields.Datetime.now,
        required=True,
        index=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='User',
        default=lambda self: self.env.user,
        required=True,
        index=True,
    )
    move_id = fields.Many2one(
        'account.move',
        string='Vendor Bill',
        required=True,
        ondelete='cascade',
        index=True,
    )
    mail_log_id = fields.Many2one(
        'bo.supplier.automation.mail.log',
        string='Mail Log',
        related='move_id.mail_log_id',
        store=True,
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        related='move_id.partner_id',
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='move_id.company_id',
        store=True,
        index=True,
    )
    line_id = fields.Many2one(
        'account.move.line',
        string='Invoice Line',
        ondelete='set null',
        index=True,
    )
    section = fields.Selection(
        selection=[
            ('header', 'Header'),
            ('line', 'Line'),
        ],
        required=True,
        index=True,
    )
    field_name = fields.Char(string='Field', required=True, index=True)
    field_label = fields.Char(string='Field Label')
    old_value = fields.Text(string='Previous Value')
    new_value = fields.Text(string='New Value')
    change_hash = fields.Char(
        string='Change Hash',
        required=True,
        index=True,
        copy=False,
    )
    auditor_flag = fields.Boolean(
        string='Auditor Flagged',
        help='Set when the auditor AI marks this change as potentially wrong.',
    )
    auditor_comment = fields.Text(string='Auditor Comment')

    _sql_constraints = [
        (
            'change_hash_unique',
            'unique(change_hash)',
            'This accountant change was already logged.',
        ),
    ]

    @api.depends('move_id', 'field_name', 'line_id', 'date')
    def _compute_name(self):
        for record in self:
            move_name = record.move_id.name or record.move_id.ref or record.move_id.id
            location = record.field_label or record.field_name
            if record.line_id:
                location = '%s / %s' % (location, record.line_id.display_name)
            record.name = '%s — %s' % (move_name, location)

    @api.model
    def _build_change_hash(self, move_id, line_id, field_name, old_value, new_value):
        payload = '|'.join([
            str(move_id or 0),
            str(line_id or 0),
            str(field_name or ''),
            str(old_value or ''),
            str(new_value or ''),
        ])
        return hashlib.sha1(payload.encode('utf-8')).hexdigest()

    @api.model
    def log_change(self, move, field_name, old_value, new_value, line=None, field_label=None):
        """Create a unique change row. Returns the record or empty if duplicate/no-op."""
        if self.env.context.get('bo_sa_skip_change_log'):
            return self.browse()
        if not move or not move.mail_log_id:
            return self.browse()
        old_text = self._stringify(old_value)
        new_text = self._stringify(new_value)
        if old_text == new_text:
            return self.browse()
        change_hash = self._build_change_hash(
            move.id,
            line.id if line else 0,
            field_name,
            old_text,
            new_text,
        )
        existing = self.sudo().search([('change_hash', '=', change_hash)], limit=1)
        if existing:
            return existing
        return self.sudo().create({
            'move_id': move.id,
            'line_id': line.id if line else False,
            'section': 'line' if line else 'header',
            'field_name': field_name,
            'field_label': field_label or field_name,
            'old_value': old_text,
            'new_value': new_text,
            'change_hash': change_hash,
            'user_id': self.env.uid,
            'date': fields.Datetime.now(),
        })

    @api.model
    def _stringify(self, value):
        if value is False or value is None:
            return ''
        if isinstance(value, models.BaseModel):
            return ', '.join(value.mapped('display_name')) if value else ''
        if isinstance(value, (list, tuple, set)):
            return ', '.join(sorted(str(item) for item in value))
        if isinstance(value, str) and ('<' in value and '>' in value):
            return html2plaintext(value).strip()
        return str(value).strip()

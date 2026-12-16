# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

TRACKED_MOVE_FIELDS = (
    'partner_id',
    'ref',
    'invoice_date',
    'date',
    'journal_id',
    'currency_id',
    'invoice_payment_term_id',
    'narration',
    'invoice_origin',
)
TRACKED_LINE_FIELDS = (
    'name',
    'quantity',
    'price_unit',
    'product_id',
    'tax_ids',
    'account_id',
    'discount',
)
# Vendor bills and vendor credit notes created by this app (mail_log_id set).
TRACKED_MOVE_TYPES = ('in_invoice', 'in_refund')
# Odoo 17 sets display_type='product' on invoice product lines. Only skip
# structural/tax/payment lines, not the lines the accountant edits.
SKIP_LINE_DISPLAY_TYPES = (
    'line_section',
    'line_note',
    'tax',
    'cogs',
    'payment_term',
    'rounding',
    'discount',
    'epd',
)


def _snapshot_tracked_value(record, field_name):
    """Copy the value so Many2many (tax_ids) is not reread after write."""
    field = record._fields[field_name]
    value = record[field_name]
    if field.type in ('many2many', 'one2many'):
        return ', '.join(value.mapped('display_name'))
    if field.type == 'many2one':
        return value
    return value


class AccountMove(models.Model):
    _inherit = 'account.move'

    mail_log_id = fields.Many2one(
        'bo.supplier.automation.mail.log',
        string='Supplier Mail Log',
        copy=False,
        index=True,
    )
    state = fields.Selection(
        selection_add=[('manual_review', 'Pending Manual Review')],
        ondelete={'manual_review': 'set default'},
    )
    dian_ack_state = fields.Selection(
        selection=[
            ('not_applicable', 'Not Applicable'),
            ('pending', 'Pending'),
            ('success', 'Success'),
            ('failed', 'Failed'),
            ('skipped', 'Skipped'),
        ],
        string='DIAN Acknowledgment',
        default='not_applicable',
        copy=False,
        tracking=True,
    )
    dian_ack_error = fields.Text(
        string='DIAN Acknowledgment Error',
        copy=False,
    )
    auditor_review_state = fields.Selection(
        selection=[
            ('not_run', 'Not Run'),
            ('ok', 'OK'),
            ('observaciones', 'Observations'),
            ('error', 'Error'),
        ],
        string='Auditor Review',
        default='not_run',
        copy=False,
        tracking=True,
    )
    auditor_notes = fields.Text(
        string='Auditor Verification Notes',
        copy=False,
    )
    fiscal_analysis = fields.Text(
        string='Tax Expert Analysis',
        copy=False,
        help='Independent analysis from the accounting agent that created the bill. '
             'The auditor writes in Auditor Verification Notes, not here.',
    )
    auditor_reviewed_at = fields.Datetime(
        string='Auditor Reviewed At',
        copy=False,
        readonly=True,
    )
    accountant_change_ids = fields.One2many(
        'bo.supplier.automation.move.change',
        'move_id',
        string='Accountant Changes',
    )
    accountant_change_count = fields.Integer(
        compute='_compute_accountant_change_count',
    )

    @api.depends('accountant_change_ids')
    def _compute_accountant_change_count(self):
        Change = self.env['bo.supplier.automation.move.change']
        grouped = Change.read_group(
            [('move_id', 'in', self.ids)],
            ['move_id'],
            ['move_id'],
        )
        counts = {
            item['move_id'][0]: item['move_id_count']
            for item in grouped
            if item.get('move_id')
        }
        for move in self:
            move.accountant_change_count = counts.get(move.id, 0)

    @api.depends(
        'journal_id',
        'move_type',
        'ei_type_document',
        'ei_is_correction_without_reference',
    )
    def _compute_resolution(self):
        """Assign journal DIAN resolution even when ei_type_document is still empty.

        Upstream Jorels computes resolution from ``journal_id`` only but reads
        ``ei_type_document``. For vendor bills, ``ei_type_document`` becomes
        ``doc_support`` only after ``resolution_id`` points to a type-12
        resolution. On create that circular order leaves documento soporte
        bills without resolution even when the support journal has one.
        """
        if 'resolution_invoice_id' not in self.env['account.journal']._fields:
            return super()._compute_resolution()
        for rec in self:
            journal = rec.journal_id
            if not journal:
                rec.resolution_id = False
                continue
            type_edi = rec.ei_type_document
            if not type_edi:
                is_debit = bool(
                    ('debit_origin_id' in rec._fields and rec.debit_origin_id)
                    or rec.ei_is_correction_without_reference
                )
                if rec.move_type in ('out_invoice', 'in_invoice'):
                    type_edi = 'debit_note' if is_debit else 'invoice'
                elif rec.move_type in ('out_refund', 'in_refund'):
                    type_edi = 'credit_note'
            if (
                type_edi in ('invoice', 'doc_support')
                and journal.resolution_invoice_id
            ):
                rec.resolution_id = journal.resolution_invoice_id
            elif (
                type_edi in ('credit_note', 'note_support')
                and journal.resolution_credit_note_id
            ):
                rec.resolution_id = journal.resolution_credit_note_id
            elif (
                type_edi == 'debit_note'
                and journal.resolution_debit_note_id
            ):
                rec.resolution_id = journal.resolution_debit_note_id
            else:
                rec.resolution_id = False

    @api.depends('date', 'auto_post', 'state')
    def _compute_hide_post_button(self):
        super()._compute_hide_post_button()
        for record in self:
            if record.state != 'manual_review':
                continue
            record.hide_post_button = bool(
                record.auto_post != 'no'
                and record.date
                and record.date > fields.Date.context_today(record)
            )

    def action_post(self):
        review_moves = self.filtered(lambda move: move.state == 'manual_review')
        if review_moves:
            review_moves.write({'state': 'draft'})
        return super().action_post()

    def _bo_sa_vendor_bill_eligible(self):
        """Vendor bills/credit notes managed by Supplier Automation."""
        return self.filtered(
            lambda move: (
                move.move_type in TRACKED_MOVE_TYPES
                and move.mail_log_id
            )
        )

    def _bo_sa_posted_bills(self):
        """Posted invoices/bills (any document, not only SA-linked)."""
        return self.filtered(
            lambda move: move.is_invoice(include_receipts=True) and move.state == 'posted'
        )

    def _bo_sa_has_reset_to_draft_group(self):
        return self.env.user.has_group(
            'bo_supplier_automation.group_bo_supplier_automation_reset_draft'
        )

    def _bo_sa_moves_requiring_reset_group(self):
        """Invoices whose state cannot return to draft without the group.

        Cancelled invoices keep the standard Odoo reset. Posted invoices and
        any other state (for example Pending Manual Review) require the group.
        """
        return self.filtered(
            lambda move: (
                move.is_invoice(include_receipts=True)
                and move.state not in ('draft', 'cancel', False)
            )
        )

    def _bo_sa_check_reset_to_draft_permission(self):
        """Block invoice -> draft without the dedicated security group."""
        if not self._bo_sa_moves_requiring_reset_group():
            return
        if not self._bo_sa_has_reset_to_draft_group():
            raise UserError(_(
                'You do not have permission to reset invoices to Draft. '
                'Ask an administrator to grant the group '
                '"Supplier Automation / Reset invoice to Draft".'
            ))

    @api.depends('restrict_mode_hash_table', 'state', 'move_type')
    def _compute_show_reset_to_draft_button(self):
        super()._compute_show_reset_to_draft_button()
        if not self._bo_sa_has_reset_to_draft_group():
            return
        for move in self:
            if (
                move.is_invoice(include_receipts=True)
                and move.state not in ('draft', False)
                and not move.restrict_mode_hash_table
            ):
                move.show_reset_to_draft_button = True

    def button_draft(self):
        self._bo_sa_check_reset_to_draft_permission()
        # Core only accepts posted and cancel, and blocks posted moves that
        # still need a cancellation request. With the group, every other
        # invoice state goes back to draft as well.
        extra = self.browse()
        standard = self.browse()
        if self._bo_sa_has_reset_to_draft_group():
            for move in self:
                if move.state == 'draft':
                    continue
                if move.is_invoice(include_receipts=True) and (
                    move.state not in ('posted', 'cancel')
                    or move.need_cancel_request
                ):
                    extra |= move
                else:
                    standard |= move
        else:
            standard = self
        if extra:
            posted_or_cancel = extra.filtered(
                lambda move: move.state in ('posted', 'cancel')
            )
            if posted_or_cancel:
                posted_or_cancel._check_draftable()
                posted_or_cancel.mapped('line_ids.analytic_line_ids').unlink()
                posted_or_cancel.mapped('line_ids').remove_move_reconcile()
            extra.with_context(bo_sa_skip_reset_draft_check=True).write({
                'state': 'draft',
            })
        if standard:
            return super(AccountMove, standard).button_draft()
        return True

    def action_bo_sa_set_manual_review(self):
        """Move eligible draft vendor bills to Pending Manual Review."""
        if not self.env.user.has_group(
            'bo_supplier_automation.group_bo_supplier_automation_send_manual_review'
        ):
            raise UserError(_(
                'You do not have permission to send bills to Manual Review. '
                'Ask an administrator to grant the group '
                '"Supplier Automation / Send bill to Manual Review".'
            ))
        moves = self._bo_sa_vendor_bill_eligible().filtered(
            lambda move: move.state == 'draft'
        )
        if not moves:
            raise UserError(_(
                'Only draft vendor bills linked to Supplier Automation '
                'can be sent to Manual Review.'
            ))
        moves.with_context(bo_sa_skip_change_log=True).write({
            'state': 'manual_review',
        })
        for move in moves:
            move.message_post(
                body=_(
                    'Moved to <b>Pending Manual Review</b> by %(user)s.'
                ) % {'user': self.env.user.display_name},
                subtype_xmlid='mail.mt_note',
            )
        return True

    @api.model
    def _bo_sa_remove_legacy_reset_server_action(self):
        """Drop the old Action-menu reset if a previous install created it.

        ``<delete>`` logs a full traceback when the XML ID was never installed.
        """
        action = self.env.ref(
            'bo_supplier_automation.action_server_bo_sa_reset_to_draft',
            raise_if_not_found=False,
        )
        if action:
            action.unlink()

    def action_bo_sa_reset_to_draft(self):
        """Reset an invoice/bill to Draft from any state (requires group)."""
        moves = self.filtered(
            lambda move: move.is_invoice(include_receipts=True) and move.state != 'draft'
        )
        if not moves:
            raise UserError(_(
                'Only invoices that are not already in Draft can be reset to Draft.'
            ))
        # Permission is enforced inside button_draft().
        moves.with_context(bo_sa_skip_change_log=True).button_draft()
        for move in moves:
            move.message_post(
                body=_(
                    'Reset to <b>Draft</b> by %(user)s.'
                ) % {'user': self.env.user.display_name},
                subtype_xmlid='mail.mt_note',
            )
        return True
    def write(self, vals):
        if (
            vals.get('state') == 'draft'
            and not self.env.context.get('bo_sa_skip_reset_draft_check')
        ):
            # Cover direct state writes that bypass button_draft().
            self._bo_sa_check_reset_to_draft_permission()
        Change = self.env['bo.supplier.automation.move.change']
        snapshots = []
        tracked = [name for name in TRACKED_MOVE_FIELDS if name in vals]
        skip = self.env.context.get('bo_sa_skip_change_log')
        if tracked and not skip:
            for move in self:
                if move.move_type not in TRACKED_MOVE_TYPES or not move.mail_log_id:
                    continue
                snapshots.append((move, {
                    name: _snapshot_tracked_value(move, name) for name in tracked
                }))
        res = super().write(vals)
        for move, old_vals in snapshots:
            for field_name, old_value in old_vals.items():
                Change.log_change(
                    move,
                    field_name,
                    old_value,
                    _snapshot_tracked_value(move, field_name),
                    field_label=move._fields[field_name].string,
                )
        return res

    def action_open_accountant_changes(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Accountant Changes'),
            'res_model': 'bo.supplier.automation.move.change',
            'view_mode': 'tree,form',
            'domain': [('move_id', '=', self.id)],
            'context': {'default_move_id': self.id},
        }


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _bo_sa_should_log_change(self):
        self.ensure_one()
        move = self.move_id
        return bool(
            move
            and move.move_type in TRACKED_MOVE_TYPES
            and move.mail_log_id
            and self.display_type not in SKIP_LINE_DISPLAY_TYPES
        )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if self.env.context.get('bo_sa_skip_change_log'):
            return lines
        Change = self.env['bo.supplier.automation.move.change']
        for line in lines:
            if not line._bo_sa_should_log_change():
                continue
            for field_name in TRACKED_LINE_FIELDS:
                Change.log_change(
                    line.move_id,
                    field_name,
                    False,
                    _snapshot_tracked_value(line, field_name),
                    line=line,
                    field_label=line._fields[field_name].string,
                )
        return lines

    def write(self, vals):
        Change = self.env['bo.supplier.automation.move.change']
        snapshots = []
        tracked = [name for name in TRACKED_LINE_FIELDS if name in vals]
        skip = self.env.context.get('bo_sa_skip_change_log')
        if tracked and not skip:
            for line in self:
                if not line._bo_sa_should_log_change():
                    continue
                snapshots.append((line, {
                    name: _snapshot_tracked_value(line, name) for name in tracked
                }))
        res = super().write(vals)
        for line, old_vals in snapshots:
            for field_name, old_value in old_vals.items():
                Change.log_change(
                    line.move_id,
                    field_name,
                    old_value,
                    _snapshot_tracked_value(line, field_name),
                    line=line,
                    field_label=line._fields[field_name].string,
                )
        return res

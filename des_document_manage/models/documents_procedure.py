from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class DocumentsProcedure(models.Model):
    _name = 'documents.procedure'
    _description = 'Document Procedure'
    _order = 'document_manage_id, sequence, id'
    _inherit = ['mail.thread', 'mail.activity.mixin']


    name = fields.Char(required=True, help="Name of the procedure.")
    description = fields.Text(help="Description of the procedure details.")
    sequence = fields.Integer(default=10, index=True, group_operator="min",
        help="Sequence order for procedures.")
    procedure_sequence = fields.Integer(string='Procedure Order', store=True,
        compute='_compute_procedure_sequence',
        help="Automatic sequence number within the document management group.")
    document_id = fields.Many2one('documents.document', string='Document',
        ondelete='restrict',help="Reference to the associated document for this procedure.")
    step_ids = fields.One2many('documents.procedure.step', 'procedure_id', copy=True,
        string='Steps', help="Steps associated with the procedure.")
    step_id = fields.Many2one('documents.procedure.step', string='Step')
    is_completed = fields.Boolean( string='Completed', tracking=True,
        compute='_compute_is_completed', store=True, copy=False,
        help="Indicates whether all steps in the procedure are completed.")
    document_manage_id = fields.Many2one('documents.manage',
        string='Document Management', ondelete='cascade',
        help="Reference to the document management record for this procedure.")
    user_id = fields.Many2one('res.users', string='User',
        help="User associated with the procedure.")

    def action_add_step(self):
        """Add selected procedure to procedure_ids."""
        self.ensure_one()
        # Check if procedure already exists in procedure_ids
        if self.step_id and self.step_id.id not in self.step_ids.ids:
            self.write({'step_ids': [(4, self.step_id.id)]})
            # Clear the procedure_id field after adding
            self.step_id = False
        else:
            raise ValidationError(_("This step is already added to the list."))
        return True

    # Compute the actual sequence number within a document management group.
    @api.depends('document_manage_id', 'sequence')
    def _compute_procedure_sequence(self):
        for document_manage in self.mapped('document_manage_id'):
            procedures = self.search([('document_manage_id', '=', document_manage.id)], order='sequence, id')
            for i, procedure in enumerate(procedures, 1):
                procedure.procedure_sequence = i

    # Override create to set default sequence and document_id if not provided.
    @api.model_create_multi
    def create(self, vals_list):
        if not isinstance(vals_list, list):
            vals_list = [vals_list]
            # Set sequence number if not provided
            if not vals.get('sequence'):
                max_sequence = self.search([
                    ('document_manage_id', '=', vals.get('document_manage_id'))
                ], order='sequence desc', limit=1).sequence
                vals['sequence'] = (max_sequence or 0) + 10
        return super().create(vals_list)

    # Override write to handle sequence changes and recalculate procedure order.
    def write(self, vals):
        res = super().write(vals)
        if 'sequence' in vals:
            # Recompute procedure_sequence for affected records
            self._compute_procedure_sequence()
        return res

    # Compute whether the procedure is completed based on its steps completion status.
    @api.depends('step_ids.is_completed', 'step_ids')
    def _compute_is_completed(self):
        for procedure in self:
            if procedure.step_ids:
                procedure.is_completed = all(step.is_completed for step in procedure.step_ids)
            else:
                procedure.is_completed = False

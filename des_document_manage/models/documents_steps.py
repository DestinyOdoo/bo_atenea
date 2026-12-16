from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class DocumentsProcedureStep(models.Model):
    _name = 'documents.procedure.step'
    _description = 'Procedure Step'
    _order = 'sequence, id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(required=True, help="Name of the Step")
    sequence = fields.Integer(default=10, help="Sequence of the Step")
    description = fields.Text(help="Description of the Step")
    procedure_id = fields.Many2one('documents.procedure', string='Procedure',
        required=True, ondelete='cascade', help="Procedure of the Step")
    is_completed = fields.Boolean(string='Completed', tracking=True,
        copy=False, help="Complition Status of the Step")
    user_id = fields.Many2one('res.users', string='User',
        help="User assigned to this step.")

    @api.model_create_multi
    def create(self, vals_list):
        if not isinstance(vals_list, list):
            vals_list = [vals_list]
        for vals in vals_list:
            if not vals.get('procedure_id'):
                raise ValidationError(
                    _('A procedure must be specified when creating a procedure step.')
                )
        records = super().create(vals_list)
        for record in records:
            record.sudo().procedure_id._compute_is_completed()
        return records

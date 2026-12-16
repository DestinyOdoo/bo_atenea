
from odoo import models, fields, api, exceptions, _


class WorkGroup(models.Model):
    """This Class is used to define fields and methods for Work Group."""

    _name = "work.group"
    _description = "Work Group"

    name = fields.Char()
    description = fields.Text()
    function_executed_ids = fields.Many2many(
        'function.executed', 'work_group_function_executed_default_rel',
        'work_group_id', 'function_executed_id', string='Function Executed')
    is_default = fields.Boolean('Is Default?')

    @api.constrains("is_default")
    def check_only_one_default_type(self):
        default_task_type = self.search([("is_default", "=", True)])
        if default_task_type and len(default_task_type.ids) > 1:
            raise exceptions.ValidationError(
                _("You can only have one default - %s.")
                % default_task_type.mapped("name"))


    def action_work_group_client_true(self):
        work_group_rec = self.env['work.group'].search(
            [('name', '=', 'Client')], limit=1)
        if not work_group_rec:
            work_group_rec = self.env['work.group'].create({
                'name': 'Client',
                'is_default': True
            })
        if work_group_rec and not work_group_rec.is_default:
            work_group_rec.is_default = True

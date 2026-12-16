from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ExternalTeam(models.Model):
    _name = 'external.team'
    _description = 'External Team'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='External Team Name',
        required=True,
        index=True,
        tracking=True,
        help='Name of the external support team'
    )
    description = fields.Text(
        string='Team Description',
        help='Detailed description of the external team'
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        tracking=True,
        help='Enable or disable this external team'
    )
    vendor_id = fields.Many2many(
        'res.users',
        'external_team_users_rel',
        'team_id',
        'user_id',
        string="External Team Members",
        tracking=True,
        domain=[('share', '=', True)],
        help='Portal users who are part of this external team'
    )
    internal_member_id = fields.Many2many(
        'res.users',
        'external_team_users_rel',
        'team_id',
        'user_id',
        string="Internal Team Members",
        tracking=True,
        domain=[('share', '=', False)],
        help='Internal users associated with this external team'
    )
    leader_id = fields.Many2one(
        'res.users',
        string='External Team Leader',
        tracking=True,
        domain=[('share', '=', True)],
        help='Leader of the external team'
    )
    internal_leader_id = fields.Many2one(
        'res.users',
        string='Internal Team Leader',
        tracking=True,
        domain=[('share', '=', False)],
        help='Internal leader overseeing the external team'
    )

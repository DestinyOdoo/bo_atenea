from odoo import api, fields, models, _
import secrets


class BoApiKey(models.Model):
    _name = "bo.api.key"
    _description = "External API Key"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        string="Name",
        required=True,
        tracking=True,
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    api_key = fields.Char(
        string="API Key",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        default=lambda self: secrets.token_urlsafe(32),
    )
    api_secret = fields.Char(
        string="API Secret",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        default=lambda self: secrets.token_urlsafe(32),
        help="Second factor used to validate that the caller has rights.",
    )
    access_level = fields.Selection(
        selection=[
            ("read", "Read only"),
            ("write", "Read and write"),
        ],
        string="Access Level",
        required=True,
        default="read",
        tracking=True,
        help="Controls whether this key can only consume GET endpoints or also create data.",
    )
    allowed_ips = fields.Char(
        string="Allowed IPs (optional)",
        help="Comma-separated list of IPs allowed to use this key. "
        "Leave empty to allow any IP.",
    )
    note = fields.Text(string="Notes")

    _sql_constraints = [
        ("api_key_unique", "unique(api_key)", "API Key must be unique."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            api_key = (vals.get("api_key") or "").strip()
            api_secret = (vals.get("api_secret") or "").strip()
            if not api_key:
                vals["api_key"] = secrets.token_urlsafe(32)
            if not api_secret:
                vals["api_secret"] = secrets.token_urlsafe(32)
        return super().create(vals_list)

    def regenerate_credentials(self):
        for rec in self:
            rec.write(
                {
                    "api_key": secrets.token_urlsafe(32),
                    "api_secret": secrets.token_urlsafe(32),
                }
            )


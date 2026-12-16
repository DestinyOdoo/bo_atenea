from odoo import api, fields, models, _


class BoApiRequestLog(models.Model):
    _name = "bo.api.request.log"
    _description = "External API Request Log"
    _order = "create_date desc"

    name = fields.Char(
        string="Request",
        compute="_compute_name",
        store=True,
    )
    datetime = fields.Datetime(
        string="Date",
        default=fields.Datetime.now,
        index=True,
    )
    api_key_id = fields.Many2one(
        comodel_name="bo.api.key",
        string="API Key",
        ondelete="set null",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    method = fields.Char(string="HTTP Method")
    endpoint = fields.Char(string="Endpoint")
    status_code = fields.Integer(string="Status Code")
    success = fields.Boolean(string="Success", default=False)
    error_message = fields.Char(string="Error Message")
    request_payload = fields.Text(string="Request Payload")
    response_payload = fields.Text(string="Response Payload")

    @api.depends("method", "endpoint", "status_code")
    def _compute_name(self):
        for rec in self:
            rec.name = "%s %s (%s)" % (
                rec.method or "",
                rec.endpoint or "",
                rec.status_code or "",
            )


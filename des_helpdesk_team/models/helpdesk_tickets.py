from odoo import models, fields, api
from odoo.exceptions import ValidationError


class HelpdeskTicket(models.Model):
    _inherit = 'helpdesk.ticket'

    # External Team Fields
    external_team_id = fields.Many2one(
        'external.team',
        string='External Team',
        tracking=True,
        help='Select the external team associated with this ticket',
        domain=[('active', '=', True)]
    )
    external_team_leader_id = fields.Many2one(
        'res.users',
        string='External Team Leader',
        related='external_team_id.leader_id',
        readonly=True,
        help='Leader of the selected external team'
    )
    external_team_member_id = fields.Many2one(
        'res.users',
        string='Assign External Member',
        tracking=True,
        help='Specific external team member assigned to this ticket',
        domain="[('id', 'in', external_team_id_vendor_ids)]"
    )
    external_team_id_vendor_ids = fields.Many2many(
        'res.users',
        compute='_compute_external_team_vendor_ids',
        store=False,
        help='Computed field of vendor IDs in the external team'
    )

    # Approval Fields
    is_approved = fields.Boolean(
        string='Ticket Approved',
        default=False,
        tracking=True,
        help='Indicates if the ticket has been approved'
    )
    approver_id = fields.Many2one(
        'res.users',
        string='Approver',
        tracking=True,
        domain=[('share', '=', False)]
    )
    is_check = fields.Boolean(string='Approve_Check')

    # Attachment and Document Fields
    ticket_attachments = fields.Many2many(
        'ir.attachment',
        'helpdesk_ticket_attachment_rel',
        'ticket_id',
        'attachment_id',
        string='Attachments',
        tracking=True
    )
    portal_url = fields.Char(
        string='Portal URL',
        compute='_compute_portal_url',
        store=False
    )
    document_folder_id = fields.Many2one(
        'documents.folder',
        string='Document Folder',
        copy=False
    )

    @api.depends()
    def _compute_portal_url(self):
        """Compute the portal URL for the ticket"""
        for record in self:
            record.portal_url = record.get_portal_ticket_url()

    def _handle_notifications(self):
        """Handle all notification sending in one place"""
        if self.partner_id and self.partner_id.email:
            try:
                self._send_customer_notification()
                self.message_post(body=f"Customer notification sent to: {self.partner_id.email}")
            except Exception as e:
                self.message_post(body=f"Failed to send customer notification: {str(e)}")

        if self.vendor_id and self.vendor_id.email:
            try:
                self._send_vendor_notification()
                self.message_post(body=f"Vendor notification sent to: {self.vendor_id.email}")
            except Exception as e:
                self.message_post(body=f"Failed to send vendor notification: {str(e)}")

        if self.approver_id and self.approver_id.email:
            try:
                self._send_approver_notification()
                self.message_post(body=f"Approver notification sent to: {self.approver_id.email}")
            except Exception as e:
                self.message_post(body=f"Failed to send approver notification: {str(e)}")

    def _send_notification_with_template(self, template_xml_id, recipient_email, recipient_name, attachment_ids=None):
        """Generic method to send notifications using templates"""
        if not recipient_email:
            raise ValidationError(f"{recipient_name} has no email address")

        template = self.env.ref(template_xml_id)
        ctx = {
            'ticket_link': self.get_portal_ticket_url(),
            'ticket_id': self.id,
            'ticket_name': self.name or 'Untitled Ticket',
            'object': self,
        }

        mail_values = {
            'email_to': recipient_email,
            'attachment_ids': attachment_ids or []
        }

        try:
            template.sudo().with_context(**ctx).send_mail(
                self.id,
                force_send=True,
                email_values=mail_values
            )
            return True
        except Exception as e:
            self.message_post(body=f"Failed to send notification to {recipient_name}: {str(e)}")
            return False

    # def _send_customer_notification(self):
    #     """Send email notification to customer"""
    #     return self._send_notification_with_template(
    #         'des_helpdesk_team.customer_ticket_notification',
    #         self.partner_id.email,
    #         'Customer'
    #     )

    def _send_vendor_notification(self):
        """Send email notification to assigned vendor"""
        return self._send_notification_with_template(
            'des_helpdesk_team.vendor_ticket_notification',
            self.vendor_id.email,
            'Vendor'
        )

    def _send_approver_notification(self):
        """Send email notification to ticket approver"""
        return self._send_notification_with_template(
            'des_helpdesk_team.approver_ticket_notification',
            self.approver_id.email,
            'Approver'
        )

    def _send_external_team_notification(self, ticket):
        """Send notification to external team leader"""
        return self._send_notification_with_template(
            'des_helpdesk_team.external_team_ticket_assignment',
            ticket.external_team_id.leader_id.email,
            'External Team Leader',
            self.ticket_attachments.ids
        )

    def _send_external_team_member_notification(self):
        """Send notification to external team member"""
        return self._send_notification_with_template(
            'des_helpdesk_team.external_team_member_ticket_assignment',
            self.external_team_member_id.email,
            'External Team Member',
            self.ticket_attachments.ids
        )

    def get_portal_ticket_url(self):
        """Generate the portal URL for the ticket"""
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        return f"{base_url}/helpdesk/ticket/{self.id}"

    @api.depends('external_team_id')
    def _compute_external_team_vendor_ids(self):
        """Compute vendor IDs for external team"""
        for record in self:
            record.external_team_id_vendor_ids = record.external_team_id.vendor_id

    @api.model_create_multi
    def create(self, vals_list):
        # First create the tickets
        tickets = super().create(vals_list)

        # Handle documents and notifications
        for ticket in tickets:
            # Handle attachments if present
            for vals in vals_list:
                if vals.get('ticket_attachments'):
                    attachments = []
                    for command in vals['ticket_attachments']:
                        if isinstance(command, (list, tuple)):
                            if command[0] == 4:  # LINK
                                attachment = self.env['ir.attachment'].browse(command[1])
                                if attachment.exists():
                                    attachments.append(attachment)
                            elif command[0] == 6:  # REPLACE
                                if len(command) > 2:
                                    for attachment_id in command[2]:
                                        attachment = self.env['ir.attachment'].browse(attachment_id)
                                        if attachment.exists():
                                            attachments.append(attachment)

                    # Create documents for all valid attachments
                    for attachment in attachments:
                        ticket._handle_document_creation(attachment)

            # Send notifications
            ticket._handle_notifications()

        return tickets

    def write(self, vals):
        # Perform the write operation
        result = super().write(vals)

        # Handle documents
        if vals.get('ticket_attachments'):
            attachments = []
            for command in vals['ticket_attachments']:
                if isinstance(command, (list, tuple)):
                    if command[0] == 4:  # LINK
                        attachment = self.env['ir.attachment'].browse(command[1])
                        if attachment.exists():
                            attachments.append(attachment)
                    elif command[0] == 6:  # REPLACE
                        if len(command) > 2:
                            for attachment_id in command[2]:
                                attachment = self.env['ir.attachment'].browse(attachment_id)
                                if attachment.exists():
                                    attachments.append(attachment)

            # Create documents for all valid attachments
            for attachment in attachments:
                self._handle_document_creation(attachment)

        # # Send notifications if relevant fields changed
        if any(field in vals for field in ['partner_id', 'vendor_id', 'approver_id']):
            self._handle_notifications()

        return result

    def action_send_notification_team_leader(self):
        """Action method for sending notification to external team leader"""
        for ticket in self:
            if not ticket.external_team_id:
                raise ValidationError("No external team assigned to this ticket")

            if not ticket.external_team_leader_id:
                raise ValidationError("No team leader assigned for the selected external team")

            success = ticket._send_external_team_notification(ticket)
            if success:
                ticket.write({
                    'is_approved': True,
                    'approver_id': self.env.user.id
                })
                ticket.message_post(
                    body=f"""
                    Approval notification sent to external team leader: {ticket.external_team_leader_id.name}<br/>
                    Email sent to: {ticket.external_team_id.leader_id.email}
                    """
                )

    def action_send_notification_team_member(self):
        """Action method for sending notification to external team member"""
        for ticket in self:
            if not ticket.external_team_member_id:
                raise ValidationError("No external team member assigned to this ticket")

            success = ticket._send_external_team_member_notification()
            if success:
                ticket.write({
                    'is_approved': True,
                    'approver_id': self.env.user.id
                })
                ticket.message_post(
                    body=f"""
                    Approval notification sent to external team member: {ticket.external_team_member_id.name}<br/>
                    Email sent to: {ticket.external_team_member_id.email}
                    """
                )

    @api.onchange('external_team_id')
    def _onchange_external_team(self):
        """Clear member selection when team changes"""
        self.external_team_member_id = False
        self.is_approved = False  # Reset approval status when team changes

    def _create_document_folders(self):
        """Create folder structure in documents module with tickets directly under Helpdesk root"""
        DocumentFolder = self.env['documents.folder']

        # Create or get Helpdesk root folder
        helpdesk_folder = DocumentFolder.search([
            ('name', '=', 'Helpdesk Tickets'),
            ('parent_folder_id', '=', False)
        ], limit=1)

        if not helpdesk_folder:
            helpdesk_folder = DocumentFolder.sudo().create({
                'name': 'Helpdesk Tickets',
                'description': 'Root folder for helpdesk tickets'
            })

        # Create ticket-specific folder directly under Helpdesk root
        ticket_folder_name = f"Ticket #{self.name}"
        ticket_folder = DocumentFolder.search([
            ('name', '=', ticket_folder_name),
            ('parent_folder_id', '=', helpdesk_folder.id)
        ], limit=1)

        if not ticket_folder:
            ticket_folder = DocumentFolder.create({
                'name': ticket_folder_name,
                'parent_folder_id': helpdesk_folder.id,
                'description': f'Documents for ticket {self.name}'
            })

        return ticket_folder

    def _handle_document_creation(self, attachment):
        """Create document record for attachment"""
        Documents = self.env['documents.document']

        # Create folder structure if it doesn't exist
        if not self.document_folder_id:
            self.document_folder_id = self._create_document_folders()

        # Create document
        document = Documents.sudo().create({
            'name': attachment.name,
            'folder_id': self.document_folder_id.id,
            'attachment_id': attachment.id,
            'owner_id': self.env.user.id,
            'partner_id': self.partner_id.id if self.partner_id else False,
            'res_model': self._name,
            'res_id': self.id,
        })

        return document


class HelpdeskStage(models.Model):
    _inherit = 'helpdesk.stage'

    stage_is_approved = fields.Boolean(
        string='Stage Approved',
        default=False,
        help='Indicates if the ticket has been approved')

    def _valid_field_parameter(self, field, name):
        # allow tracking on models inheriting from 'helpdesk.stage'
        return name == 'tracking' or super()._valid_field_parameter(field, name)

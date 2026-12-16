from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime, timedelta


class Document(models.Model):
    _inherit = 'documents.document'
    _mail_post_access = 'read'

    expiration_date = fields.Date(
        string='Due Date',
        tracking=True,
        help="Date when this document will expire"
    )
    days_until_expiry = fields.Integer(
        string='Days Until Expiry',
        compute='_compute_days_until_expiry',
        store=True,
        help="Number of days until the document expires"
    )
    status_id = fields.Many2one(
        comodel_name='document.status',
        string='Status',
        tracking=True,
        help="The current status of the document"
    )
    last_reminder_date = fields.Date(
        string='Last Reminder Date',
        help="Date when last reminder was sent"
    )
    is_reminder = fields.Boolean(
        string='Alerts?',
        default=True,
        help="Enable/disable alerts for this document"
    )
    last_status_id = fields.Many2one(
        comodel_name='document.status',
        string='Last Status',
        help="Previous status of the document"
    )
    reminder_frequency_type = fields.Selection(
        [('day', 'Day'),
        ('week', 'Week'),
        ('month', 'Month')],
        string="Reminder Frequency Type",
        default='day',
        help="Choose the frequency type for reminders"
    )

    # Post a message to document's chatter.
    def _post_chatter_message(self, message, message_type='notification'):
        self.message_post(
            body=message,
            message_type=message_type,
            subtype_id=self.env.ref('mail.mt_note').id
        )

    # Create an alert history record.
    def _create_alert_history(self, recipients, alert_type, state='sent', error_message=False):
        history_vals = {
            'document_id': f'{self._name},{self.id}',
            'recipient_ids': [(6, 0, recipients.mapped('user_ids').ids)],
            'state': state,
            'error_message': error_message,
        }

        history = self.env['contract.alert.history'].create(history_vals)

        # Post creation message in chatter
        self._post_chatter_message(_(
            "Alert History created for %(alert_type)s alert<br/>"
            "Recipients: %(recipients)s<br/>"
            "Initial State: %(state)s"
        ) % {
            'alert_type': alert_type,
            'recipients': ', '.join(recipients.mapped('name')),
            'state': state
        })
        return history

    # Compute the number of days until document expiration.
    @api.depends('expiration_date')
    def _compute_days_until_expiry(self):
        today = fields.Date.today()
        for document in self:
            if document.expiration_date:
                delta = document.expiration_date - today
                document.days_until_expiry = delta.days
            else:
                document.days_until_expiry = False

    # Determine if a status alert should be sent.
    def _should_send_status_alert(self, folder):
        self.ensure_one()
        if not self.is_reminder:
            return False
        if not self.last_reminder_date:
            return True
        if self.status_id != self.last_status_id:
            return True
        days_since_reminder = (fields.Date.today() - self.last_reminder_date).days
        frequency_map = {
            'day': 1,
            'week': 7,
            'month': 30
        }
        return days_since_reminder >= frequency_map.get(self.reminder_frequency_type, 1)

    # Determine if an expiry alert should be sent.
    def _should_send_expiry_alert(self, folder):
        self.ensure_one()
        if not self.is_reminder or not self.expiration_date:
            return False
        if self.days_until_expiry is None:
            return False
        within_threshold = self.days_until_expiry <= 30
        reminder_due = not self.last_reminder_date or \
                      (fields.Date.today() - self.last_reminder_date).days >= 7
        return within_threshold and reminder_due

    # Get recipients based on folder configuration.
    def _get_folder_recipients(self, folder):
        self.ensure_one()
        if not self.is_reminder:
            return self.env['res.partner']
        recipients = self.env['res.partner']
        if folder.recipients_type == 'partner':
            recipients = folder.res_partner_ids
        elif folder.recipients_type == 'group':
            users = self.env['res.users'].search([('groups_id', 'in', folder.alert_group_ids.ids)])
            recipients = users.mapped('partner_id')
        elif folder.recipients_type == 'document_user':
            recipients = folder.document_user_ids
        return recipients.filtered(lambda r: r.email)

    # Send alert email
    def _send_document_alert(self, alert_type, recipients):
        if not recipients:
            message = f"No recipients found for document '{self.name}'"
            self._post_chatter_message(message)
            return False
        try:
            template_ref = f'des_documents_alerts.email_template_document_{alert_type}_alert'
            self._post_chatter_message(_("Starting to send %s alert") % alert_type)
            template = self.env.ref(template_ref)
            if not template:
                message = f"Template not found for alert type '{alert_type}'"
                self._post_chatter_message(message)
                return False

            # Create initial alert history record
            history = self._create_alert_history(
                recipients,
                alert_type,
                'sent'
            )

            successful_sends = 0
            failed_recipients = []
            total_recipients = len(recipients)

            self._post_chatter_message(
                _("Attempting to send alerts to %s recipients") % total_recipients
            )

            for recipient in recipients:
                if not recipient.email:
                    message = f"Skipping recipient {recipient.name} - no email address"
                    failed_recipients.append(recipient.name)
                    self._post_chatter_message(message)
                    continue
                try:
                    # Prepare email context with status_id instead of expiry_state
                    email_context = {
                        'recipient': recipient,
                        'alert_type': alert_type,
                        'days_until_expiry': self.days_until_expiry,
                        'status': self.status_id.name if self.status_id else False,
                        'user': self.env.user,
                    }
                    template.with_context(**email_context).send_mail(
                        self.id,
                        force_send=True,
                        raise_exception=True
                    )
                    successful_sends += 1
                    self._post_chatter_message(_("Successfully sent alert to %s") % recipient.name)
                except Exception as e:
                    failed_recipients.append(recipient.name)
                    self._post_chatter_message(
                        _("Failed to send alert to %s: %s") % (recipient.name, str(e))
                    )
                    continue

            # Update history record with final status
            if history:
                status = 'sent' if successful_sends > 0 else 'failed'
                error_message = None

                if failed_recipients:
                    error_message = f"Failed to send to recipients: {', '.join(failed_recipients)}"

                if successful_sends < total_recipients:
                    status_message = f"Successfully sent to {successful_sends}/{total_recipients} recipients"
                    error_message = f"{error_message}\n{status_message}" if error_message else status_message

                history.write({
                    'state': status,
                    'error_message': error_message
                })

                # Post final status in chatter
                self._post_chatter_message(_(
                    "Alert sending completed"
                    "Status: %(status)s"
                    "Success Rate: %(success)s/%(total)s"
                    "%(error_msg)s"
                ) % {
                    'status': status,
                    'success': successful_sends,
                    'total': total_recipients,
                    'error_msg': error_message or ''
                })

            return successful_sends > 0

        except Exception as e:
            self._post_chatter_message(_("Error sending alert: %s") % str(e))
            if history:
                history.write({
                    'state': 'failed',
                    'error_message': str(e)
                })
            return False

    # Process alerts for all documents.
    def process_document_alerts(self):
        documents = self.search([
            ('is_reminder', '=', True),
            '|',
            ('expiration_date', '!=', False),
            ('status_id', '!=', False)
        ])

        for document in documents:
            try:
                folder = document.folder_id
                if not folder:
                    document._post_chatter_message(_("Skipping alert processing - no folder found"))
                    continue

                recipients = document._get_folder_recipients(folder)
                if not recipients:
                    document._post_chatter_message(_("Skipping alert processing - no recipients found"))
                    continue

                if document._should_send_status_alert(folder):
                    document._post_chatter_message(_("Processing status alert"))
                    if document._send_document_alert('status', recipients):
                        document.write({
                            'last_reminder_date': fields.Date.today(),
                            'last_status_id': document.status_id.id
                        })

                if document._should_send_expiry_alert(folder):
                    document._post_chatter_message(_("Processing expiry alert"))
                    if document._send_document_alert('expiry', recipients):
                        document.write({
                            'last_reminder_date': fields.Date.today()
                        })

            except Exception as e:
                document._post_chatter_message(_("Error during alert processing: %s") % str(e))
                continue

        return True

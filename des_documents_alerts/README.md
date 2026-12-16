# Documents Alert System

## Overview
The **Documents Alert System** is a powerful Odoo module designed to manage contract
renewals and document alerts efficiently. This module allows users to set up alert
rules, receive automated email notifications, and maintain an internal alert system
with a history tracking feature.

---

## Features
- **Alert Rules Configuration**: Create and customize alert rules for documents.
- **Automated Notifications**: Receive email alerts for upcoming document renewals or deadlines.
- **Internal Alert System**: Built-in system for managing alerts within Odoo.
- **Alert History Tracking**: Keep a record of all alerts for better document management.

---

## Installation
1. Ensure the `mail` and `documents` modules are installed in your Odoo instance.
2. Place the `documents_alert_system` module folder into your Odoo addons directory.
3. Update the Odoo app list and install the module from the Apps menu.

---

## Configuration
1. Set up alert schedules using the **Cron Jobs** provided by the module.
2. Customize email templates for alerts in **Settings > Email Templates**.

---

## Technical Details
- **Version**: 17.0.1.0.1
- **Category**: Documents
- **License**: LGPL-3

### Dependencies
- `mail`
- `documents`

---

## Module Data
The following components are included:
- **Security**: Access rules and model security configurations.
- **Views**:
  - Alert history
  - Document folder views
  - Inherited document views
  - Menus for easy navigation
  - Document status tracking
- **Data**:
  - Scheduled actions (cron jobs)
  - Email templates for notifications

---

## Author
- **Author**: Destiny CO SAS
- **Company**: Destiny CO SAS
- **Website**: [https://destiny.ws](https://destiny.ws)

---

## License
This module is licensed under the LGPL-3. Refer to the license file for detailed terms and conditions.

---

## Support
For any queries or support, please reach out to [support@destiny.ws](mailto:support@destiny.ws).

# Helpdesk Vendor Assignment and Notifications Module

## Module Information
- **Name**: Helpdesk Vendor Assignment and Notifications
- **Version**: 17.0.1.0.0  
- **Category**: Helpdesk  
- **License**: LGPL-3  

## Description
This Odoo module enhances the standard helpdesk functionality by introducing a new "Vendor" field for helpdesk tickets. It allows assigning a vendor (Odoo user) to each ticket and provides email notification capabilities based on the vendor assignment. Additionally, the module supports a custom portal view for improved ticket management.

## Features
- **Vendor Assignment**: Assign vendors to helpdesk tickets for better tracking and resolution.  
- **Email Notifications**: Automatically send email notifications to vendors when they are assigned to or updated on a ticket.  



### Dependent Modules
Ensure the following Odoo modules are installed before using this module:  
- `helpdesk`  
- `des_helpdesk_team`  
- `mail`  


## Configuration
### Steps
1. Go to the Helpdesk menu.  
2. Assign vendors to tickets from the form view.  
3. Set up email templates for notification customization.  

### Files Included
- `views/helpdesk_views.xml`: Adds the vendor field and enhances the helpdesk ticket form view.  

## Technical Specifications
- **Odoo Version Compatibility**: 17.0  
- **Installable**: Yes  
- **Application**: No  
- **Auto Install**: No  

## Supported Odoo Versions
- Odoo 17.0  

## Author
**Company**: Destiny CO SAS  
**Website**: [https://destiny.ws](https://destiny.ws)  
**Contact**: [info@destiny.ws](mailto:info@destiny.ws)  

## License
Licensed under LGPL-3. See the LICENSE file for more details.

## Support
For support or inquiries:  
- **Email**: [info@destiny.ws](mailto:info@destiny.ws)  
- **Website**: [https://destiny.ws](https://destiny.ws)  

## Disclaimer
This module is provided as-is. Always test thoroughly in a staging environment before deploying to production.  

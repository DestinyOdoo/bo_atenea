# -*- coding: utf-8 -*-
#
# Destiny S.A.S. - Copyright (2019-2022)
#
# This file is part of partner_extended.
#
# partner_extended is free software: you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# partner_extended is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with partner_extended.  If not, see <https://www.gnu.org/licenses/>.
#
# email: info@destiny.com
#

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class Partner(models.Model):
    _inherit = ['res.partner']

    # -------------------------------------------------------------------------
    # Fiscal information
    # -------------------------------------------------------------------------
    document_type_id = fields.Many2one('l10n_latam.identification.type',
        string="Document Type", help="The type of identification")
    number_wo_digit = fields.Char(string='Número sin Dígito', compute='_compute_vat_parts', store=True)
    digit = fields.Char(string='Dígito de Verificación', compute='_compute_vat_parts', store=True)

    # -------------------------------------------------------------------------
    # Extended supplier information
    # -------------------------------------------------------------------------
    # Section: Supplier information
    contact_person_id = fields.Many2one(
        'res.partner',
        string="Contact Person",
        help="Contact person for this supplier.",
    )
    supplier_contact_phone = fields.Char(
        string="Supplier Contact Phone",
        help="Phone number of the supplier contact person.",
    )
    entry_date = fields.Date(
        string="Entry Date",
        help="Date when the supplier was registered/entered.",
    )
    product_service_id = fields.Many2one(
        "product.product",
        string="Product/Service",
        help="Main product or service provided by this supplier.",
    )
    # Section: Supplier selection evaluation (ratings 0-10)
    quality_rating = fields.Float(
        string="Quality",
        help="Quality rating (0-10).",
        default=0.0,
    )
    price_rating = fields.Float(
        string="Price",
        help="Price rating (0-10).",
        default=0.0,
    )
    customer_service_rating = fields.Float(
        string="Customer Service",
        help="Customer service rating (0-10).",
        default=0.0,
    )
    warranty_rating = fields.Float(
        string="Warranty",
        help="Warranty rating (0-10).",
        default=0.0,
    )
    delivery_rating = fields.Float(
        string="Delivery",
        help="Delivery rating (0-10).",
        default=0.0,
    )
    total_score = fields.Float(
        string="Total Score",
        help="Sum of quality, price, customer service, warranty and delivery ratings.",
        compute="_compute_total_score",
        store=True,
    )
    # -------------------------------------------------------------------------
    # Section: Supplier type
    # -------------------------------------------------------------------------
    supplier_type_id = fields.Many2one(
        "res.partner.supplier.type",
        string="Supplier Type",
        help="Type of supplier.",
    )
    supplier_status = fields.Selection(
        [
            ("ok", "OK"),
            ("pending_documents", "Pending Documents"),
            ("pending_review", "Pending Review"),
        ],
        string="Supplier Status",
        help="Status of the supplier (OK, Pending Documents, Pending Review).",
    )
    register = fields.Selection(
        [
            ("ok", "OK"),
            ("pending_documents", "Pending Documents"),
            ("pending_review", "Pending Review"),
        ],
        string="Supplier Status",
        help="Status of the supplier (OK, Pending Documents, Pending Review).",
    )
    # -------------------------------------------------------------------------
    # Section: Supplier evaluations (one2many)
    # -------------------------------------------------------------------------
    supplier_evaluation_ids = fields.One2many(
        "res.partner.supplier.evaluation",
        "partner_id",
        string="Supplier Evaluations",
        help="Supplier evaluation lines.",
    )
    # -------------------------------------------------------------------------
    # Section: Documents
    # -------------------------------------------------------------------------
    confidentiality_agreement = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
            ("pending_signature", "Pending Signature"),
        ],
        string="Confidentiality Agreement",
        help="Confidentiality agreement status.",
    )
    personal_data_authorization = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
            ("pending_signature", "Pending Signature"),
        ],
        string="Personal Data Authorization",
        help="Authorization for personal data processing.",
    )
    rut_status = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
        ],
        string="RUT",
        help="RUT document status.",
    )
    chamber_of_commerce_status = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
        ],
        string="Chamber of Commerce",
        help="Chamber of commerce document status.",
    )
    legal_representative_id_status = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
        ],
        string="Legal Representative ID",
        help="Legal representative ID document status.",
    )
    bank_certification_status = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
        ],
        string="Bank Certification",
        help="Bank certification document status.",
    )
    contract_service_order_type_id = fields.Many2one(
        "res.partner.contract.service.type",
        string="Contract/Service Order Type",
        help="Type: Contract, Service Order or Online License.",
    )
    contract_service_order_status = fields.Selection(
        [
            ("n_a", "N/A"),
            ("ok", "Ok"),
        ],
        string="Contract/Service Order Status",
        help="Contract or service order document status.",
    )


    @api.depends(
        'quality_rating',
        'price_rating',
        'customer_service_rating',
        'warranty_rating',
        'delivery_rating',
    )
    def _compute_total_score(self):
        """Compute total score as sum of all rating fields (max 10 each)."""
        for partner in self:
            partner.total_score = (
                partner.quality_rating
                + partner.price_rating
                + partner.customer_service_rating
                + partner.warranty_rating
                + partner.delivery_rating
            )

    @api.constrains(
        'quality_rating',
        'price_rating',
        'customer_service_rating',
        'warranty_rating',
        'delivery_rating',
    )
    def _check_ratings_range(self):
        """Ensure all ratings are between 0 and 10 (max 10)."""
        for partner in self:
            for field in (
                'quality_rating',
                'price_rating',
                'customer_service_rating',
                'warranty_rating',
                'delivery_rating',
            ):
                value = getattr(partner, field)
                if value < 0 or value > 10:
                    raise ValidationError(
                        _("The rating \"%(field)s\" must be between 0 and 10.")
                        % {'field': partner._fields[field].string}
                    )

    @api.constrains('total_score')
    def _check_total_score_max(self):
        """Ensure total_score does not exceed 50."""
        for partner in self:
            if partner.total_score > 50:
                raise ValidationError(
                    _("Total Score cannot be greater than 50.")
                )

    @api.depends('vat')
    def _compute_vat_parts(self):
        for partner in self:
            if partner.vat and '-' in partner.vat:
                parts = partner.vat.split('-')
                if len(parts) == 2 and parts[1].isdigit():
                    partner.number_wo_digit = parts[0]
                    partner.digit = parts[1]
                else:
                    partner.number_wo_digit = partner.vat
                    partner.digit = False
            else:
                partner.number_wo_digit = partner.vat
                partner.digit = False 

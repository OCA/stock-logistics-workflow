# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    use_customer_product_name_on_delivery_slip = fields.Boolean(
        string="Customer Product Names on Delivery Slips",
        help="Use the customer-specific product name on delivery slips when available.",
    )

# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    use_customer_product_name_on_delivery_slip = fields.Boolean(
        related="company_id.use_customer_product_name_on_delivery_slip",
        readonly=False,
    )

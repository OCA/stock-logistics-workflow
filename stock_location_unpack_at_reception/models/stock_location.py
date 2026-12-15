# Copyright 2026 Camptocamp SA
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import fields, models


class StockLocation(models.Model):
    _inherit = "stock.location"

    unpack_at_reception = fields.Boolean(
        help="Transfers from this location take the goods out of their "
        "packages, so that any quantity can be received. The packages stay "
        "in this location.",
    )

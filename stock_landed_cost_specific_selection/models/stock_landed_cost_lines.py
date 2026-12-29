# Copyright 2026 Tecnativa - Eduardo Ezerouali
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class StockLandedCostLines(models.Model):
    _inherit = "stock.landed.cost.lines"

    move_ids = fields.Many2many(
        comodel_name="stock.move",
        string="Specific Moves",
        copy=False,
        help="Stock moves among which this cost is split. Leave it empty for "
        "splitting the cost among all the moves of the selected transfers.",
    )

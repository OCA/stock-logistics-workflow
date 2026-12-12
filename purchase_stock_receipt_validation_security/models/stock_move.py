# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _has_receipt_source(self):
        # A move added to a purchase receipt by hand is added to the order too.
        return (
            super()._has_receipt_source()
            or bool(self.purchase_line_id)
            or bool(self.picking_id.purchase_id)
        )

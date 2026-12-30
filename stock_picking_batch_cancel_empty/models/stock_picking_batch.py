# Copyright 2026 Tecnativa - Sergio Teruel
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class StockPickingBatch(models.Model):
    _inherit = "stock.picking.batch"

    def _sanity_check(self):
        # The batch is already validated: core only allows adding transfers
        # waiting or ready.
        if self.env.context.get("keep_cancelled_empty_picking_in_batch"):
            return
        return super()._sanity_check()

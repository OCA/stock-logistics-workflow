# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

RECEIVED_FROM = ("supplier", "customer", "inventory")
RECEIVED_INTO = ("internal", "transit")


class StockMove(models.Model):
    _inherit = "stock.move"

    def _is_receipt_without_source(self):
        """Whether the move brings goods into stock from outside with no
        document to account for them.

        Judged on the locations of the move and of its lines rather than on
        the operation type, so that an internal transfer out of a vendor
        location counts as well.
        """
        self.ensure_one()
        pairs = [(self.location_id, self.location_dest_id)] + [
            (line.location_id, line.location_dest_id) for line in self.move_line_ids
        ]
        if not any(
            source.usage in RECEIVED_FROM and dest.usage in RECEIVED_INTO
            for source, dest in pairs
        ):
            return False
        return not self._has_receipt_source()

    def _has_receipt_source(self):
        """Extend to recognise another source document."""
        self.ensure_one()
        return bool(self.origin_returned_move_id or self.picking_id.return_id)

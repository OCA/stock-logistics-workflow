# Copyright 2026 Camptocamp SA
# @author Iván Todorovich <ivan.todorovich@camptocamp.com>
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def action_split_transfer(self):
        # OVERWRITE for a receipt with a line received above its demand: core
        # raises on such a line before doing anything, and has no hook to skip
        # that check. Any other transfer goes to core.
        if any(p.picking_type_code != "incoming" for p in self) or not any(
            m.uom_id.compare(m.quantity, m.product_uom_qty) > 0 for m in self.move_ids
        ):
            return super().action_split_transfer()
        # Copy of core's method from here, with the changes marked REMOVED and
        # CHANGED.
        if self.state == "done":
            return
        # REMOVED: "Nothing to split" when no line has a quantity, as a line
        # above its demand has one.
        # CHANGED: `>= 0` instead of `== 0`, so a line above its demand counts
        # as done too. Otherwise, with every line done or above, nothing is
        # split and `_create_backorder()` gets no moves, so it moves them all.
        if all(
            m.uom_id.compare(m.quantity, m.product_uom_qty) >= 0 for m in self.move_ids
        ):
            raise UserError(
                self.env._(
                    "%s: Nothing to split, all demand is done. For split you need "
                    "at least one line not fully fulfilled",
                    self.display_name,
                )
            )
        # REMOVED: "Can't split: quantities done can't be above demand". Such a
        # line is not split by `stock.move._create_backorder()`: it stays whole
        # on this picking with the received quantity.
        moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel") and m.quantity != 0
        )
        backorder_moves = moves._create_backorder()
        backorder_moves += self.move_ids.filtered(lambda m: m.quantity == 0)
        backorder = self._create_backorder(
            backorder_moves=backorder_moves, from_manual_backorder=True
        )
        backorder.message_post(
            body=self.env._(
                "Split from %(original_picking_link)s.",
                original_picking_link=self._get_html_link(),
            )
        )
        return {
            "name": self.env._("Split Backorder"),
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "view_mode": "form",
            "res_id": backorder.id,
        }

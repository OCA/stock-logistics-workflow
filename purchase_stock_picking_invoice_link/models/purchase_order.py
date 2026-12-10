# Copyright 2022 Tecnativa - Carlos Roca
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html
from odoo import Command, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def get_stock_moves_link_invoice(self):
        """Return the done moves of this line to link to its next bill line.

        The receptions are linked for the quantity to bill: the quantity
        already billed on this line covers them oldest first, and the next
        ones are linked until the quantity to bill is covered. The returns to
        refund are linked as long as they aren't linked to a bill.
        """
        self.ensure_one()
        moves = self.move_ids.get_moves_link_invoice()
        returns = moves.filtered(lambda m: m.location_dest_id.usage == "supplier")
        moves_linked = returns.filtered(
            lambda m: all(line.parent_state == "cancel" for line in m.invoice_line_ids)
        )
        # Quantities in the unit of the purchase line, as its received and
        # invoiced quantities.
        uom = self.product_uom_id
        billed = self.qty_invoiced
        to_bill = self.qty_to_invoice
        for move in (moves - returns).sorted(lambda m: (m.date, m.id)):
            if uom.compare(to_bill, 0.0) <= 0:
                break
            quantity = move.product_uom._compute_quantity(
                move.quantity, uom, rounding_method="HALF-UP"
            )
            covered = min(billed, quantity)
            billed -= covered
            if uom.compare(quantity - covered, 0.0) > 0:
                moves_linked |= move
                to_bill -= quantity - covered
        return moves_linked

    def _prepare_account_move_line(self, move=False):
        vals = super()._prepare_account_move_line(move=move)
        stock_moves = self.get_stock_moves_link_invoice()
        vals["move_line_ids"] = [Command.link(m.id) for m in stock_moves]
        return vals

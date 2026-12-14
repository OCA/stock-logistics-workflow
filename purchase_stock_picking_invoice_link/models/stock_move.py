# Copyright 2021 Tecnativa - Ernesto Tejeda
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, models
from odoo.fields import Domain


class StockMove(models.Model):
    _inherit = "stock.move"

    def write(self, vals):
        """Method used to associate the stock.move with the created account.move.line
        when the invoicing method of the product is 'purchase' and the invoice is done
        before receiving the products.
        """
        res = super().write(vals)
        if vals.get("state", "") == "done":
            stock_moves = self.get_moves_link_invoice()
            for stock_move in stock_moves.filtered(
                lambda sm: sm.purchase_line_id
                and sm.product_id.purchase_method == "purchase"
            ):
                inv_lines = stock_move._get_invoice_lines_to_link()
                if inv_lines:
                    stock_move.invoice_line_ids = [
                        Command.link(line.id) for line in inv_lines
                    ]
        return res

    def _get_invoice_lines_to_link_domain(self):
        """Return the domain of the vendor bill lines this move can be linked to."""
        self.ensure_one()
        inv_type = (
            "in_refund" if self.location_dest_id.usage == "supplier" else "in_invoice"
        )
        return Domain(
            [
                ("purchase_line_id", "=", self.purchase_line_id.id),
                ("move_id.move_type", "=", inv_type),
                ("parent_state", "!=", "cancel"),
            ]
        )

    def _get_invoice_lines_to_link(self):
        """Return the vendor bill lines to link to this move, once it is done.

        The bill lines are taken in order until the quantity of the move is
        covered. The quantity of each bill line already covered by the other
        moves linked to it is left out, so that the partial bills of a purchase
        line are each linked to their own transfers.
        """
        self.ensure_one()
        # Quantities in the unit of the purchase line, as its received and
        # invoiced quantities.
        uom = self.purchase_line_id.product_uom_id
        to_link = self.env["account.move.line"]
        quantity = self.product_uom._compute_quantity(
            self.quantity, uom, rounding_method="HALF-UP"
        )
        for line in self.env["account.move.line"].search(
            self._get_invoice_lines_to_link_domain(), order="id"
        ):
            if uom.compare(quantity, 0.0) <= 0:
                break
            covered = sum(
                move.product_uom._compute_quantity(
                    # A move linked before it is done covers its demand.
                    move.quantity if move.state == "done" else move.product_uom_qty,
                    uom,
                    rounding_method="HALF-UP",
                )
                for move in line.move_line_ids - self
                if move.state != "cancel"
            )
            uncovered = (
                line.product_uom_id._compute_quantity(line.quantity, uom, round=False)
                - covered
            )
            if uom.compare(uncovered, 0.0) <= 0:
                continue
            to_link |= line
            quantity -= uncovered
        return to_link

    def get_moves_link_invoice(self):
        return self.filtered(
            lambda x: x.state == "done"
            and not x.scrap_id
            and (
                x.location_id.usage == "supplier"
                or (x.location_dest_id.usage == "supplier" and x.to_refund)
            )
        )

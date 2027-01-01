# Copyright 2025 Camptocamp SA
# Copyright 2025 Jacques-Etienne Baudoux (BCIM) <je@bcim.be>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import api, fields, models


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    picked = fields.Boolean(
        # Override std field
        inverse="_inverse_picked",
        copy=False,
    )
    qty_picked = fields.Float(
        inverse="_inverse_qty_picked", copy=False, digits="Product Unit of Measure"
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Pick once the line is created. Otherwise, the quantity set when picking is
        # reserved twice: when it is written and at the end of the creation.
        vals_list = [dict(vals) for vals in vals_list]
        picked_qties = [vals.pop("qty_picked", 0) for vals in vals_list]
        lines = super().create(vals_list)
        for line, qty in zip(lines, picked_qties, strict=True):
            if qty:
                line.qty_picked = qty
        return lines

    def _inverse_picked(self):
        if self.env.context.get("move_line_pick_qty"):
            return
        for rec in self:
            # Reset picked qty to 0
            if not rec.picked:
                rec._pick_qty(0)
                continue
            # Pick full quantity when 'picked = True' and no qty were picked
            if not rec.qty_picked:
                if not rec.quantity:
                    # When making an inventory with a difference of 0, a move
                    # and move line are created with a quantity of 0. The move
                    # is flagged as picked which will flag the move line as
                    # picked. As the quantity is 0, do not reset picked to
                    # False otherwise it get's deleted on action_done.
                    continue
                rec._pick_qty(rec.quantity)

    def _inverse_qty_picked(self):
        if self.env.context.get("move_line_pick_qty"):
            return
        for rec in self:
            rec._pick_qty(rec.qty_picked)

    def _pick_qty(self, qty):
        self.ensure_one()
        values = {
            "qty_picked": qty,
            "picked": bool(qty),
        }
        # Odoo takes a line without quantity as not processed: it is not possible to
        # validate it alone or to put it in a pack, and its picking is removed from
        # the batch. Any existing reservation is kept as is.
        if qty and not self.quantity:
            values["quantity"] = min(qty, self._get_max_quantity_to_reserve(qty))
        self.with_context(move_line_pick_qty=True).update(values)
        return True

    def _get_max_quantity_to_reserve(self, qty):
        """Demand not covered by the other lines, in the unit of this line"""
        self.ensure_one()
        move = self.move_id
        if not move.product_uom_qty:
            # Without demand there is nothing to reserve up to
            return qty
        other_lines = move.move_line_ids - self
        pending_qty = move.product_qty - sum(other_lines.mapped("quantity_product_uom"))
        return self.product_id.uom_id._compute_quantity(
            max(pending_qty, 0), self.product_uom_id, rounding_method="HALF-UP"
        )

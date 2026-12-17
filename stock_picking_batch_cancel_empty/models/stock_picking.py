# Copyright 2026 Tecnativa - Sergio Teruel
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.tools import float_is_zero


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _get_empty_batch_pickings(self):
        """Transfers with nothing reserved nor picked that core is going to remove
        from the batch being validated."""
        pickings = self.browse(self.env.context.get("pickings_to_detach", []))
        # Other modules, as stock_move_line_qty_picked, record the picked quantity
        # apart from the reserved one
        return pickings.filtered(
            lambda picking: picking.state in ("confirmed", "assigned")
            and all(
                float_is_zero(quantity, precision_rounding=move.product_uom.rounding)
                for move in picking.move_ids
                if move.state not in ("done", "cancel")
                for quantity in (move.quantity, move._get_picked_quantity())
            )
        )

    def _check_backorder(self):
        """Ask also for the empty transfers of the batch, even when the other ones
        are complete."""
        pickings = super()._check_backorder()
        # Without transfers to validate, the wizard would do nothing
        if self:
            pickings |= self._get_empty_batch_pickings().filtered(
                lambda picking: picking.picking_type_id.create_backorder == "ask"
            )
        return pickings

    def button_validate(self):
        not_to_backorder_ids = self.env.context.get("picking_ids_not_to_backorder", [])
        pickings_to_cancel = self._get_empty_batch_pickings().filtered(
            lambda picking: picking.picking_type_id.create_backorder == "never"
            or picking.id in not_to_backorder_ids
            or picking.id in self.env.context.get("empty_picking_ids_to_cancel", [])
        )
        if pickings_to_cancel:
            # Core would process as done the transfers not to backorder. The second
            # key keeps the choice if another wizard is shown after this one.
            self = self.with_context(
                picking_ids_not_to_backorder=[
                    picking_id
                    for picking_id in not_to_backorder_ids
                    if picking_id not in pickings_to_cancel.ids
                ],
                empty_picking_ids_to_cancel=pickings_to_cancel.ids,
            )
        batch_by_picking = {picking: picking.batch_id for picking in pickings_to_cancel}
        res = super().button_validate()
        # The batch has been validated only when its transfers are done
        if pickings_to_cancel and any(picking.state == "done" for picking in self):
            pickings_to_cancel.action_cancel()
            # Core removes a cancelled transfer from its batch: keep it there so
            # it is known that it was not delivered in that batch.
            for picking, batch in batch_by_picking.items():
                picking.with_context(
                    keep_cancelled_empty_picking_in_batch=True
                ).batch_id = batch
        return res

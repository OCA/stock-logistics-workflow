# Copyright 2022 Camptocamp SA
# Copyright 2023 Michael Tietz (MT Software) <mtietz@mt-software.de>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _action_confirm(self, merge=True, merge_into=False):
        # Apply the flow configuration on the move before it generates
        # its chained moves (if any)
        FLOW = self.env["stock.warehouse.flow"]
        move_ids_to_confirm = []
        for move in self:
            if not move._apply_flow_on_action_confirm():
                move_ids_to_confirm.append(move.id)
                continue
            # Do not assign a picking within the _apply_on_move method
            # because it gets called later from _action_confirm itself
            move_ids_to_confirm += FLOW._search_and_apply_for_move(
                move, assign_picking=False
            ).ids
        moves_to_confirm = self.browse(move_ids_to_confirm)
        return super(StockMove, moves_to_confirm)._action_confirm(
            merge=merge, merge_into=merge_into
        )

    def _apply_flow_on_action_confirm(self):
        return bool(self._get_flow_picking_type())

    def _get_flow_picking_type(self):
        """Return the delivery operation type a flow replaces from this move.

        A delivery step pushed after the first one is never replaced.
        """
        if self.rule_id.action == "push":
            return self.env["stock.picking.type"]
        delivery_rules = self.rule_id.route_id.rule_ids.filtered(
            lambda r: r.warehouse_id == self.rule_id.warehouse_id
            and r.location_dest_id == self.rule_id.location_dest_id
        )
        picking_types = self.picking_type_id | delivery_rules.picking_type_id
        return picking_types.filtered(lambda t: t.code == "outgoing")

# Copyright 2026 Tecnativa - Eduardo Ezerouali
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from collections import defaultdict

from odoo import models


class StockLandedCost(models.Model):
    _inherit = "stock.landed.cost"

    def _get_targeted_move_ids(self):
        # Discard the moves that aren't selected in any of the cost lines. A line
        # without specific moves applies to all of them.

        moves = super()._get_targeted_move_ids()
        if self.env.context.get("landed_cost_all_moves"):
            return moves
        specific_move_ids = self.env.context.get("landed_cost_specific_move_ids")
        if specific_move_ids:
            return moves.filtered(lambda x: x.id in specific_move_ids)
        lines = self.cost_lines
        if lines and all(line.move_ids for line in lines):
            moves &= lines.move_ids
        return moves

    def compute_landed_cost(self):
        # Standard computation splits all the cost lines among the same moves, so
        # we call it once per each different selection of moves, keeping from each
        # call only the adjustments of the cost lines with such selection.

        specific_costs = self.filtered("cost_lines.move_ids")
        res = super(StockLandedCost, self - specific_costs).compute_landed_cost()
        AdjustmentLine = self.env["stock.valuation.adjustment.lines"]
        for cost in specific_costs:
            lines_by_moves = defaultdict(lambda: self.env["stock.landed.cost.lines"])
            for line in cost.cost_lines:
                lines_by_moves[line.move_ids] |= line
            vals_list = []
            for moves, lines in lines_by_moves.items():
                # Without specific moves, the context key is empty and thus ignored
                _self = cost.with_context(landed_cost_specific_move_ids=moves.ids)
                super(StockLandedCost, _self).compute_landed_cost()
                # Each call removes the previous adjustments, so save their values
                for adjustment in cost.valuation_adjustment_lines:
                    if adjustment.cost_line_id in lines:
                        vals_list += adjustment.copy_data()
            cost.valuation_adjustment_lines.unlink()
            AdjustmentLine.create(vals_list)
        return res

    def _check_sum(self):
        # Force to recompute if the selection has changed after the computation
        for adjustment in self.valuation_adjustment_lines:
            moves = adjustment.cost_line_id.move_ids
            if moves and adjustment.move_id not in moves:
                return False
        return super()._check_sum()

# Copyright 2024 Moduon Team S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def write(self, values):
        if not values.get("date_deadline"):
            return super().write(values)
        # Done and cancelled moves keep their date
        closed_moves = self.filtered(lambda move: move.state in {"done", "cancel"})
        open_moves = self - closed_moves
        if open_moves:
            super(StockMove, open_moves).write(
                dict(values, date=values["date_deadline"])
            )
        if closed_moves:
            super(StockMove, closed_moves).write(values)
        return True

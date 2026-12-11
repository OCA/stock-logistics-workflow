# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        if not (
            self.env.su
            or self.env.user.has_group(
                "stock_receipt_validation_security."
                "group_validate_receipt_without_source"
            )
        ):
            moves = self.move_ids.filtered(
                lambda m: m.state != "cancel" and m._is_receipt_without_source()
            )
            if moves:
                raise UserError(
                    self.env._(
                        "You are not allowed to validate a receipt that has no "
                        "source document: %(pickings)s",
                        pickings=", ".join(moves.picking_id.mapped("display_name")),
                    )
                )
        return super().button_validate()

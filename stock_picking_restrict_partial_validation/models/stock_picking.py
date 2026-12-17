# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_round


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        self._check_restrict_partial_validation()
        return super().button_validate()

    def _check_restrict_partial_validation(self):
        for picking in self.filtered(
            lambda p: p.picking_type_id.restrict_partial_validation
        ):
            if picking.state != "assigned":
                raise UserError(
                    _(
                        "%(picking)s cannot be validated: this operation "
                        "type requires the transfer to be fully reserved "
                        "before it can be processed.",
                        picking=picking.name,
                    )
                )
            moves = picking.move_ids.filtered(
                lambda m: m.state not in ("done", "cancel")
            )
            any_picked = any(move.picked for move in moves)
            missing = []
            for move in moves:
                if not any_picked:
                    picked_qty = move.quantity
                elif move.picked:
                    picked_qty = move._get_picked_quantity()
                else:
                    picked_qty = 0.0
                rounding = move.product_uom.rounding
                if (
                    float_compare(
                        picked_qty,
                        move.product_uom_qty,
                        precision_rounding=rounding,
                    )
                    < 0
                ):
                    missing_qty = float_round(
                        move.product_uom_qty - picked_qty,
                        precision_rounding=rounding,
                    )
                    missing.append(
                        f"- {move.product_id.display_name}: "
                        f"{missing_qty} {move.product_uom.name}"
                    )
            if missing:
                raise UserError(
                    _(
                        "%(picking)s must be processed in full: partial "
                        "validation is not allowed on this operation type. "
                        "Still to pick:\n%(missing)s",
                        picking=picking.name,
                        missing="\n".join(missing),
                    )
                )
            picking._check_restrict_partial_validation_over_reservation(
                moves, validated_pickings=self
            )

    def _check_restrict_partial_validation_over_reservation(
        self, moves, validated_pickings=None
    ):
        # Manually entered quantities reserve quants even when there is no
        # stock, leaving them over-reserved and the move Available. Block the
        # validation when the reservation is not backed by physical stock.
        self.ensure_one()
        quant_model = self.env["stock.quant"]
        releasable = {}
        if self.picking_type_id.allow_taking_reserved_stock:
            releasable = self._get_restrict_partial_validation_releasable_qty(
                moves.move_line_ids, validated_pickings or self
            )
        for line in moves.move_line_ids:
            if line.move_id._should_bypass_reservation(line.location_id):
                continue
            available = quant_model._get_available_quantity(
                line.product_id,
                line.location_id,
                lot_id=line.lot_id,
                package_id=line.package_id,
                owner_id=line.owner_id,
                allow_negative=True,
            )
            available += releasable.get(
                (
                    line.product_id,
                    line.location_id,
                    line.lot_id,
                    line.package_id,
                    line.owner_id,
                ),
                0,
            )
            if (
                float_compare(
                    available,
                    0,
                    precision_rounding=line.product_uom_id.rounding,
                )
                < 0
            ):
                raise UserError(
                    _(
                        "%(picking)s cannot be validated: %(product)s is "
                        "reserved beyond the stock physically available in "
                        "%(location)s. Correct the stock or the reservation "
                        "first.",
                        picking=self.name,
                        product=line.product_id.display_name,
                        location=line.location_id.display_name,
                    )
                )

    def _get_restrict_partial_validation_releasable_qty(
        self, lines, validated_pickings
    ):
        # The reservations that Odoo releases on validation: the lines that
        # stock.move.line._free_reservation() searches. The transfers
        # validated together are processed as well, so theirs do not count.
        groups = self.env["stock.move.line"]._read_group(
            [
                ("state", "not in", ("done", "cancel")),
                ("product_id", "in", lines.product_id.ids),
                ("location_id", "in", lines.location_id.ids),
                ("quantity_product_uom", ">", 0),
                ("picked", "=", False),
                ("picking_id", "not in", validated_pickings.ids),
            ],
            ["product_id", "location_id", "lot_id", "package_id", "owner_id"],
            ["quantity_product_uom:sum"],
        )
        return {tuple(key): quantity for *key, quantity in groups}

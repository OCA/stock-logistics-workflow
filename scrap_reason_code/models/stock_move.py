# Copyright (C) 2019 IBM Corp.
# Copyright (C) 2019 Open Source Integrators
# Copyright 2023 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class StockMove(models.Model):
    _inherit = "stock.move"

    reason_code_id = fields.Many2one(
        comodel_name="scrap.reason.code",
        domain="[('id', 'in', allowed_reason_code_ids)]",
    )
    allowed_reason_code_ids = fields.Many2many(
        comodel_name="scrap.reason.code",
        compute="_compute_allowed_reason_code_ids",
    )

    @api.depends("product_id", "product_id.categ_id")
    def _compute_allowed_reason_code_ids(self):
        for rec in self:
            codes = self.env["scrap.reason.code"]
            if rec.product_id:
                codes = codes.search(
                    [
                        "|",
                        ("product_category_ids", "=", False),
                        ("product_category_ids", "in", rec.product_id.categ_id.id),
                    ]
                )
            rec.allowed_reason_code_ids = codes

    @api.constrains("reason_code_id", "product_id")
    def _check_reason_code_id(self):
        for rec in self:
            if (
                rec.reason_code_id
                and rec.reason_code_id not in rec.allowed_reason_code_ids
            ):
                raise ValidationError(
                    self.env._(
                        "The selected reason code is not allowed for this "
                        "product category."
                    )
                )

    @api.onchange("reason_code_id")
    def _onchange_reason_code_id(self):
        self._update_scrap_reason_code_location()

    def _update_scrap_reason_code_location(self):
        """Scrap to the location of the reason code.

        Moves that are not scraps, and scraps already processed, keep their
        destination.
        """
        for move in self:
            location = move.reason_code_id.location_id
            if (
                location
                and move.is_scrap
                and move.state not in ("done", "cancel")
                and move.location_dest_id != location
            ):
                move.location_dest_id = location

    def write(self, vals):
        res = super().write(vals)
        if "reason_code_id" in vals or "is_scrap" in vals:
            self._update_scrap_reason_code_location()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        moves._update_scrap_reason_code_location()
        return moves

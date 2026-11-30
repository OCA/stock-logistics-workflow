# Copyright 2024 ACSONE SA/NV
# Copyright 2024 Jacques-Etienne Baudoux (BCIM) <je@bcim.be>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _check_entire_pack(self):
        return_pickings_to_skip = self.filtered(
            lambda p: (
                p.return_id and p.return_id.picking_type_id.empty_package_at_return
            )
        )
        return super(StockPicking, self - return_pickings_to_skip)._check_entire_pack()

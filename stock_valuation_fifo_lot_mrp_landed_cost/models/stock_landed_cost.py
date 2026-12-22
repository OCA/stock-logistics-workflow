# Copyright 2023 Ecosoft Co., Ltd (https://ecosoft.co.th)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html)

from odoo import models


class StockLandedCost(models.Model):
    _inherit = "stock.landed.cost"

    def button_validate(self):
        "Update Lots/SN on stock.valuation.layer line"
        res = super().button_validate()
        for svl in self.stock_valuation_layer_ids:
            lots = svl.stock_move_id.production_id.lot_producing_id
            if lots:
                svl.lot_ids = lots
        return res

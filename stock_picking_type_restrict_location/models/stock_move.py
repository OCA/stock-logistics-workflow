# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _is_rule_return(self):
        self.ensure_one()
        rule_source = self.rule_id.location_src_id
        return (
            bool(rule_source)
            and self.location_dest_id == rule_source
            and self.location_id != rule_source
        )

    def _assign_picking(self):
        rule_returns = self.filtered(lambda move: move._is_rule_return())
        super(StockMove, self - rule_returns)._assign_picking()
        super(
            StockMove, rule_returns.with_context(restrict_location_rule_return=True)
        )._assign_picking()
        return True

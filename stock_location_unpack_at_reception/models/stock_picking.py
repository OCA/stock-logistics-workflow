# Copyright 2026 Camptocamp SA
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _check_move_lines_map_quant_package(self, package):
        # OVERRIDE: do not move a package of a location to unpack at reception
        # as a whole. Its content is taken out of it, so that any quantity can
        # be received, while the package stays where it arrived. A package
        # added as a whole by the user ("Add package") is still moved so.
        if package.location_id.unpack_at_reception and not any(
            ml.is_entire_pack for ml in self.move_line_ids if ml.package_id == package
        ):
            return False
        return super()._check_move_lines_map_quant_package(package)

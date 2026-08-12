# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _compute_bulk_weight(self):
        # Override method from `stock` module to compute a more accurate
        # weight from the product packaging for bulk moves (without package)
        for picking in self:
            weight = 0.0
            for move_line in picking.move_line_ids:
                if move_line.product_id and not move_line.result_package_id:
                    weight += move_line._get_weight_from_packaging()
            picking.weight_bulk = weight

    def _compute_shipping_weight(self):
        # Override method from `stock` module to compute the weight of packages
        # without shipping weight from the product packaging
        for picking in self:
            shipping_weight = picking.weight_bulk
            relevant_packages = (
                picking.move_line_ids.result_package_id.outermost_package_id
            )
            packages_weight = relevant_packages.sudo()._get_weight(picking.id)
            for package in relevant_packages:
                if package.shipping_weight:
                    shipping_weight += package.shipping_weight
                else:
                    shipping_weight += packages_weight.get(package, 0)
            picking.shipping_weight = shipping_weight

    def _get_estimated_weight(self):
        """Override to calculate the estimated total weight of all
        move lines in the record using product packaging."""
        self.ensure_one()
        weight = 0
        for move in self.move_ids:
            weight += move._get_estimated_weight()
        return weight

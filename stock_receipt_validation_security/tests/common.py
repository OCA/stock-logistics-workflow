# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


class ReceiptValidationCommon(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].create(
            {"name": "Receipt Validation", "code": "RVS"}
        )
        cls.stock = cls.warehouse.lot_stock_id
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.partner = cls.env["res.partner"].create({"name": "Partner"})
        cls.product = cls.env["product.product"].create(
            {"name": "Product", "is_storable": True, "tracking": "none"}
        )
        cls.env["stock.quant"]._update_available_quantity(cls.product, cls.stock, 10)
        cls.user = new_test_user(
            cls.env, login="rvs_user", groups="stock.group_stock_user"
        )
        cls.manager = new_test_user(
            cls.env, login="rvs_manager", groups="stock.group_stock_manager"
        )

    def _picking(self, source, dest, picking_type):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "partner_id": self.partner.id,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        return picking

    def _validate(self, picking, user):
        picking.move_ids.quantity = 1.0
        picking.move_ids.picked = True
        picking.with_user(user).button_validate()

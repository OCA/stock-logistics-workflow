# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError

from odoo.addons.stock_receipt_validation_security.tests.common import (
    ReceiptValidationCommon,
)


class TestPurchaseStockReceiptValidationSecurity(ReceiptValidationCommon):
    def _purchase_receipt(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.partner.id,
                "picking_type_id": self.warehouse.in_type_id.id,
                "order_line": [
                    Command.create({"product_id": self.product.id, "product_qty": 1.0})
                ],
            }
        )
        order.button_confirm()
        return order.picking_ids

    def test_user_validates_purchase_receipt(self):
        picking = self._purchase_receipt()
        self._validate(picking, self.user)
        self.assertEqual(picking.state, "done")

    def test_user_cannot_validate_receipt_without_purchase(self):
        picking = self._picking(
            self.supplier_loc, self.stock, self.warehouse.in_type_id
        )
        with self.assertRaises(UserError):
            self._validate(picking, self.user)

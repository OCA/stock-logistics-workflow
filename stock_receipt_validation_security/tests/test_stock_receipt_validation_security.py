# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest import SkipTest

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user

from .common import ReceiptValidationCommon


class TestStockReceiptValidationSecurity(ReceiptValidationCommon):
    def test_user_cannot_validate_receipt_without_source(self):
        picking = self._picking(
            self.supplier_loc, self.stock, self.warehouse.in_type_id
        )
        with self.assertRaises(UserError):
            self._validate(picking, self.user)
        self.assertNotEqual(picking.state, "done")

    def test_user_cannot_receive_through_internal_transfer(self):
        picking = self._picking(
            self.supplier_loc, self.stock, self.warehouse.int_type_id
        )
        with self.assertRaises(UserError):
            self._validate(picking, self.user)

    def test_user_cannot_receive_from_inventory_location(self):
        picking = self._picking(
            self.product.property_stock_inventory,
            self.stock,
            self.warehouse.int_type_id,
        )
        with self.assertRaises(UserError):
            self._validate(picking, self.user)

    def test_manager_validates_receipt_without_source(self):
        picking = self._picking(
            self.supplier_loc, self.stock, self.warehouse.in_type_id
        )
        self._validate(picking, self.manager)
        self.assertEqual(picking.state, "done")

    def test_group_member_validates_receipt_without_source(self):
        validator = new_test_user(
            self.env,
            login="rvs_validator",
            groups="stock.group_stock_user,"
            "stock_receipt_validation_security.group_validate_receipt_without_source",
        )
        picking = self._picking(
            self.supplier_loc, self.stock, self.warehouse.in_type_id
        )
        self._validate(picking, validator)
        self.assertEqual(picking.state, "done")

    def _return(self):
        delivery = self._picking(
            self.stock, self.customer_loc, self.warehouse.out_type_id
        )
        self._validate(delivery, self.user)
        wizard = (
            self.env["stock.return.picking"]
            .with_context(active_id=delivery.id, active_model="stock.picking")
            .create({})
        )
        wizard.product_return_moves.quantity = 1.0
        return self.env["stock.picking"].browse(
            wizard.action_create_returns()["res_id"]
        )

    def test_user_validates_return(self):
        returned = self._return()
        self._validate(returned, self.user)
        self.assertEqual(returned.state, "done")

    def test_user_cannot_validate_move_added_to_return(self):
        returned = self._return()
        other = self.env["product.product"].create(
            {"name": "Other", "is_storable": True, "tracking": "none"}
        )
        returned.move_ids = [
            Command.create(
                {
                    "product_id": other.id,
                    "product_uom_qty": 1.0,
                    "location_id": self.customer_loc.id,
                    "location_dest_id": self.stock.id,
                }
            )
        ]
        returned.action_confirm()
        with self.assertRaisesRegex(UserError, "no source document"):
            self._validate(returned, self.user)
        self.assertNotEqual(returned.state, "done")

    def test_user_validates_internal_transfer(self):
        location = self.env["stock.location"].create(
            {"name": "Shelf", "location_id": self.stock.id}
        )
        picking = self._picking(self.stock, location, self.warehouse.int_type_id)
        self._validate(picking, self.user)
        self.assertEqual(picking.state, "done")

    def test_user_cannot_receive_through_a_line(self):
        location = self.env["stock.location"].create(
            {"name": "Shelf", "location_id": self.stock.id}
        )
        picking = self._picking(self.stock, location, self.warehouse.int_type_id)
        picking.move_ids.quantity = 1.0
        picking.move_line_ids.location_id = self.supplier_loc
        picking.move_ids.picked = True
        with self.assertRaises(UserError):
            picking.with_user(self.user).button_validate()


class TestPurchaseReceipt(ReceiptValidationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "purchase_line_id" not in cls.env["stock.move"]._fields:
            raise SkipTest("purchase_stock is not installed")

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

    def test_user_cannot_validate_move_added_to_purchase_receipt(self):
        picking = self._purchase_receipt()
        other = self.env["product.product"].create(
            {"name": "Other", "is_storable": True, "tracking": "none"}
        )
        picking.move_ids = [
            Command.create(
                {
                    "product_id": other.id,
                    "product_uom_qty": 1.0,
                    "location_id": picking.location_id.id,
                    "location_dest_id": picking.location_dest_id.id,
                }
            )
        ]
        picking.action_confirm()
        # Past the check, core would add a purchase line, which an inventory
        # user may not create: the message tells the two refusals apart.
        with self.assertRaisesRegex(UserError, "no source document"):
            self._validate(picking, self.user)
        self.assertNotEqual(picking.state, "done")

# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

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

    def test_user_validates_return(self):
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
        returned = self.env["stock.picking"].browse(
            wizard.action_create_returns()["res_id"]
        )
        self._validate(returned, self.user)
        self.assertEqual(returned.state, "done")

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

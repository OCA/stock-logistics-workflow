# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestStockPickingRestrictPartialValidation(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Picking = cls.env["stock.picking"]
        cls.Quant = cls.env["stock.quant"]
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.picking_type = cls.warehouse.int_type_id
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.shelf_location = cls.env["stock.location"].create(
            {
                "name": "Test Shelf",
                "location_id": cls.stock_location.id,
                "usage": "internal",
            }
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Test Kit Component", "is_storable": True}
        )
        cls.picking_type.write({"restrict_partial_validation": True})

    @classmethod
    def _create_picking(cls, qty):
        picking = cls.Picking.create(
            {
                "picking_type_id": cls.picking_type.id,
                "location_id": cls.stock_location.id,
                "location_dest_id": cls.shelf_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": cls.product.name,
                            "product_id": cls.product.id,
                            "product_uom_qty": qty,
                            "product_uom": cls.product.uom_id.id,
                            "location_id": cls.stock_location.id,
                            "location_dest_id": cls.shelf_location.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        return picking

    def test_block_validation_when_not_reserved(self):
        picking = self._create_picking(5)
        self.assertNotEqual(picking.state, "assigned")
        with self.assertRaisesRegex(UserError, "fully reserved"):
            picking.button_validate()

    def test_block_forced_quantities_without_stock(self):
        picking = self._create_picking(5)
        self.assertNotEqual(picking.state, "assigned")
        picking.move_ids.write({"quantity": 5, "picked": True})
        self.assertEqual(picking.state, "assigned")
        with self.assertRaisesRegex(UserError, "physically available"):
            picking.button_validate()

    def _take_stock_reserved_by_other_picking(self, picked=True):
        bin_1, bin_2 = self.env["stock.location"].create(
            [
                {
                    "name": f"Test Bin {number}",
                    "location_id": self.stock_location.id,
                    "usage": "internal",
                }
                for number in (1, 2)
            ]
        )
        self.Quant._update_available_quantity(self.product, bin_1, 5)
        other_picking = self._create_picking(5)
        self.Quant._update_available_quantity(self.product, bin_2, 5)
        picking = self._create_picking(5)
        self.assertEqual(other_picking.move_line_ids.location_id, bin_1)
        self.assertEqual(picking.move_line_ids.location_id, bin_2)
        picking.move_line_ids.write({"location_id": bin_1.id, "picked": picked})
        return picking, other_picking, bin_1, bin_2

    def _get_stock_and_reserved(self, location):
        quants = self.Quant._gather(self.product, location, strict=True)
        return (
            sum(quants.mapped("quantity")),
            sum(quants.mapped("reserved_quantity")),
        )

    def test_block_stock_reserved_by_other_transfer(self):
        picking, other_picking, bin_1, _bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        with self.assertRaisesRegex(UserError, "physically available"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertEqual(other_picking.move_line_ids.location_id, bin_1)

    def test_take_stock_reserved_by_other_transfer(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        picking, other_picking, bin_1, _bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self._get_stock_and_reserved(bin_1), (0, 0))
        self.assertEqual(other_picking.state, "assigned")
        self.assertEqual(other_picking.move_ids.quantity, 5)
        self.assertNotIn(bin_1, other_picking.move_line_ids.location_id)
        self.assertEqual(
            self.Quant._get_available_quantity(self.product, self.stock_location), 5
        )
        other_picking.button_validate()
        self.assertEqual(other_picking.state, "done")

    def test_block_stock_picked_by_other_transfer(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        picking, other_picking, bin_1, _bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        other_picking.move_ids.write({"picked": True})
        with self.assertRaisesRegex(UserError, "physically available"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertEqual(other_picking.move_line_ids.location_id, bin_1)

    def test_block_stock_of_transfers_validated_together(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        picking, other_picking, bin_1, _bin_2 = (
            self._take_stock_reserved_by_other_picking(picked=False)
        )
        with self.assertRaisesRegex(UserError, "physically available"):
            (picking | other_picking).button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertNotEqual(other_picking.state, "done")
        self.assertEqual(self._get_stock_and_reserved(bin_1), (5, 10))

    def test_block_more_than_physical_stock(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(7)
        picking.move_ids.write({"quantity": 7, "picked": True})
        with self.assertRaisesRegex(UserError, "physically available"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")

    def test_validate_with_unpicked_line_on_stock_picked_by_other_transfer(self):
        picking, other_picking, bin_1, bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        other_picking.move_line_ids.copy(
            {"location_id": bin_2.id, "quantity": 5, "picked": True}
        )
        self.assertEqual(self._get_stock_and_reserved(bin_1), (5, 10))
        other_picking.button_validate()
        self.assertEqual(other_picking.state, "done")
        self.assertEqual(other_picking.move_line_ids.location_id, bin_2)
        self.assertEqual(self._get_stock_and_reserved(bin_1), (5, 5))
        self.assertEqual(self._get_stock_and_reserved(bin_2), (0, 0))
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self._get_stock_and_reserved(bin_1), (0, 0))

    def test_validate_together_with_unpicked_line_of_other_transfer(self):
        picking, other_picking, bin_1, bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        other_picking.move_line_ids.copy(
            {"location_id": bin_2.id, "quantity": 5, "picked": True}
        )
        (picking | other_picking).button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(other_picking.state, "done")
        self.assertEqual(other_picking.move_line_ids.location_id, bin_2)
        self.assertEqual(self._get_stock_and_reserved(bin_1), (0, 0))
        self.assertEqual(self._get_stock_and_reserved(bin_2), (0, 0))

    def test_block_stock_picked_by_other_transfer_with_unpicked_line(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        picking, other_picking, bin_1, _bin_2 = (
            self._take_stock_reserved_by_other_picking()
        )
        other_picking.move_ids.write({"picked": True})
        picking.move_line_ids.copy({"quantity": 5})
        self.assertEqual(self._get_stock_and_reserved(bin_1), (5, 15))
        with self.assertRaisesRegex(UserError, "physically available"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertEqual(self._get_stock_and_reserved(bin_1), (5, 15))

    def test_validate_with_unpicked_line_on_stock_picked_on_other_line(self):
        self.picking_type.write({"allow_taking_reserved_stock": True})
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(5)
        picking.move_line_ids.copy({"quantity": 5, "picked": True})
        self.assertEqual(self._get_stock_and_reserved(self.stock_location), (5, 10))
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.move_ids.quantity, 5)
        self.assertEqual(self._get_stock_and_reserved(self.stock_location), (0, 0))

    def test_validate_fully_reserved_and_processed(self):
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(5)
        self.assertEqual(picking.state, "assigned")
        picking.move_ids.write({"picked": True})
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertFalse(picking.backorder_ids)

    def test_block_partial_validation(self):
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(5)
        self.assertEqual(picking.state, "assigned")
        picking.move_line_ids.write({"quantity": 3})
        picking.move_ids.write({"picked": True})
        with self.assertRaisesRegex(UserError, "processed in full"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertFalse(picking.backorder_ids)

    def test_block_partially_picked_moves(self):
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        product_2 = self.env["product.product"].create(
            {"name": "Test Kit Component 2", "is_storable": True}
        )
        self.Quant._update_available_quantity(product_2, self.stock_location, 5)
        picking = self._create_picking(5)
        picking.move_ids = [
            Command.create(
                {
                    "name": product_2.name,
                    "product_id": product_2.id,
                    "product_uom_qty": 5,
                    "product_uom": product_2.uom_id.id,
                    "location_id": self.stock_location.id,
                    "location_dest_id": self.shelf_location.id,
                }
            )
        ]
        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        picking.move_ids[0].write({"picked": True})
        with self.assertRaisesRegex(UserError, "processed in full"):
            picking.button_validate()
        self.assertFalse(picking.backorder_ids)

    def test_block_partially_picked_lines(self):
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(5)
        self.assertEqual(picking.state, "assigned")
        line = picking.move_line_ids[0]
        line.write({"quantity": 4})
        line.copy({"quantity": 1})
        line.write({"picked": True})
        with self.assertRaisesRegex(UserError, "processed in full"):
            picking.button_validate()
        self.assertFalse(picking.backorder_ids)

    def test_list_every_move_left_to_pick(self):
        products = self.product | self.env["product.product"].create(
            [
                {
                    "name": f"Test Kit Component {number}",
                    "default_code": default_code,
                    "is_storable": True,
                }
                for number, default_code in ((2, "KC2"), (3, "KC3"), (4, False))
            ]
        )
        for product in products:
            self.Quant._update_available_quantity(product, self.stock_location, 5)
        picking = self.Picking.create(
            {
                "picking_type_id": self.picking_type.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.shelf_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_uom_qty": 5,
                            "product_uom": product.uom_id.id,
                            "location_id": self.stock_location.id,
                            "location_dest_id": self.shelf_location.id,
                        }
                    )
                    for product in products
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        complete_move, partial_move, *_untouched_moves = picking.move_ids
        complete_move.write({"picked": True})
        partial_move.move_line_ids.write({"quantity": 2, "picked": True})
        with self.assertRaises(UserError) as error:
            picking.button_validate()
        message = error.exception.args[0]
        self.assertIn("- KC2: 3.0 Units", message)
        self.assertIn("- KC3: 5.0 Units", message)
        self.assertIn("- Test Kit Component 4: 5.0 Units", message)
        self.assertNotIn("Test Kit Component:", message)
        self.assertNotEqual(picking.state, "done")

    def test_partial_validation_allowed_without_restriction(self):
        self.picking_type.write({"restrict_partial_validation": False})
        self.Quant._update_available_quantity(self.product, self.stock_location, 5)
        picking = self._create_picking(5)
        picking.move_line_ids.write({"quantity": 3})
        picking.move_ids.write({"picked": True})
        res = picking.button_validate()
        self.assertEqual(res.get("res_model"), "stock.backorder.confirmation")
        wizard = (
            self.env["stock.backorder.confirmation"]
            .with_context(**res["context"])
            .create({})
        )
        wizard.process()
        self.assertEqual(picking.state, "done")
        self.assertTrue(picking.backorder_ids)

# License LGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError, ValidationError
from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon


class TestRestrictLot(BaseCommon):
    _test_user_groups = ("stock.group_stock_manager",)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.output_loc = cls.env.ref("stock.stock_location_output")
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test Product",
                "type": "consu",
                "is_storable": True,
                "tracking": "lot",
            }
        )
        cls.warehouse.write({"delivery_steps": "pick_ship"})
        cls.stock_loc = cls.warehouse.lot_stock_id

        # Set up a pull route from an external warehouse
        cls.warehouse2 = cls.env["stock.warehouse"].create(
            {"name": __name__, "code": "_WH2"}
        )
        cls.warehouse.resupply_wh_ids = cls.warehouse2
        route = cls.env["stock.route"].search(
            [("supplied_wh_id", "=", cls.warehouse.id)]
        )
        assert route
        cls.product.route_ids = route

        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "lot1",
                "product_id": cls.product.id,
                "company_id": cls.warehouse.company_id.id,
            }
        )

    def _create_move_with_lot(self):
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.stock_loc.id,
                "location_dest_id": self.output_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "procure_method": "make_to_order",
                "warehouse_id": self.warehouse.id,
                "route_ids": [(6, 0, self.warehouse.delivery_route_id.ids)],
                "restrict_lot_id": self.lot.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        new_lot = self.env["stock.lot"].create(
            {
                "name": "lot2",
                "product_id": self.product.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        return move, new_lot

    def _create_move_dest(self):
        return self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.customer_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_dest_id": self.output_loc.id,
                "procure_method": "make_to_order",
                "warehouse_id": self.warehouse.id,
                "route_ids": [(6, 0, self.warehouse.delivery_route_id.ids)],
                "state": "waiting",
                "restrict_lot_id": self.lot.id,
            }
        )

    def test_00_move_restrict_lot_propagation(self):
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.stock_loc.id,
                "location_dest_id": self.output_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "procure_method": "make_to_order",
                "warehouse_id": self.warehouse.id,
                "route_ids": [(6, 0, self.warehouse.delivery_route_id.ids)],
                "restrict_lot_id": self.lot.id,
            }
        )
        move._action_confirm()
        orig_move = move.move_orig_ids
        self.assertEqual(orig_move.restrict_lot_id.id, self.lot.id)

    def test_01_move_split_and_copy(self):
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.stock_loc.id,
                "location_dest_id": self.output_loc.id,
                "product_uom_qty": 2,
                "uom_id": self.product.uom_id.id,
                "procure_method": "make_to_stock",
                "warehouse_id": self.warehouse.id,
                "route_ids": [(6, 0, self.warehouse.delivery_route_id.ids)],
                "restrict_lot_id": self.lot.id,
            }
        )
        move._action_confirm()
        vals_list = move._split(1)
        new_move = self.env["stock.move"].create(vals_list)
        self.assertEqual(new_move.restrict_lot_id.id, move.restrict_lot_id.id)
        other_move = move.copy()
        self.assertFalse(other_move.restrict_lot_id.id)

    def _update_product_stock(self, qty, lot_id=False, location=None):
        quant = self.env["stock.quant"].create(
            {
                "product_id": self.product.id,
                "location_id": (
                    location.id if location else self.warehouse.lot_stock_id.id
                ),
                "lot_id": lot_id,
                "inventory_quantity": qty,
            }
        )
        quant.action_apply_inventory()

    def test_set_quantity_with_quants_of_other_lots(self):
        """Setting the quantity of a move from a location that bypasses
        reservation must not fail because of quants of other lots."""
        lot2 = self.env["stock.lot"].create(
            {
                "name": "lot2",
                "product_id": self.product.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        self._update_product_stock(1, self.lot.id, location=self.customer_loc)
        self._update_product_stock(1, lot2.id, location=self.customer_loc)
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.customer_loc.id,
                "location_dest_id": self.stock_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "restrict_lot_id": lot2.id,
            }
        )
        move._action_confirm()
        move.quantity = 0
        move.quantity = 1
        self.assertEqual(move.move_line_ids.lot_id, lot2)
        self.assertEqual(move.quantity, 1)

    def test_02_move_restrict_lot_reservation(self):
        lot2 = self.env["stock.lot"].create(
            {
                "name": "lot2",
                "product_id": self.product.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        self._update_product_stock(1, lot2.id)

        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.customer_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "warehouse_id": self.warehouse.id,
                "restrict_lot_id": self.lot.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        # move should not reserve wrong free lot
        self.assertEqual(move.state, "confirmed")

        self._update_product_stock(1, self.lot.id)
        move._action_assign()
        self.assertEqual(move.state, "assigned")
        self.assertEqual(move.move_line_ids.lot_id.id, self.lot.id)

    @mute_logger("odoo.models.unlink")
    def test_procurement_with_2_steps_output(self):
        # make warehouse output in two step
        self.env["res.config.settings"].write(
            {
                "group_stock_adv_location": True,
                "group_stock_multi_locations": True,
            }
        )

        self.product.categ_id.route_ids |= self.warehouse.delivery_route_id
        location_1 = self.env["stock.location"].create(
            {"name": "loc1", "location_id": self.warehouse.lot_stock_id.id}
        )
        location_2 = self.env["stock.location"].create(
            {"name": "loc2", "location_id": self.warehouse.lot_stock_id.id}
        )

        # create goods in stock
        lot2 = self.env["stock.lot"].create(
            {
                "name": "lot 2",
                "product_id": self.product.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        self._update_product_stock(10, self.lot.id, location=location_1)
        self._update_product_stock(10, self.lot.id, location=location_2)
        self._update_product_stock(5, lot2.id, location=location_1)
        self._update_product_stock(25, lot2.id, location=location_2)

        # create a procurement with two lines of same product with different lots
        reference = self.env["stock.reference"].create({"name": "My procurement"})
        self.env["stock.rule"].run(
            [
                self.env["stock.rule"].Procurement(
                    self.product,
                    15,
                    self.product.uom_id,
                    self.customer_loc,
                    "a name",
                    "an origin restrict on lot 1",
                    self.env.company,
                    {
                        "warehouse_id": self.warehouse,
                        "reference_ids": reference,
                        "restrict_lot_id": self.lot.id,
                    },
                ),
                self.env["stock.rule"].Procurement(
                    self.product,
                    30,
                    self.product.uom_id,
                    self.customer_loc,
                    "a name",
                    "an origin restrict on lot 2",
                    self.env.company,
                    {
                        "warehouse_id": self.warehouse,
                        "reference_ids": reference,
                        "restrict_lot_id": lot2.id,
                    },
                ),
            ]
        )
        # make sure in the two stock picking we get right quantities
        # for expected lot and locations

        def assert_move_qty_per_lot(moves, expect_lot, expect_qty):
            concern_move = moves.filtered(lambda mov: mov.restrict_lot_id == expect_lot)
            self.assertEqual(len(concern_move), 1)
            self.assertEqual(concern_move.product_uom_qty, expect_qty)

        def assert_move_line_per_lot_and_location(
            move_lines, expect_lot, expect_from_location, expect_reserved_qty
        ):
            concern_move_line = move_lines.filtered(
                lambda mov: (
                    mov.lot_id == expect_lot and mov.location_id == expect_from_location
                )
            )
            self.assertEqual(len(concern_move_line), 1)
            self.assertEqual(
                concern_move_line.quantity_product_uom, expect_reserved_qty
            )

        pick = reference.move_ids.picking_id[0]
        self.assertEqual(pick.state, "assigned")
        self.assertEqual(len(pick.move_ids), 2)
        assert_move_qty_per_lot(pick.move_ids, self.lot, 15)
        assert_move_qty_per_lot(pick.move_ids, lot2, 30)
        assert_move_line_per_lot_and_location(
            pick.move_line_ids, self.lot, location_1, 10
        )
        assert_move_line_per_lot_and_location(
            pick.move_line_ids, self.lot, location_2, 5
        )
        assert_move_line_per_lot_and_location(pick.move_line_ids, lot2, location_1, 5)
        assert_move_line_per_lot_and_location(pick.move_line_ids, lot2, location_2, 25)
        pick.button_validate()
        self.assertEqual(pick.state, "done")

        delivery = reference.move_ids.picking_id - pick
        self.assertEqual(delivery.picking_type_id.code, "outgoing")
        self.assertEqual(delivery.state, "assigned")

        assert_move_qty_per_lot(delivery.move_ids, self.lot, 15)
        assert_move_qty_per_lot(delivery.move_ids, lot2, 30)
        # Return picking
        return_pick = pick._create_return()
        lots = return_pick.move_ids.restrict_lot_id
        self.assertIn(self.lot, lots)
        self.assertIn(lot2, lots)

    def test_compute_quantites(self):
        self._update_product_stock(1, self.lot.id, location=self.stock_loc)
        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.stock_loc.id,
                "location_dest_id": self.customer_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "procure_method": "make_to_stock",
                "warehouse_id": self.warehouse.id,
                "route_ids": [(6, 0, self.warehouse.delivery_route_id.ids)],
                "restrict_lot_id": self.lot.id,
            }
        )
        move._action_confirm()
        move._action_assign()

        lot2 = self.lot.copy({"name": "lot2"})
        self._update_product_stock(1, lot2.id, location=self.stock_loc)
        move2 = move.copy()
        move2.restrict_lot_id = lot2.id
        move2._action_confirm()
        move2._action_assign()

        product = move.product_id
        self.assertEqual(product.outgoing_qty, 2)

        product.invalidate_recordset()
        product = product.with_context(lot_id=self.lot.id)
        self.assertEqual(product.outgoing_qty, 1)

        product.invalidate_recordset()
        product = product.with_context(lot_id=lot2.id)
        self.assertEqual(product.outgoing_qty, 1)

    def test_move_validation_inconsistent_lot(self):
        """
        Check that an error is raised when performing a move _action_done()
        if the lot restriction on the move is inconsistent with the
        lot in the move line
        """
        lot2 = self.env["stock.lot"].create(
            {
                "name": "lot2",
                "product_id": self.product.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        self._update_product_stock(1, lot2.id)

        move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.customer_loc.id,
                "product_uom_qty": 1,
                "uom_id": self.product.uom_id.id,
                "warehouse_id": self.warehouse.id,
                "restrict_lot_id": self.lot.id,
            }
        )
        move_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": move.product_id.id,
                "quantity": 1,
                "uom_id": move.uom_id.id,
                "location_id": move.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "lot_id": lot2.id,
            }
        )
        self.assertRaises(UserError, move._action_done)
        move_line.lot_id = self.lot
        move._action_done()

    def test_restrict_lot_propagation_dest_moves(self):
        move, new_lot = self._create_move_with_lot()
        move_dest = self._create_move_dest()
        move.move_dest_ids = [(4, move_dest.id)]
        self.assertEqual(move_dest.restrict_lot_id, self.lot)
        move.restrict_lot_id = new_lot.id
        self.assertEqual(move_dest.restrict_lot_id, new_lot)

    def test_restrict_lot_propagation_origin_moves(self):
        move, new_lot = self._create_move_with_lot()
        orig_move = move.move_orig_ids
        self.assertEqual(orig_move.restrict_lot_id, self.lot)
        move.restrict_lot_id = new_lot.id
        self.assertEqual(orig_move.restrict_lot_id, new_lot)

    def test_restrict_lot_propagation_origin_and_dest_moves(self):
        move, new_lot = self._create_move_with_lot()
        move_dest = self._create_move_dest()
        move.move_dest_ids = [(4, move_dest.id)]
        orig_move = move.move_orig_ids
        self.assertEqual(move_dest.restrict_lot_id, self.lot)
        self.assertEqual(orig_move.restrict_lot_id, self.lot)
        move.restrict_lot_id = new_lot.id
        self.assertEqual(orig_move.restrict_lot_id, new_lot)
        self.assertEqual(move_dest.restrict_lot_id, new_lot)

    def test_restrict_lot_no_propagation_error(self):
        move, new_lot = self._create_move_with_lot()
        orig_move = move.move_orig_ids
        orig_move._action_assign()
        orig_move.quantity = orig_move.product_uom_qty
        orig_move.picked = True
        orig_move._action_done()
        self.assertEqual(orig_move.state, "done")
        with self.assertRaises(ValidationError) as m:
            move.restrict_lot_id = new_lot.id
        self.assertIn("You can't modify the Lot/Serial number", m.exception.args[0])

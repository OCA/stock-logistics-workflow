# Copyright 2026 Atrium res Informatica
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)

from . import common


class TestWarehouseFlowPush(common.CommonFlow):
    delivery_pull = False

    def test_flow_pick_ship(self):
        """Replace the initial move by a pick move pushing the ship move."""
        moves_before = self.env["stock.move"].search([])
        flow = self._get_flow("pick_ship")
        self._run_procurement(self.product, 10, flow.carrier_ids)
        move_pick = self.env["stock.move"].search([]) - moves_before
        self.assertRecordValues(
            move_pick,
            [
                {
                    "picking_type_id": flow.pick_type_id.id,
                    "location_id": self.loc_stock.id,
                    "location_dest_id": flow.to_output_stock_loc_id.id,
                },
            ],
        )
        move_pick.picking_id.action_assign()
        self._validate_picking(move_pick.picking_id)
        # The ship move is pushed once the goods are picked
        move_ship = move_pick.move_dest_ids
        to_picking_type = flow.to_picking_type_id
        self.assertRecordValues(
            move_ship,
            [
                {
                    "picking_type_id": to_picking_type.id,
                    "location_id": to_picking_type.default_location_src_id.id,
                    "location_dest_id": self.loc_customer.id,
                },
            ],
        )
        self.assertIn(flow.sequence_prefix, move_ship.picking_id.name)

    def test_flow_replaces_the_delivery_of_a_two_steps_warehouse(self):
        self.wh.delivery_steps = "pick_ship"
        moves_before = self.env["stock.move"].search([])
        flow = self._get_flow("ship_only")
        self._run_procurement(self.product, 10, flow.carrier_ids)
        move_ship = self.env["stock.move"].search([]) - moves_before
        self.assertRecordValues(
            move_ship,
            [
                {
                    "picking_type_id": flow.to_picking_type_id.id,
                    "location_id": self.loc_stock.id,
                    "location_dest_id": self.loc_customer.id,
                },
            ],
        )
        move_ship.picking_id.action_assign()
        self._validate_picking(move_ship.picking_id)
        self.assertFalse(move_ship.move_dest_ids)

    def test_split(self):
        self._prepare_split_test()
        moves = self._run_split_flow()
        self.assertEqual(moves.mapped("product_qty"), [4, 1])
        self.assertEqual(moves.mapped("picking_type_id.code"), ["internal", "outgoing"])

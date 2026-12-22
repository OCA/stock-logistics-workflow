# Copyright 2024-2025 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import Form

from odoo.addons.stock_valuation_fifo_lot.hooks import post_init_hook
from odoo.addons.stock_valuation_fifo_lot.tests.common import (
    TestStockValuationFifoCommon,
)


class TestStockValuationFifoLot(TestStockValuationFifoCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def test_receive_deliver_return_deliver_lot(self):
        pick_in, move_in = self.create_picking(
            "in", ["001", "002", "003"], ml_qty=5.0, price=100.0
        )
        self.assertEqual(len(pick_in.move_line_ids), 3)
        self.assertEqual(move_in.stock_valuation_layer_ids.remaining_value, 1500.0)
        self.assertEqual(move_in.stock_valuation_layer_ids.remaining_qty, 15.0)
        pick_out, move_out = self.create_picking("out", ["002"])
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -500.0)
        self.assertEqual(move_in.stock_valuation_layer_ids.remaining_qty, 10.0)
        ret_move_in = self.transfer_return(pick_out, 5.0)
        self.assertEqual(ret_move_in.stock_valuation_layer_ids.remaining_qty, 5.0)
        self.assertEqual(ret_move_in.stock_valuation_layer_ids.remaining_value, 500.0)
        _, move_out_2 = self.create_picking("out", ["002"])
        self.assertEqual(move_out_2.stock_valuation_layer_ids.value, -500.0)
        self.assertEqual(ret_move_in.stock_valuation_layer_ids.remaining_qty, 0.0)

    def test_delivery_use_incoming_price(self):
        self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        pick_out, move_out = self.create_picking("out", ["002"], ml_qty=5.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -1000.0)
        ret_move_in = self.transfer_return(pick_out, 5.0)
        self.assertEqual(ret_move_in.stock_valuation_layer_ids.remaining_value, 1000.0)

    def test_change_qty_done_in_done_move_line(self):
        _, move_in = self.create_picking("in", ["001"], ml_qty=5.0, price=500.0)
        self.assertEqual(move_in.stock_valuation_layer_ids.remaining_value, 2500.0)
        ml_in = move_in.move_line_ids[0]
        with self.assertRaises(UserError):
            ml_in.quantity += 1.0
        _, move_out = self.create_picking("out", ["001"], ml_qty=5.0)
        ml_out = move_out.move_line_ids[0]
        with self.assertRaises(UserError):
            ml_out.quantity -= 1.0

    def test_inventory_adjustment_after_multiple_receipts(self):
        self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        lot_002 = self.env["stock.lot"].search(
            [("name", "=", "002"), ("product_id", "=", self.product.id)], limit=1
        )
        quant_002 = self.env["stock.quant"].search(
            [
                ("location_id", "=", self.stock_loc.id),
                ("product_id", "=", self.product.id),
                ("lot_id", "=", lot_002.id),
            ]
        )
        quant_002.inventory_quantity = 10.0
        quant_002.action_apply_inventory()
        move_adj = self.env["stock.move"].search(
            [("product_id", "=", self.product.id), ("is_inventory", "=", True)],
            limit=1,
        )
        self.assertEqual(move_adj.stock_valuation_layer_ids.value, 1000.0)

    def test_force_fifo_lot_id(self):
        _, move_in = self.create_picking("in", ["001", "002"], ml_qty=5.0, price=100.0)
        ml_in_001 = move_in.move_line_ids.filtered(lambda ml: ml.lot_name == "001")
        ml_in_002 = move_in.move_line_ids.filtered(lambda ml: ml.lot_name == "002")
        _, move_out_002 = self.create_picking("out", ["002"], ml_qty=5.0)
        self.assertEqual(move_out_002.stock_valuation_layer_ids.value, -500.0)
        # Intentioanally create inconsistent lot balances between stock.quant and
        # stock.move.line.
        # Move line qty_remaining is changed from 5.0 to 0.0 for lot 001
        ml_in_001.qty_consumed = 5.0
        self.assertEqual(ml_in_001.qty_remaining, 0.0)
        self.assertEqual(ml_in_001.value_remaining, 0.0)
        # Move line qty_remaining is changed from 0.0 to 5.0 for lot 001
        ml_in_002.qty_consumed = 0.0
        self.assertEqual(ml_in_002.qty_remaining, 5.0)
        self.assertEqual(ml_in_002.value_remaining, 500.0)
        # Lot 002 has no on-hand quantity but still has a remaining value, so it
        # can be selected as a forced FIFO lot.
        lot_002 = ml_in_002.lot_id
        self.assertTrue(lot_002.is_force_fifo_candidate)
        # Create delivery for lot 001
        with self.assertRaises(UserError):
            self.create_picking("out", ["001"], ml_qty=5.0)
        _, move_out_001 = self.create_picking(
            "out", ["001"], ml_qty=5.0, force_lot_name="002"
        )
        self.assertEqual(move_out_001.stock_valuation_layer_ids.value, -500.0)
        # Lot 002 has no remaining value anymore.
        self.assertFalse(lot_002.is_force_fifo_candidate)

    def test_avco_product_receipt(self):
        self.product.categ_id.property_cost_method = "average"
        _, move_in = self.create_picking("in", ["001", "002"], ml_qty=5.0, price=100.0)
        self.assertFalse(move_in.stock_valuation_layer_ids.lot_ids)

    def test_fifo_revaluation_lot(self):
        pick_in, move_in = self.create_picking(
            "in", ["001", "002", "003"], ml_qty=5.0, price=100.0
        )
        self.assertEqual(len(pick_in.move_line_ids), 3)
        origin_layer = move_in.stock_valuation_layer_ids
        self.assertEqual(origin_layer.remaining_value, 1500.0)
        self.assertEqual(origin_layer.remaining_qty, 15.0)
        lot_001 = self.env["stock.lot"].search(
            [("product_id", "=", self.product.id), ("name", "=", "001")], limit=1
        )
        self.assertTrue(lot_001, "Lot 001 should exist")
        expense_account = self.env["account.account"].search(
            [("account_type", "=", "expense")], limit=1
        )
        revaluation = self.env["stock.valuation.layer.revaluation"].create(
            {
                "product_id": self.product.id,
                "company_id": self.env.company.id,
                "lot_id": lot_001.id,
                "added_value": 0.0,
                "reason": "Test Revaluation Lot 001",
                "account_id": expense_account.id,
            }
        )
        self.assertEqual(revaluation.new_value, 500.0)
        with self.assertRaises(UserError):
            revaluation.added_value = -550.0
            revaluation._compute_new_value()
        revaluation.added_value = -10.0
        self.assertEqual(revaluation.new_value, 490.0)
        quant = self.env["stock.quant"].search(
            [("lot_id", "=", lot_001.id), ("location_id.usage", "=", "internal")]
        )
        quant.in_date = "2020-01-01 00:00:00"
        revaluation.action_validate_revaluation()
        self.assertEqual(str(quant.in_date), "2020-01-01 00:00:00")
        move_lines = self.env["stock.move.line"].search(
            [
                ("product_id", "=", self.product.id),
                ("lot_id", "=", lot_001.id),
                ("state", "=", "done"),
            ],
            order="id",
        )
        self.assertEqual(len(move_lines), 3, "There should be three move lines")
        # 1st move line is the original incoming move line
        self.assertEqual(move_lines[0].move_id, origin_layer.stock_move_id)
        self.assertEqual(move_lines[0].qty_remaining, 0.0)
        self.assertEqual(move_lines[0].value_remaining, 0.0)
        self.assertEqual(origin_layer.remaining_qty, 10.0)
        self.assertEqual(origin_layer.remaining_value, 1000.0)
        # 2nd move line is the revaluation "out" move line
        self.assertEqual(move_lines[1].location_id.usage, "internal")
        self.assertNotEqual(move_lines[1].location_dest_id.usage, "internal")
        self.assertEqual(move_lines[1].quantity, 5.0)
        reval_out_layer = move_lines[1].move_id.stock_valuation_layer_ids
        self.assertEqual(reval_out_layer.quantity, -5.0)
        self.assertEqual(reval_out_layer.unit_cost, 100.0)
        self.assertEqual(reval_out_layer.value, -500.0)
        accounts = reval_out_layer.account_move_id.line_ids.mapped("account_id")
        self.assertIn(expense_account, accounts)
        # 3rd move line is the revaluation "in" move line
        self.assertNotEqual(move_lines[2].location_id.usage, "internal")
        self.assertEqual(move_lines[2].location_dest_id.usage, "internal")
        self.assertEqual(move_lines[2].quantity, 5.0)
        self.assertEqual(move_lines[2].qty_remaining, 5.0)
        self.assertEqual(move_lines[2].value_remaining, 490.0)
        self.assertEqual(origin_layer.remaining_qty, 10.0)
        self.assertEqual(origin_layer.remaining_value, 1000.0)
        reval_in_layer = move_lines[2].move_id.stock_valuation_layer_ids
        self.assertEqual(reval_in_layer.quantity, 5.0)
        self.assertEqual(reval_in_layer.unit_cost, 98.0)
        self.assertEqual(reval_in_layer.value, 490.0)
        self.assertEqual(reval_in_layer.remaining_qty, 5.0)
        self.assertEqual(reval_in_layer.remaining_value, 490.0)
        accounts = reval_in_layer.account_move_id.line_ids.mapped("account_id")
        self.assertIn(expense_account, accounts)
        # Consume lot 001
        _, move_out = self.create_picking("out", ["001"], ml_qty=5.0)
        move_out_layer = move_out.stock_valuation_layer_ids
        self.assertEqual(move_out_layer.quantity, -5.0)
        self.assertEqual(move_out_layer.unit_cost, 98.0)
        self.assertEqual(move_out_layer.value, -490.0)
        self.assertEqual(reval_in_layer.remaining_qty, 0.0)
        self.assertEqual(reval_in_layer.remaining_value, 0.0)

    def test_deliver_multiple_lots_different_costs(self):
        _, move_in_1 = self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        _, move_in_2 = self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        _, move_out = self.create_picking("out", ["002", "001"], ml_qty=5.0)
        layer = move_out.stock_valuation_layer_ids
        self.assertEqual(layer.quantity, -10.0)
        self.assertEqual(layer.value, -1500.0)
        self.assertEqual(layer.unit_cost, 150.0)
        self.assertEqual(layer.lot_ids, move_out.lot_ids)
        for move_in in move_in_1 | move_in_2:
            self.assertEqual(move_in.stock_valuation_layer_ids.remaining_qty, 0.0)
            self.assertEqual(move_in.stock_valuation_layer_ids.remaining_value, 0.0)
            self.assertEqual(move_in.move_line_ids.qty_consumed, 5.0)
            self.assertEqual(move_in.move_line_ids.qty_remaining, 0.0)
        self.assertEqual(move_in_1.move_line_ids.value_consumed, 500.0)
        self.assertEqual(move_in_2.move_line_ids.value_consumed, 1000.0)

    def test_deliver_later_lot_then_earlier_lot(self):
        _, move_in_1 = self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        _, move_in_2 = self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        _, move_out_2 = self.create_picking("out", ["002"], ml_qty=3.0)
        self.assertEqual(move_out_2.stock_valuation_layer_ids.value, -600.0)
        self.assertEqual(move_in_1.stock_valuation_layer_ids.remaining_qty, 5.0)
        self.assertEqual(move_in_2.stock_valuation_layer_ids.remaining_qty, 2.0)
        self.assertEqual(move_in_2.move_line_ids.value_remaining, 400.0)
        _, move_out_1 = self.create_picking("out", ["001"], ml_qty=5.0)
        self.assertEqual(move_out_1.stock_valuation_layer_ids.value, -500.0)
        self.assertEqual(move_in_1.stock_valuation_layer_ids.remaining_qty, 0.0)
        self.assertEqual(move_in_2.stock_valuation_layer_ids.remaining_value, 400.0)

    def test_serial_specific_cost(self):
        self.product.tracking = "serial"
        self.create_picking("in", ["SN1"], ml_qty=1.0, price=100.0)
        self.create_picking("in", ["SN2"], ml_qty=1.0, price=300.0)
        self.create_picking("in", ["SN3"], ml_qty=1.0, price=200.0)
        _, move_out = self.create_picking("out", ["SN2"], ml_qty=1.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -300.0)
        _, move_out = self.create_picking("out", ["SN3", "SN1"], ml_qty=1.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -300.0)
        self.assertEqual(self.product.quantity_svl, 0.0)
        self.assertEqual(self.product.value_svl, 0.0)

    def test_receipt_in_other_uom(self):
        dozen = self.env.ref("uom.product_uom_dozen")
        _, move_in = self.create_picking(
            "in", ["001"], ml_qty=1.0, price=100.0, uom=dozen
        )
        ml_in = move_in.move_line_ids
        self.assertEqual(ml_in.qty_base, 12.0)
        self.assertEqual(ml_in.qty_remaining, 12.0)
        self.assertEqual(ml_in.value_remaining, 1200.0)
        _, move_out = self.create_picking("out", ["001"], ml_qty=6.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -600.0)
        self.assertEqual(ml_in.qty_consumed, 6.0)
        self.assertEqual(ml_in.qty_remaining, 6.0)
        self.assertEqual(ml_in.value_remaining, 600.0)

    def test_deliver_more_than_lot_balance(self):
        self.create_picking("in", ["001", "002"], ml_qty=5.0, price=100.0)
        with self.assertRaisesRegex(UserError, "Negative inventory is not allowed"):
            self.create_picking("out", ["001"], ml_qty=8.0)

    def test_untracked_product_standard_fifo(self):
        self.product.tracking = "none"
        _, move_in_1 = self.create_picking("in", [False], ml_qty=5.0, price=100.0)
        self.create_picking("in", [False], ml_qty=5.0, price=200.0)
        _, move_out = self.create_picking("out", [False], ml_qty=7.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -900.0)
        self.assertFalse(move_in_1.stock_valuation_layer_ids.lot_ids)
        self.assertFalse(move_out.stock_valuation_layer_ids.lot_ids)
        self.assertEqual(move_in_1.move_line_ids.qty_remaining, 0.0)

    def test_inventory_adjustment_without_lot_cost(self):
        self.env.company.use_lot_cost_for_new_stock = False
        self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        self.product.with_context(disable_auto_svl=True).standard_price = 150.0
        quant_002 = self.env["stock.quant"].search(
            [
                ("location_id", "=", self.stock_loc.id),
                ("product_id", "=", self.product.id),
                ("lot_id", "=", self._get_lot("002").id),
            ]
        )
        quant_002.inventory_quantity = 10.0
        quant_002.action_apply_inventory()
        move_adj = self.env["stock.move"].search(
            [("product_id", "=", self.product.id), ("is_inventory", "=", True)],
            limit=1,
        )
        self.assertEqual(move_adj.stock_valuation_layer_ids.value, 750.0)

    def test_vendor_return_uses_lot_cost(self):
        self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        pick_in_2, _ = self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        return_move = self.transfer_return(pick_in_2, 5.0)
        self.assertEqual(return_move.move_line_ids.lot_id, self._get_lot("002"))
        self.assertEqual(return_move.stock_valuation_layer_ids.value, -1000.0)
        self.assertEqual(self.product.value_svl, 500.0)

    def test_customer_partial_return_of_one_lot(self):
        self.create_picking("in", ["001"], ml_qty=5.0, price=100.0)
        self.create_picking("in", ["002"], ml_qty=5.0, price=200.0)
        pick_out, move_out = self.create_picking("out", ["001", "002"], ml_qty=5.0)
        self.assertEqual(move_out.stock_valuation_layer_ids.value, -1500.0)
        return_wizard = Form(
            self.env["stock.return.picking"].with_context(
                active_ids=pick_out.ids,
                active_id=pick_out.id,
                active_model="stock.picking",
            )
        ).save()
        lot_002 = self._get_lot("002")
        return_lines = return_wizard.product_return_moves
        return_lines.quantity = 0.0
        # stock_picking_return_lot gives one line per lot
        return_lines.filtered(
            lambda x: "lot_id" not in x or x.lot_id == lot_002
        ).quantity = 2.0
        action = return_wizard.create_returns()
        return_pick = self.env["stock.picking"].browse(action["res_id"])
        return_pick.move_ids.move_line_ids.unlink()
        self.env["stock.move.line"].create(
            {
                "move_id": return_pick.move_ids.id,
                "picking_id": return_pick.id,
                "product_id": self.product.id,
                "location_id": self.cust_loc.id,
                "location_dest_id": self.stock_loc.id,
                "lot_id": self._get_lot("002").id,
                "quantity": 2.0,
                "picked": True,
            }
        )
        return_pick.button_validate()
        layer = return_pick.move_ids.stock_valuation_layer_ids
        # Valued at the cost of lot 002, not at the average of the delivery.
        self.assertEqual(layer.value, 400.0)
        self.assertEqual(layer.lot_ids, self._get_lot("002"))
        _, move_out_2 = self.create_picking("out", ["002"], ml_qty=2.0)
        self.assertEqual(move_out_2.stock_valuation_layer_ids.value, -400.0)

    def test_post_init_hook_rebuilds_lot_balances(self):
        _, move_in = self.create_picking("in", ["001", "002"], ml_qty=5.0, price=100.0)
        _, move_out = self.create_picking("out", ["001"], ml_qty=3.0)
        svls = (move_in | move_out).stock_valuation_layer_ids
        mls = move_in.move_line_ids
        # Simulate data created before the module was installed.
        svls.lot_ids = False
        mls.write({"qty_base": 0.0, "qty_consumed": 0.0, "value_consumed": 0.0})
        self.assertEqual(mls.mapped("qty_remaining"), [0.0, 0.0])
        post_init_hook(self.env)
        self.assertEqual(move_in.stock_valuation_layer_ids.lot_ids, move_in.lot_ids)
        self.assertEqual(move_out.stock_valuation_layer_ids.lot_ids, move_out.lot_ids)
        ml_001, ml_002 = mls.sorted("id")
        self.assertEqual(ml_001.qty_base, 5.0)
        self.assertEqual(ml_001.qty_consumed, 3.0)
        self.assertEqual(ml_001.value_consumed, 300.0)
        self.assertEqual(ml_001.qty_remaining, 2.0)
        self.assertEqual(ml_001.value_remaining, 200.0)
        self.assertEqual(ml_002.qty_remaining, 5.0)
        self.assertEqual(ml_002.value_remaining, 500.0)

    def test_revaluation_lot_choices(self):
        self.create_picking("in", ["001", "002"], ml_qty=5.0, price=100.0)
        self.create_picking("out", ["002"], ml_qty=5.0)
        revaluation = self.env["stock.valuation.layer.revaluation"].create(
            {
                "product_id": self.product.id,
                "company_id": self.env.company.id,
                "added_value": 0.0,
            }
        )
        self.assertTrue(revaluation.display_lot_id)
        self.assertEqual(revaluation.allowed_lot_ids, self._get_lot("001"))

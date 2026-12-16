# Copyright 2026 Tecnativa - Eduardo Ezerouali
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockLandedCostSpecificSelection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.supplier_location = cls.env.ref("stock.stock_location_suppliers")
        # Without automated valuation, no accounts are needed
        cls.category = cls.env["product.category"].create(
            {
                "name": "Test AVCO category",
                "property_cost_method": "average",
                "property_valuation": "manual_periodic",
            }
        )
        cost_product = cls.env["product.product"].create(
            {"name": "Test cost", "type": "service", "landed_cost_ok": True}
        )
        journal = cls.env["account.journal"].create(
            {"name": "Test landed costs", "code": "TLC", "type": "general"}
        )
        cls.move1 = cls._create_receipt_move("Test product 1", 5)
        cls.move2 = cls._create_receipt_move("Test product 2", 10)
        cls.moves = cls.move1 + cls.move2
        cls.cost = cls.env["stock.landed.cost"].create(
            {
                "picking_ids": [Command.set(cls.moves.picking_id.ids)],
                "account_journal_id": journal.id,
                "cost_lines": [
                    Command.create(
                        {
                            "product_id": cost_product.id,
                            "price_unit": price,
                            "split_method": "by_quantity",
                        }
                    )
                    for price in (60, 30)
                ],
            }
        )
        cls.line1, cls.line2 = cls.cost.cost_lines

    @classmethod
    def _create_receipt_move(cls, product_name, qty):
        product = cls.env["product.product"].create(
            {
                "name": product_name,
                "type": "product",
                "categ_id": cls.category.id,
            }
        )
        locations = {
            "location_id": cls.supplier_location.id,
            "location_dest_id": cls.warehouse.lot_stock_id.id,
        }
        picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": cls.warehouse.in_type_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "price_unit": 10,
                            **locations,
                        }
                    )
                ],
                **locations,
            }
        )
        picking.action_confirm()
        picking.move_ids.quantity_done = qty
        picking._action_done()
        return picking.move_ids

    def _assert_split(self, line, expected):
        adjustments = self.cost.valuation_adjustment_lines.filtered(
            lambda x: x.cost_line_id == line
        )
        self.assertEqual(
            {x.move_id: x.additional_landed_cost for x in adjustments}, expected
        )

    def test_specific_selection(self):
        # All the lines with selection
        self.line1.move_ids = self.move1
        self.line2.move_ids = self.moves
        self.cost.compute_landed_cost()
        self._assert_split(self.line1, {self.move1: 60})
        self._assert_split(self.line2, {self.move1: 10, self.move2: 20})
        # No selection: split among all the moves
        self.cost.cost_lines.move_ids = False
        self.cost.compute_landed_cost()
        self._assert_split(self.line1, {self.move1: 20, self.move2: 40})
        self._assert_split(self.line2, {self.move1: 10, self.move2: 20})
        # Only one line with selection
        self.line1.move_ids = self.move2
        self.cost.compute_landed_cost()
        self._assert_split(self.line1, {self.move2: 60})
        self._assert_split(self.line2, {self.move1: 10, self.move2: 20})
        self.cost.button_validate()
        layers = self.cost.stock_valuation_layer_ids
        self.assertEqual(sum(layers.mapped("value")), 90)

# Copyright 2017 Camptocamp SA - Damien Crier, Alexandre Fayolle
# Copyright 2017 ForgeFlow, S.L.
# Copyright 2017 Serpent Consulting Services Pvt. Ltd.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.tests import Form, common


class TestStockMove(common.TransactionCase):
    def setUp(self):
        super().setUp()
        # Useful models
        self.Picking = self.env["stock.picking"]
        self.product_id_1 = self.env.ref("product.product_product_8")
        self.product_id_2 = self.env.ref("product.product_product_11")
        self.product_id_3 = self.env.ref("product.product_product_6")
        self.picking_type_in = self.env.ref("stock.warehouse0").in_type_id
        self.supplier_location = self.env.ref("stock.stock_location_suppliers")
        self.customer_location = self.env.ref("stock.stock_location_customers")

    def _create_picking(self):
        """Create a Picking."""
        picking = self.Picking.create(
            {
                "picking_type_id": self.picking_type_in.id,
                "location_id": self.supplier_location.id,
                "location_dest_id": self.customer_location.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "move 1",
                            "product_id": self.product_id_1.id,
                            "product_uom_qty": 5.0,
                            "product_uom": self.product_id_1.uom_id.id,
                            "location_id": self.supplier_location.id,
                            "location_dest_id": self.customer_location.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "move 2",
                            "product_id": self.product_id_2.id,
                            "product_uom_qty": 5.0,
                            "product_uom": self.product_id_2.uom_id.id,
                            "location_id": self.supplier_location.id,
                            "location_dest_id": self.customer_location.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": "move 3",
                            "product_id": self.product_id_3.id,
                            "product_uom_qty": 5.0,
                            "product_uom": self.product_id_3.uom_id.id,
                            "location_id": self.supplier_location.id,
                            "location_dest_id": self.customer_location.id,
                        },
                    ),
                ],
            }
        )
        return picking

    def test_sale_delivery_normalizes_move_sequences(self):
        customer = self.env["res.partner"].create({"name": "Sequence Test Customer"})
        products = self.product_id_1 | self.product_id_2
        order = self.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "warehouse_id": self.picking_type_in.warehouse_id.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1,
                            "sequence": 10,
                        }
                    )
                    for product in products
                ],
            }
        )

        order.action_confirm()

        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(
            {move.product_id: move.sequence for move in order.picking_ids.move_ids},
            {self.product_id_1: 1, self.product_id_2: 2},
        )

    def _create_picking_with_reordered_moves(self):
        picking = self._create_picking()
        picking.move_ids._action_confirm()
        first, second, third = picking.move_ids_without_package
        first.sequence = 10
        second.sequence = 5
        third.sequence = 15
        return picking, first, second, third

    def test_picking_confirmation_preserves_move_order(self):
        picking, first, second, third = self._create_picking_with_reordered_moves()

        picking.action_confirm()

        self.assertEqual((first.sequence, second.sequence, third.sequence), (2, 1, 3))

    def test_picking_confirmation_can_keep_move_sequences(self):
        picking, first, second, third = self._create_picking_with_reordered_moves()

        picking.with_context(keep_line_sequence=True).action_confirm()

        self.assertEqual((first.sequence, second.sequence, third.sequence), (10, 5, 15))

    def test_move_lines_sequence(self):
        self.picking = self._create_picking()
        self.picking._compute_max_line_sequence()
        self.picking.move_ids.write({"product_uom_qty": 10.0})
        self.picking2 = self.picking.copy()
        self.assertEqual(
            self.picking2[0].move_ids[0].sequence,
            self.picking.move_ids[0].sequence,
            "The Sequence is not copied properly",
        )
        self.assertEqual(
            self.picking2[0].move_ids[1].sequence,
            self.picking.move_ids[1].sequence,
            "The Sequence is not copied properly",
        )
        self.assertEqual(
            self.picking2[0].move_ids[2].sequence,
            self.picking.move_ids[2].sequence,
            "The Sequence is not copied properly",
        )
        picking_form = Form(self.picking)
        with picking_form.move_ids_without_package.new() as move_form:
            move_form.product_id = self.product_id_1
            self.assertEqual(move_form.sequence, self.picking.max_line_sequence)

    def test_backorder(self):
        picking = self._create_picking()
        picking._compute_max_line_sequence()
        picking.action_confirm()
        picking.action_assign()
        picking.move_line_ids[0].write({"quantity": 3})
        picking.move_line_ids[2].write({"quantity": 3})
        res_dict = picking.button_validate()
        self.assertEqual(res_dict["res_model"], "stock.backorder.confirmation")
        backorder_wiz = (
            self.env["stock.backorder.confirmation"]
            .browse(res_dict.get("res_id"))
            .with_context(**res_dict["context"])
        )
        backorder_wiz.process()
        picking_backorder = self.Picking.search([("backorder_id", "=", picking.id)])
        self.assertEqual(
            picking_backorder[0].move_ids[1].sequence, 3, "Backorder wrong sequence"
        )
        self.assertEqual(
            picking_backorder[0].move_ids[0].sequence, 1, "Backorder wrong sequence"
        )

    def test_move_lines_aggregated(self):
        picking = self._create_picking()
        picking._compute_max_line_sequence()
        picking.action_confirm()
        agg_mls = picking.move_line_ids[0]._get_aggregated_product_quantities()
        for key in agg_mls:
            self.assertNotEqual(
                agg_mls[key].get("visible_sequence", "NA"),
                "NA",
                "The field visible_sequence is not added in dictionary",
            )
            self.assertEqual(
                picking.move_line_ids[0].move_id.visible_sequence,
                agg_mls[key]["visible_sequence"],
                "The Sequence is not copied properly in the aggregated move lines",
            )

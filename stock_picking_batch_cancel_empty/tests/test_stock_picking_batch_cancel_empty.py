# Copyright 2026 Tecnativa - Sergio Teruel
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import Form, TransactionCase


class TestStockPickingBatchCancelEmpty(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.picking_type = warehouse.out_type_id
        cls.stock_location = warehouse.lot_stock_id
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.product_in_stock = cls.env["product.product"].create(
            {"name": "Product in stock", "is_storable": True}
        )
        cls.product_out_of_stock = cls.env["product.product"].create(
            {"name": "Product out of stock", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product_in_stock, cls.stock_location, 10
        )

    def _create_picking(self, lines):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.picking_type.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "location_id": self.stock_location.id,
                            "location_dest_id": self.customer_location.id,
                        },
                    )
                    for product, qty in lines
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        return picking

    def _validate_batch(self, button=None):
        """A batch with a complete transfer, one with nothing available and one
        reserved but not picked, validated answering the backorder confirmation
        with the given button, if any."""
        complete = self._create_picking([(self.product_in_stock, 5)])
        complete.move_ids.picked = True
        empty = self._create_picking([(self.product_out_of_stock, 2)])
        reserved = self._create_picking([(self.product_in_stock, 2)])
        batch = self.env["stock.picking.batch"].create(
            {"picking_ids": [(6, 0, (complete | empty | reserved).ids)]}
        )
        batch.action_confirm()
        action = batch.action_done()
        if button:
            wizard = Form(
                self.env[action["res_model"]].with_context(**action["context"])
            ).save()
            getattr(wizard, button)()
        return batch, complete, empty, reserved

    def test_no_backorder_cancels_empty_pickings(self):
        batch, complete, empty, reserved = self._validate_batch(
            "process_cancel_backorder"
        )
        self.assertEqual(complete.state, "done")
        self.assertEqual(empty.state, "cancel")
        self.assertEqual(empty.batch_id, batch)
        self.assertEqual(batch.state, "done")
        # Stock was reserved for it: it is not cancelled
        self.assertEqual(reserved.state, "assigned")
        self.assertFalse(reserved.batch_id)

    def test_never_backorder_cancels_empty_pickings(self):
        self.picking_type.create_backorder = "never"
        batch, complete, empty, reserved = self._validate_batch()
        self.assertEqual(complete.state, "done")
        self.assertEqual(empty.state, "cancel")
        self.assertEqual(empty.batch_id, batch)
        self.assertEqual(batch.state, "done")
        self.assertEqual(reserved.state, "assigned")
        self.assertFalse(reserved.batch_id)

    def test_backorder_keeps_empty_pickings_waiting(self):
        batch, _complete, empty, _reserved = self._validate_batch("process")
        self.assertEqual(batch.state, "done")
        self.assertEqual(empty.state, "confirmed")
        self.assertFalse(empty.batch_id)

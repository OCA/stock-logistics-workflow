# Copyright 2026 Camptocamp SA
# @author Iván Todorovich <ivan.todorovich@camptocamp.com>
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestStockSplitOverReceipt(BaseCommon):
    """Receipts with lines above demand can be split."""

    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.product_a, cls.product_b = cls.env["product.product"].create(
            [
                {"name": "Product A", "is_storable": True},
                {"name": "Product B", "is_storable": True},
            ]
        )

    def _make_receipt(self, received_a, received_b, picking_type=None):
        """Receive the given quantities on a receipt of 1000 A and 1000 B.

        With `picking_type`, a transfer of that type is used instead.
        """
        picking_type = picking_type or self.warehouse.in_type_id
        location = picking_type.default_location_src_id
        location_dest = picking_type.default_location_dest_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": location.id,
                "location_dest_id": location_dest.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1000,
                            "location_id": location.id,
                            "location_dest_id": location_dest.id,
                        }
                    )
                    for product in (self.product_a, self.product_b)
                ],
            }
        )
        picking.action_confirm()
        move_a, move_b = picking.move_ids
        move_a.quantity = received_a
        move_b.quantity = received_b
        return picking

    def test_split_over_receipt(self):
        """A receipt with a line above its demand can be split.

        Scenario:
            1. Receive 1200 A (or 2000 A) and 500 B on a receipt of 1000 A
               and 1000 B.
            2. Split it.
        Expected:
            - The receipt keeps all of A and the 500 B received.
            - The new receipt holds the 500 B left.
            - The new receipt opens and says where it was split from.
        """
        for received_a in (1200, 2000):
            with self.subTest(received_a=received_a):
                picking = self._make_receipt(received_a, 500)
                action = picking.action_split_transfer()
                self.assertEqual(action["res_id"], picking.backorder_ids.id)
                bodies = picking.backorder_ids.message_ids.mapped("body")
                self.assertTrue(any("Split from" in body for body in bodies))
                self.assertRecordValues(
                    picking.move_ids,
                    [
                        {
                            "product_id": self.product_a.id,
                            "product_uom_qty": 1000,
                            "quantity": received_a,
                        },
                        {
                            "product_id": self.product_b.id,
                            "product_uom_qty": 500,
                            "quantity": 500,
                        },
                    ],
                )
                self.assertRecordValues(
                    picking.backorder_ids.move_ids,
                    [{"product_id": self.product_b.id, "product_uom_qty": 500}],
                )

    def test_split_over_receipt_nothing_open(self):
        """A receipt with nothing left open cannot be split.

        Scenario:
            1. Receive 1200 A and 1000 B on a receipt of 1000 A and 1000 B.
            2. Split it.
        Expected:
            - The split is refused: all demand is done.
        """
        picking = self._make_receipt(1200, 1000)
        with self.assertRaisesRegex(UserError, "Nothing to split, all demand is done"):
            picking.action_split_transfer()

    def test_split_receipt_nothing_received(self):
        """A receipt with nothing received is still refused by core.

        Scenario:
            1. Receive nothing on a receipt of 1000 A and 1000 B.
            2. Split it.
        Expected:
            - The split is refused: nothing to split.
        """
        picking = self._make_receipt(0, 0)
        with self.assertRaisesRegex(UserError, "Nothing to split. Fill the quantities"):
            picking.action_split_transfer()

    def test_split_over_delivery(self):
        """A delivery with a line above its demand still cannot be split.

        Scenario:
            1. Deliver 1200 A and 500 B on a delivery of 1000 A and 1000 B.
            2. Split it.
        Expected:
            - The split is refused by core: quantities above demand.
        """
        picking = self._make_receipt(1200, 500, picking_type=self.warehouse.out_type_id)
        with self.assertRaisesRegex(UserError, "quantities done can't be above demand"):
            picking.action_split_transfer()

    def test_split_over_receipt_done_picking(self):
        """A done receipt with a line above demand is not split again."""
        picking = self._make_receipt(1200, 500)
        picking.move_ids.picked = True
        picking.with_context(cancel_backorder=True)._action_done()
        self.assertEqual(picking.state, "done")
        self.assertIsNone(picking.action_split_transfer())
        self.assertFalse(picking.backorder_ids)

# Copyright 2026 Camptocamp SA
# @author Ricardo Almeida Soares <ricardo.almeidasoares@camptocamp.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)

from odoo import Command
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestStockLocationUnpackAtReception(BaseCommon):
    """Transfers from a location to unpack at reception take the goods out of
    their packages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.transit_location = cls.env["stock.location"].create(
            {
                "name": "Test Transit",
                "usage": "transit",
                "location_id": cls.warehouse.view_location_id.id,
                "unpack_at_reception": True,
            }
        )
        cls.other_location = cls.env["stock.location"].create(
            {
                "name": "Test Other",
                "usage": "internal",
                "location_id": cls.warehouse.view_location_id.id,
            }
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Product A", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.stock_location, 100
        )

    def _make_chained_transfers(self, qty, location_mid=None):
        """Send qty from stock to a location, chained to a receipt from it.

        The delivery is packed in a box on a pallet, as a WMS confirmation
        does, and validated.
        """
        location_mid = location_mid or self.transit_location
        delivery = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_id": self.stock_location.id,
                "location_dest_id": location_mid.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "location_id": self.stock_location.id,
                            "location_dest_id": location_mid.id,
                        }
                    )
                ],
            }
        )
        receipt = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "location_id": location_mid.id,
                "location_dest_id": self.stock_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "location_id": location_mid.id,
                            "location_dest_id": self.stock_location.id,
                            "move_orig_ids": [Command.link(delivery.move_ids.id)],
                        }
                    )
                ],
            }
        )
        delivery.action_confirm()
        delivery.action_assign()
        receipt.action_confirm()
        box = delivery.move_line_ids._put_in_pack(package_name="BOX-1")
        delivery.move_line_ids.action_put_in_pack(package_name="PALLET-1")
        delivery.button_validate()
        return box, receipt

    def test_unpack_at_reception_default(self):
        """A location does not unpack at reception by default."""
        self.assertFalse(self.other_location.unpack_at_reception)

    def test_receipt_takes_content_out_of_package(self):
        """A receipt from a location to unpack at reception takes the content
        out of the package, which stays in that location.

        Scenario:
            1. A transfer of 50 A in a box on a pallet to the transit location
               is validated, chained to a receipt from it.
        Expected:
            - The 50 A stay in the box in the transit location.
            - The receipt reserves them from the box, without destination
              package.
        """
        box, receipt = self._make_chained_transfers(50)
        self.assertEqual(box.location_id, self.transit_location)
        self.assertEqual(receipt.state, "assigned")
        self.assertRecordValues(
            receipt.move_line_ids,
            [
                {
                    "quantity": 50,
                    "package_id": box.id,
                    "result_package_id": False,
                    "is_entire_pack": False,
                }
            ],
        )

    def test_partial_receipt(self):
        """A receipt from a location to unpack at reception can be received
        partially, and so can its backorder.

        Scenario:
            1. A receipt of 50 A from the transit location, chained to a
               packed transfer, is received for 30 A with a backorder.
        Expected:
            - The receipt is done: 30 A in stock without a package, 20 A left
              in the box in the transit location.
            - The backorder reserves the 20 A from the box, without
              destination package.
        """
        box, receipt = self._make_chained_transfers(50)
        # Create the backorder without the confirmation wizard, whatever the
        # receipt type is set to.
        receipt.picking_type_id.create_backorder = "always"
        receipt.move_ids.quantity = 30
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertRecordValues(
            receipt.move_line_ids, [{"quantity": 30, "result_package_id": False}]
        )
        self.assertEqual(box.quant_ids.quantity, 20)
        self.assertRecordValues(
            receipt.backorder_ids.move_line_ids,
            [{"quantity": 20, "package_id": box.id, "result_package_id": False}],
        )

    def test_receipt_from_other_location(self):
        """A receipt from a location not to unpack at reception moves the
        package as a whole."""
        box, receipt = self._make_chained_transfers(50, self.other_location)
        self.assertRecordValues(
            receipt.move_line_ids,
            [{"package_id": box.id, "result_package_id": box.id}],
        )

    def test_receipt_add_package(self):
        """A package added as a whole to a receipt from a location to unpack
        at reception is moved as a whole."""
        box, receipt = self._make_chained_transfers(50)
        receipt.action_add_entire_packs(box.ids)
        self.assertRecordValues(
            receipt.move_line_ids,
            [
                {
                    "package_id": box.id,
                    "result_package_id": box.id,
                    "is_entire_pack": True,
                }
            ],
        )

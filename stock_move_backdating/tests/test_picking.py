# Copyright 2015-2016 Agile Business Group (<http://www.agilebg.com>)
# Copyright 2018 Alex Comba - Agile Business Group
# Copyright 2023 Simone Rubino - TAKOBI
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import TestCommon


@tagged("post_install", "-at_install")
class TestPicking(TestCommon):
    def test_date_backdating_yesterday(self):
        date_backdating = self._get_datetime_backdating(1)
        self._transfer_picking_with_dates(date_backdating)

    def test_date_backdating_last_month(self):
        date_backdating = self._get_datetime_backdating(31)
        self._transfer_picking_with_dates(date_backdating)

    def test_date_backdating_future_wizard(self):
        date_backdating = self._get_datetime_backdating(-1)
        with self.assertRaises(ValidationError):
            self._transfer_picking_with_dates(date_backdating)

    def test_date_backdating_future(self):
        date_backdating_1 = self._get_datetime_backdating(-1)
        date_backdating_2 = self._get_datetime_backdating(-2)
        with self.assertRaises(UserError):
            self._transfer_picking_with_dates(date_backdating_1, date_backdating_2)

    def test_different_dates_backdating(self):
        date_backdating_1 = self._get_datetime_backdating(1)
        date_backdating_2 = self._get_datetime_backdating(2)
        self._transfer_picking_with_dates(date_backdating_1, date_backdating_2)

    def test_receipt_backdating_quant_in_date(self):
        """A backdated receipt puts the products in stock at that date."""
        product = self.product_fifo_auto
        receipt = self._create_picking({product: 5}, self.picking_type_in)
        receipt.action_confirm()
        date_backdating = self._get_datetime_backdating(10)
        self._transfer_picking_with_dates(date_backdating, picking=receipt)
        quant = self.env["stock.quant"]._gather(product, receipt.location_dest_id)
        # 1 unit was already there (see setUp)
        self.assertEqual(quant.quantity, 6)
        self.assertEqual(quant.in_date, date_backdating)

    def test_backdating_valuation(self):
        """The valuation of a backdated move is computed at its actual date."""
        product = self.product_avco_auto
        # 2 units at 10 were received two months ago (see setUp),
        # 2 units at 40 are received now: the average cost is now 25
        self._make_in_move(product, 2, unit_cost=40)
        self.assertEqual(product.standard_price, 25)
        # Before the second receipt, the average cost was 10
        picking = self._create_picking({product: 1})
        picking.action_confirm()
        picking.action_assign()
        date_backdating = self._get_datetime_backdating(31)
        self._transfer_picking_with_dates(date_backdating, picking=picking)
        self.assertEqual(abs(picking.move_ids.value), 10)

    def test_inventory_backdating(self):
        """An inventory adjustment is backdated, with its journal entry."""
        self._use_inventory_location_accounting()
        product = self.product_fifo_auto
        quant = self.env["stock.quant"]._gather(product, self.stock_location)
        date_backdating = self._get_datetime_backdating(5)
        quant.with_context(inventory_mode=True).write(
            {
                "inventory_quantity": quant.quantity + 3,
                "date_backdating": date_backdating,
            }
        )
        quant.action_apply_inventory()
        move = self.env["stock.move"].search(
            [("product_id", "=", product.id), ("is_inventory", "=", True)]
        )
        self.assertEqual(move.date, date_backdating)
        self.assertEqual(move.move_line_ids.date, date_backdating)
        self.assertTrue(move.account_move_id)
        self.assertEqual(move.account_move_id.date, date_backdating.date())
        self.assertFalse(quant.date_backdating)

    def test_inventory_future_date(self):
        quant = self.env["stock.quant"]._gather(
            self.product_fifo_auto, self.stock_location
        )
        quant.date_backdating = self._get_datetime_backdating(-1)
        with self.assertRaises(UserError):
            quant.onchange_date_backdating()

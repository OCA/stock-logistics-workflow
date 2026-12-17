# Copyright 2015-2016 Agile Business Group (<http://www.agilebg.com>)
# Copyright 2018 Alex Comba - Agile Business Group
# Copyright 2023 Simone Rubino - TAKOBI
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import timedelta
from itertools import zip_longest

from odoo import fields
from odoo.tests import Form

from odoo.addons.stock_account.tests.common import TestStockValuationCommon


class TestCommon(TestStockValuationCommon):
    _test_user_groups = None

    def setUp(self):
        super().setUp()
        self.products = self.product_fifo_auto | self.product_avco_auto
        # Map each product to how much will be moved
        products_move_mapping = {
            self.products[0]: 1,
            self.products[1]: 2,
        }
        # Receive enough stock for the products to be moved, two months ago
        for product, quantity in products_move_mapping.items():
            in_move = self._make_in_move(product, quantity, unit_cost=10)
            in_move.date = self._get_datetime_backdating(60)

        picking = self._create_picking(products_move_mapping)
        picking.action_confirm()
        picking.action_assign()
        self.picking = picking

    def _get_datetime_backdating(self, timedelta_days):
        now = fields.Datetime.now()
        date_backdating = now - timedelta(days=timedelta_days)
        return date_backdating

    def _create_picking(self, products_qty_dict, picking_type=None):
        """Create a picking moving products as described in `products_qty_dict`.

        :param products_qty_dict: dictionary mapping
            a product to the quantity to be moved.
        """
        picking_form = Form(self.env["stock.picking"])
        picking_form.picking_type_id = picking_type or self.picking_type_out
        for product, quantity in products_qty_dict.items():
            with picking_form.move_ids.new() as move:
                move.product_id = product
                move.product_uom_qty = quantity
        picking = picking_form.save()
        return picking

    def _check_picking_date(self, picking, datetime_backdating_list):
        self.assertEqual(picking.date_done, datetime_backdating_list[0])

        picking_back_date = picking.date_backdating
        if len(datetime_backdating_list) == 1:
            datetime_backdating = datetime_backdating_list[0]
            self.assertEqual(datetime_backdating, picking_back_date)
        else:
            self.assertFalse(picking_back_date)

    def _create_wizard(self, date_backdating, picking):
        """Assign `date_backdating` to all the move lines of `picking`."""
        wiz_model = self.env["fill.date.backdating"].with_context(
            active_model=picking._name,
            active_id=picking.id,
        )
        wiz_form = Form(wiz_model)
        wiz_form.date_backdating = date_backdating
        wiz = wiz_form.save()
        return wiz.fill_date_backdating()

    def _check_stock_moves(self, stock_moves, date_backdating):
        """The moves and their operations are done at `date_backdating`."""
        self.assertEqual(
            len(stock_moves.move_line_ids),
            len(stock_moves),
            "Every move should be assigned (create a move line)",
        )
        for stock_move in stock_moves:
            self.assertEqual(stock_move.state, "done")
            self.assertEqual(stock_move.date, date_backdating)
            self.assertEqual(stock_move.move_line_ids.date, date_backdating)

    def _transfer_picking_with_dates(self, *datetime_backdating_list, picking=None):
        """
        Insert `datetime_backdating_list` in the stock move lines
        and process the picking (self.picking by default).

        If there are fewer dates than moves, the last date is repeated.
        """
        picking = picking or self.picking
        stock_moves = picking.move_ids

        # Set all the requested quantities as done
        for stock_move in stock_moves:
            stock_move.quantity = stock_move.product_uom_qty

        if len(datetime_backdating_list) == 1:
            # Assign the same date to all the move lines using the wizard
            date_backdating = datetime_backdating_list[0]
            self._create_wizard(date_backdating, picking)
        else:
            stock_move_lines_dates_zip = zip_longest(
                picking.move_line_ids,
                datetime_backdating_list,
                fillvalue=datetime_backdating_list[-1],
            )
            for stock_move_line, datetime_backdating in stock_move_lines_dates_zip:
                stock_move_line.date_backdating = datetime_backdating

        picking.button_validate()
        self.assertEqual(picking.state, "done")
        # The moves of a picking are processed together:
        # the first Actual Movement Date applies to all of them
        self._check_stock_moves(stock_moves, datetime_backdating_list[0])
        self._check_picking_date(picking, datetime_backdating_list)

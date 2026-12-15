# Copyright 2018 Tecnativa - Sergio Teruel
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.base.tests.common import DISABLED_MAIL_CONTEXT


@tagged("post_install", "-at_install")
class TestStockPickingScrapQuick(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, **DISABLED_MAIL_CONTEXT))
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.picking_type_out = cls.warehouse.out_type_id
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.scrap_location_id = cls.env["stock.location"].create(
            {
                "name": "Scrap location for test",
                "usage": "inventory",
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Partner - test"})
        cls.product = cls.env["product.product"].create(
            {"name": "test", "type": "consu", "is_storable": True}
        )
        cls.quant = cls.env["stock.quant"].create(
            {
                "product_id": cls.product.id,
                "location_id": cls.picking_type_out.default_location_src_id.id,
                "quantity": 50.0,
            }
        )
        cls.picking = cls.env["stock.picking"].create(
            {
                "partner_id": cls.partner.id,
                "picking_type_id": cls.picking_type_out.id,
                "location_id": cls.picking_type_out.default_location_src_id.id,
                "location_dest_id": cls.customer_location.id,
            }
        )
        cls.move = cls.env["stock.move"].create(
            {
                "product_id": cls.product.id,
                "picking_id": cls.picking.id,
                "picking_type_id": cls.picking_type_out.id,
                "product_uom_qty": 2.0,
                "product_uom": cls.product.uom_id.id,
                "location_id": cls.picking_type_out.default_location_src_id.id,
                "location_dest_id": cls.customer_location.id,
                "procure_method": "make_to_stock",
            }
        )

    def _create_scrap_wizard(self):
        return (
            self.env["wiz.stock.picking.scrap"]
            .with_context(active_id=self.picking.id)
            .create({"scrap_location_id": self.scrap_location_id.id})
        )

    def test_default_scrap_location(self):
        self.picking.action_assign()
        self.picking.move_line_ids.quantity = 2.0
        self.picking.button_validate()
        wiz = (
            self.env["wiz.stock.picking.scrap"]
            .with_context(active_id=self.picking.id)
            .create({})
        )
        default = (
            self.env["stock.scrap"]
            .new({"company_id": self.picking.company_id.id})
            .scrap_location_id
        )
        self.assertTrue(default)
        self.assertEqual(wiz.scrap_location_id, default)

    def test_scrap_load_view(self):
        self.picking.action_assign()
        self.picking.move_line_ids.quantity = 2.0
        self.picking.button_validate()
        wiz = self._create_scrap_wizard()
        self.assertEqual(len(wiz.line_ids), 1)

    def test_scrap_picking_not_done(self):
        self.picking.action_assign()
        self.picking.move_line_ids.quantity = 2.0
        with self.assertRaises(UserError):
            self._create_scrap_wizard()

    def test_scrap_more_qty_that_done(self):
        self.picking.action_assign()
        self.picking.move_line_ids.quantity = 2.0
        self.picking.button_validate()
        wiz = self._create_scrap_wizard()
        wiz.line_ids.quantity = 10.0
        with self.assertRaises(UserError):
            wiz.create_scrap()

    def test_do_scrap(self):
        self.picking.action_assign()
        self.picking.move_line_ids.quantity = 2.0
        self.picking.button_validate()
        wiz = self._create_scrap_wizard()
        scraps = wiz.create_scrap()
        self.assertEqual(len(scraps), 1)
        self.assertEqual(scraps.state, "done")
        self.assertEqual(scraps.scrap_qty, 2.0)
        self.assertEqual(scraps.location_id, self.customer_location)
        self.assertEqual(scraps.scrap_location_id, self.scrap_location_id)

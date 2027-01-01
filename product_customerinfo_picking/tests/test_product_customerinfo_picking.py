# Copyright 2023 ForgeFlow <http://www.forgeflow.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from lxml import html

from odoo import Command, fields
from odoo.tests.common import TransactionCase


class TestProductCustomerinfoPicking(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.src_location = cls.env.ref("stock.stock_location_stock")
        cls.dest_location = cls.env.ref("stock.stock_location_customers")
        cls.computer_SC234 = cls.env.ref("product.product_product_3")
        cls.agrolait = cls.env.ref("base.res_partner_2")
        cls.gemini = cls.env.ref("base.res_partner_3")
        cls.computer_SC234.write(
            {
                "customer_ids": [
                    (
                        0,
                        0,
                        {
                            "partner_id": cls.agrolait.id,
                            "product_code": "test_agrolait",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "partner_id": cls.gemini.id,
                            "product_code": "test_gemini",
                        },
                    ),
                ],
            }
        )

    @classmethod
    def _create_delivery_picking(cls, partner, product=None, **kwargs):
        product = product or cls.computer_SC234
        delivery_picking = cls.env["stock.picking"].new(
            {
                "partner_id": partner.id,
                "picking_type_id": cls.env.ref("stock.picking_type_out").id,
            }
        )
        delivery_picking._onchange_picking_type()
        vals = {
            "partner_id": delivery_picking.partner_id.id,
            "picking_type_id": delivery_picking.picking_type_id.id,
            "location_id": cls.src_location.id,
            "location_dest_id": cls.dest_location.id,
            "move_ids": [
                (
                    0,
                    0,
                    {
                        "name": product.partner_ref,
                        "product_id": product.id,
                        "product_uom": product.uom_id.id,
                        "product_uom_qty": 1.0,
                        "location_id": cls.src_location.id,
                        "location_dest_id": cls.dest_location.id,
                    },
                )
            ],
        }
        vals.update(kwargs)
        return cls.env["stock.picking"].create(vals)

    def test_product_customerinfo_picking(self):
        delivery_picking = self._create_delivery_picking(self.agrolait)
        move = fields.first(delivery_picking.move_ids)
        self.assertEqual(move.product_customer_code, "test_agrolait")

    def test_product_customerinfo_two_costumers(self):
        delivery_picking = self._create_delivery_picking(self.gemini)
        move = fields.first(delivery_picking.move_ids)
        self.assertEqual(move.product_customer_code, "test_gemini")

    def test_product_customerinfo_variant_precedence(self):
        self.env["product.customerinfo"].create(
            {
                "partner_id": self.agrolait.id,
                "product_tmpl_id": self.computer_SC234.product_tmpl_id.id,
                "product_id": self.computer_SC234.id,
                "product_code": "test_agrolait_variant",
                "product_name": "Variant name for agrolait",
            }
        )
        delivery_picking = self._create_delivery_picking(self.agrolait)
        move = fields.first(delivery_picking.move_ids)
        self.assertEqual(move.product_customer_code, "test_agrolait_variant")
        self.assertEqual(move.product_customer_name, "Variant name for agrolait")

    def test_product_customerinfo_no_partner(self):
        delivery_picking = self._create_delivery_picking(
            self.agrolait, partner_id=False
        )
        move = fields.first(delivery_picking.move_ids)
        self.assertFalse(move.product_customer_code)

    def test_report_product_display_name(self):
        delivery_picking = self._create_delivery_picking(self.agrolait)
        move = fields.first(delivery_picking.move_ids)
        self.assertEqual(
            move._get_report_product_display_name(),
            f"[test_agrolait] {self.computer_SC234.name}",
        )
        no_partner_picking = self._create_delivery_picking(
            self.agrolait, partner_id=False
        )
        no_partner_move = fields.first(no_partner_picking.move_ids)
        self.assertEqual(
            no_partner_move._get_report_product_display_name(),
            self.computer_SC234.display_name,
        )

    def test_delivery_slip_customer_code(self):
        delivery_picking = self._create_delivery_picking(self.agrolait)
        delivery_picking.action_confirm()
        report = self.env["ir.actions.report"]._render_qweb_html(
            "stock.report_deliveryslip", delivery_picking.ids
        )[0]
        self.assertIn("[test_agrolait]", report.decode())
        self.assertNotIn(self.computer_SC234.default_code, report.decode())

    def test_delivery_slip_customer_code_done(self):
        delivery_picking = self._create_delivery_picking(self.agrolait)
        delivery_picking.action_confirm()
        self.env["stock.quant"]._update_available_quantity(
            self.computer_SC234, self.src_location, 1.0
        )
        delivery_picking.action_assign()
        for move in delivery_picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        delivery_picking._action_done()
        self.assertEqual(delivery_picking.state, "done")
        report = self.env["ir.actions.report"]._render_qweb_html(
            "stock.report_deliveryslip", delivery_picking.ids
        )[0]
        self.assertIn("[test_agrolait]", report.decode())
        self.assertNotIn(self.computer_SC234.default_code, report.decode())

    def _report_product_labels(self, picking, table="stock_move_table"):
        report, _ = self.env["ir.actions.report"]._render_qweb_html(
            "stock.report_deliveryslip", picking.ids
        )
        return [
            label.text_content().strip()
            for label in html.fromstring(report).xpath(
                f"//table[@name='{table}']/tbody/tr/td[1]/span[1]"
            )
        ]

    def test_delivery_slip_customer_name_is_opt_in(self):
        customerinfo = self.computer_SC234.customer_ids.filtered(
            lambda info: info.partner_id == self.agrolait
        )
        customerinfo.product_name = "Customer Widget"
        picking = self._create_delivery_picking(self.agrolait)
        picking.action_confirm()
        catalog_name = self.computer_SC234.with_context(
            display_default_code=False
        ).display_name

        self.assertFalse(picking.company_id.use_customer_product_name_on_delivery_slip)
        self.assertEqual(
            self._report_product_labels(picking), [f"[test_agrolait] {catalog_name}"]
        )

        settings = self.env["res.config.settings"].create(
            {
                "company_id": picking.company_id.id,
                "use_customer_product_name_on_delivery_slip": True,
            }
        )
        self.assertTrue(settings.company_id.use_customer_product_name_on_delivery_slip)
        self.assertEqual(
            self._report_product_labels(picking), ["[test_agrolait] Customer Widget"]
        )

    def test_delivery_slip_customer_name_falls_back_to_catalog(self):
        picking = self._create_delivery_picking(self.agrolait)
        unmatched = self._create_delivery_picking(self.agrolait, partner_id=False)
        picking.company_id.use_customer_product_name_on_delivery_slip = True
        (picking | unmatched).action_confirm()
        catalog_name = self.computer_SC234.with_context(
            display_default_code=False
        ).display_name

        self.assertEqual(
            self._report_product_labels(picking), [f"[test_agrolait] {catalog_name}"]
        )
        self.assertEqual(
            self._report_product_labels(unmatched), [self.computer_SC234.display_name]
        )

    def _complete_one_unit(self, picking, lot=None):
        picking.action_confirm()
        self.env["stock.quant"]._update_available_quantity(
            picking.move_ids.product_id, self.src_location, 1.0, lot_id=lot
        )
        picking.action_assign()
        picking.move_ids.picked = True
        picking._action_done()
        self.assertEqual(picking.state, "done")

    def test_delivery_slip_done_customer_name_without_code(self):
        customerinfo = self.computer_SC234.customer_ids.filtered(
            lambda info: info.partner_id == self.agrolait
        )
        customerinfo.write({"product_code": False, "product_name": "Customer Widget"})
        picking = self._create_delivery_picking(self.agrolait)
        picking.company_id.use_customer_product_name_on_delivery_slip = True
        self._complete_one_unit(picking)

        self.assertEqual(
            self._report_product_labels(picking, "stock_move_line_table"),
            ["Customer Widget"],
        )

    def test_delivery_slip_customer_name_on_lot_and_backorder(self):
        product = self.env["product.product"].create(
            {"name": "Catalog Lot Widget", "is_storable": True, "tracking": "lot"}
        )
        self.env["product.customerinfo"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "partner_id": self.agrolait.id,
                "product_code": "C-L",
                "product_name": "Customer Lot Widget",
            }
        )
        picking = self._create_delivery_picking(self.agrolait, product=product)
        picking.move_ids.product_uom_qty = 2.0
        picking.company_id.use_customer_product_name_on_delivery_slip = True
        lot = self.env["stock.lot"].create(
            {"name": "LOT-2364", "product_id": product.id}
        )
        self.env.user.groups_id = [
            Command.link(self.env.ref("stock.group_lot_on_delivery_slip").id)
        ]
        self._complete_one_unit(picking, lot=lot)

        self.assertEqual(picking.move_line_ids.lot_id, lot)
        self.assertEqual(len(picking.backorder_ids), 1)
        for table in ("stock_move_line_table", "stock_backorder_table"):
            with self.subTest(table=table):
                self.assertEqual(
                    self._report_product_labels(picking, table),
                    ["[C-L] Customer Lot Widget"],
                )

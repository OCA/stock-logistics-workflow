# Copyright 2018 Tecnativa - Carlos Dauden
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, new_test_user
from odoo.tests.common import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestBatchPicking(BaseCommon):
    @classmethod
    def _create_product(cls, name, product_type="consu"):
        return cls.env["product.product"].create({"name": name, "type": product_type})

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stock_location = cls.env.ref("stock.stock_location_stock")
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.picking_type_out = cls.env.ref("stock.picking_type_out")
        cls.batch_model = cls.env["stock.picking.batch"]
        # Delete (in transaction) all batches for simplify tests.
        cls.batch_model.search([("state", "=", "draft")]).unlink()
        cls.picking_model = cls.env["stock.picking"]
        cls.product6 = cls._create_product("product_product_6")
        cls.product7 = cls._create_product("product_product_7")
        cls.product8 = cls._create_product("product_product_8", "product")
        cls.product9 = cls._create_product("product_product_9")
        cls.product10 = cls._create_product("product_product_10")
        cls.product11 = cls._create_product("product_product_11")
        cls.picking = cls.create_simple_picking(cls.product6.ids + cls.product7.ids)
        cls.picking.action_confirm()
        cls.picking2 = cls.create_simple_picking((cls.product9 + cls.product10).ids)
        cls.picking2.action_confirm()
        cls.batch = cls.batch_model.create(
            {
                "user_id": cls.env.uid,
                "use_oca_batch_validation": True,
                "picking_ids": [
                    Command.link(cls.picking.id),
                    Command.link(cls.picking2.id),
                ],
            }
        )
        cls.stock_user = new_test_user(
            cls.env, "test_stock_user", groups="stock.group_stock_user"
        )

    @classmethod
    def create_simple_picking(cls, product_ids, batch_id=False):
        # The 'planned' context key ensures that the picking
        # will be created in the 'draft' state (no autoconfirm)
        return cls.picking_model.with_context(planned=True).create(
            {
                "picking_type_id": cls.picking_type_out.id,
                "location_id": cls.stock_location.id,
                "location_dest_id": cls.customer_location.id,
                "batch_id": batch_id,
                "move_ids": [
                    Command.create(
                        {
                            "name": "Test move",
                            "product_id": product_id,
                            "product_uom_qty": 10,
                            "location_id": cls.stock_location.id,
                            "location_dest_id": cls.customer_location.id,
                        },
                    )
                    for product_id in product_ids
                ],
            }
        )

    def test_print_picking(self):
        batch = self.batch_model.create({})
        with self.assertRaises(UserError):
            batch.action_print_picking()

        self.assertEqual("draft", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        result = self.batch.action_print_picking()
        if (
            result.get("xml_id", False)
            and result["xml_id"] == "web.action_base_document_layout_configurator"
        ):
            result = result.get("context", {}).get("report_action", {})
        self.assertEqual(result.get("type"), "ir.actions.report")
        report_name = result.get("report_name")
        self.assertEqual(
            result.get("report_name"),
            "stock.report_deliveryslip",
        )
        report_pdf = self.env["ir.actions.report"]._render(
            report_name, self.batch.picking_ids.ids
        )
        self.assertGreaterEqual(len(report_pdf[0]), 1)
        report_name = "stock_picking_batch_extended.report_batch_picking"
        report_pdf = self.env["ir.actions.report"]._render_qweb_html(
            report_name, self.batch.ids
        )
        self.assertGreaterEqual(len(report_pdf[0]), 1)

    def test_assign__no_picking(self):
        batch = self.batch_model.create({})
        with self.assertRaises(UserError):
            batch.action_assign()

        # Even with multiple batches
        batches = batch | self.batch_model.create({})
        with self.assertRaises(UserError):
            for batch in batches:
                batch.action_assign()

    def test_assign(self):
        self.assertEqual("draft", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("assigned", self.picking2.state)
        self.assertEqual(4, len(self.batch.move_line_ids))
        self.assertEqual(4, len(self.batch.move_ids))

    def test_assign_with_cancel(self):
        self.picking2.action_cancel()
        self.assertEqual("draft", self.batch.state)
        self.assertEqual(1, self.batch.picking_count)
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("cancel", self.picking2.state)

        tree = self.batch.action_view_stock_picking()
        self.assertEqual(tree["xml_id"], "stock.action_picking_tree_all")
        self.assertTrue(self.picking.id in tree["domain"][0][2])

        self.batch.action_assign()

        self.assertEqual("draft", self.batch.state)
        self.assertEqual(1, self.batch.picking_count)
        self.assertEqual("cancel", self.picking2.state)

    def test_cancel(self):
        self.assertEqual("draft", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("assigned", self.picking2.state)
        self.batch.action_cancel()

        self.assertEqual("cancel", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        self.assertEqual("cancel", self.picking.state)
        self.assertEqual("cancel", self.picking2.state)

    def test_cancel_not_use_oca_batch_validation(self):
        self.env.company.use_oca_batch_validation = False
        self.assertEqual("draft", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("assigned", self.picking2.state)
        self.batch.action_cancel()

        self.assertEqual("cancel", self.batch.state)
        self.assertEqual(2, self.batch.picking_count)
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("assigned", self.picking2.state)

    def test_cancel__no_pickings(self):
        batch = self.batch_model.create({})
        self.assertEqual("draft", batch.state)
        self.assertEqual(2, self.batch.picking_count)
        batch.action_cancel()
        self.assertEqual("cancel", batch.state)
        self.assertEqual(2, self.batch.picking_count)

    def test_stock_picking_copy(self):
        picking = self.batch.picking_ids[0]
        self.assertEqual(self.batch, picking.batch_id)
        copy = picking.copy()
        self.assertFalse(copy.batch_id)

    def test_create_wizard(self):
        wizard = self.env["stock.picking.to.batch"].create(
            {"name": "Unittest wizard", "mode": "new"}
        )

        # Pickings already in batch.
        with self.assertRaises(UserError):
            wizard.with_context(active_ids=[self.picking.id]).action_create_batch()

        # Creating and selecting (too) another picking
        picking3 = self.create_simple_picking(self.product8.ids)
        picking3.action_confirm()

        self.assertEqual(
            0, self.batch_model.search_count([("name", "=", "Unittest wizard")])
        )

        wizard.with_context(
            active_ids=[self.picking.id, picking3.id]
        ).action_create_batch()

        batch = self.batch_model.search([("name", "=", "Unittest wizard")])
        self.assertEqual(1, len(batch))

        # Only picking3 because self.picking is already in another batch.
        self.assertEqual(picking3, batch.picking_ids)
        self.assertEqual(batch, picking3.batch_id)

    def test_wizard_user_id(self):
        wh_main = self.browse_ref("stock.warehouse0")

        wizard_model = self.env["stock.picking.to.batch"]
        wizard = wizard_model.create({"name": "Unittest wizard", "mode": "new"})
        self.assertFalse(wizard.user_id)

        wh_main.default_user_id = self.env.user

        wizard = wizard_model.create({"name": "Unittest wizard"})
        self.assertEqual(self.env.user, wizard.user_id)

        other_wh = self.env["stock.warehouse"].create(
            {"name": "Unittest other warehouse", "code": "UWH"}
        )

        wizard = wizard_model.with_context(warehouse_id=other_wh.id).create(
            {"name": "Unittest wizard"}
        )
        self.assertFalse(wizard.user_id)

        user2 = self.env["res.users"].create(
            {"name": "Unittest user", "login": "unittest_user"}
        )
        other_wh.default_user_id = user2
        wizard = wizard_model.with_context(warehouse_id=other_wh.id).create(
            {"name": "Unittest wizard"}
        )
        self.assertEqual(user2, wizard.user_id)

    def test_backorder(self):
        # Change move lines quantities for product 6 and 7
        for move in self.batch.move_ids:
            if move.product_id == self.product6:
                move.product_uom_qty = 5
            elif move.product_id == self.product7:
                move.product_uom_qty = 2
        self.batch.action_assign()
        # Mark product 6 and 10 as partially processed and 7 and 9 as fully processed.
        for operation in self.batch.move_line_ids:
            # stock_move_line.quantity
            if operation.product_id == self.product6:
                operation.quantity = 3
            elif operation.product_id == self.product7:
                operation.quantity = 2
            elif operation.product_id == self.product9:
                operation.quantity = 10
            elif operation.product_id == self.product10:
                operation.quantity = 9
        # confirm transfer action creation
        self.batch.action_assign()
        context = self.batch.action_done().get("context")
        # confirm transfer action creation
        Form(
            self.env["stock.backorder.confirmation"].with_context(**context)
        ).save().process()
        self.assertEqual("done", self.picking.state)
        self.assertEqual("done", self.picking2.state)
        # A backorder has been created for product with
        # 5 - 3 = 2 qty to process.
        backorder = self.picking_model.search([("backorder_id", "=", self.picking.id)])
        self.assertEqual(1, len(backorder))
        self.assertEqual("assigned", backorder.state)
        self.assertEqual(1, len(backorder.move_ids))
        self.assertEqual(self.product6, backorder.move_ids[0].product_id)
        self.assertEqual(2, backorder.move_ids[0].product_uom_qty)
        self.assertEqual(1, len(backorder.move_line_ids))
        self.assertEqual(2, backorder.move_line_ids[0].quantity)
        backorder2 = self.picking_model.search(
            [("backorder_id", "=", self.picking2.id)]
        )
        self.assertEqual(1, len(backorder2))
        self.assertEqual("assigned", backorder2.state)
        self.assertEqual(1, len(backorder2.move_ids))
        self.assertEqual(self.product10, backorder2.move_ids.product_id)
        self.assertEqual(1, backorder2.move_ids.product_uom_qty)
        self.assertEqual(1, len(backorder2.move_line_ids))
        self.assertEqual(1, backorder2.move_line_ids.quantity)

    def test_assign_draft_pick(self):
        self.picking3 = self.create_simple_picking(
            self.product11.ids, batch_id=self.batch.id
        )
        self.assertEqual("draft", self.picking3.state)
        self.batch.action_assign()
        self.assertEqual(self.picking.state, "assigned", "Picking 1 should be ready")
        self.assertEqual(self.picking2.state, "assigned", "Picking 2 should be ready")
        self.assertEqual(self.picking3.state, "assigned", "Picking 3 should be ready")
        self.picking.move_ids.write({"quantity": 5, "picked": True})
        self.picking2.move_ids.write({"quantity": 10, "picked": True})
        self.picking3.move_ids.write({"quantity": 5, "picked": True})
        # There should be a wizard asking to process picking without quantity done
        back_order_wizard_dict = self.batch.action_done()
        self.assertTrue(back_order_wizard_dict)
        back_order_wizard = Form(
            self.env[back_order_wizard_dict["res_model"]].with_context(
                **back_order_wizard_dict["context"]
            )
        ).save()
        self.assertEqual(len(back_order_wizard.pick_ids), 2)
        back_order_wizard.process()
        self.assertEqual("done", self.batch.state)
        self.assertEqual("done", self.picking.state)
        self.assertEqual("done", self.picking2.state)
        self.assertEqual("done", self.picking3.state)

    def test_package(self):
        # only do part of pickings
        # + assign different destinations
        # + try to pack (should get wizard to correct destination)
        self.batch.move_line_ids.quantity = 5
        self.batch.move_line_ids[0].location_dest_id = self.stock_location.id
        self.batch.move_ids.picked = True
        wizard_values = self.batch.action_put_in_pack()
        wizard = self.env[(wizard_values.get("res_model"))].browse(
            wizard_values.get("res_id")
        )
        wizard.location_dest_id = self.customer_location.id
        package = wizard.action_done()

        # a new package is made and done quantities should be in same package
        self.assertTrue(package)
        done_qty_move_lines = self.batch.move_line_ids.filtered(
            lambda ml: ml.quantity == 5
        )
        self.assertEqual(done_qty_move_lines[0].result_package_id.id, package.id)
        self.assertEqual(done_qty_move_lines[1].result_package_id.id, package.id)

        # confirm w/ backorder
        back_order_wizard_dict = self.batch.action_done()
        self.assertTrue(back_order_wizard_dict)
        back_order_wizard = Form(
            self.env[back_order_wizard_dict["res_model"]].with_context(
                **back_order_wizard_dict["context"]
            )
        ).save()
        self.assertEqual(len(back_order_wizard.pick_ids), 2)
        back_order_wizard.process()

        self.assertEqual("done", self.batch.state)
        self.assertEqual("done", self.picking.state)
        self.assertEqual("done", self.picking2.state)

    def test_remove_undone(self):
        self.picking2.action_cancel()
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("cancel", self.picking2.state)
        self.assertEqual("draft", self.batch.state)

        self.batch.remove_undone_pickings()

        self.assertEqual("draft", self.batch.state)
        self.assertEqual(0, len(self.batch.picking_ids))

    def test_partial_done(self):
        # If user filled some quantity manually in operations tab,
        # we want only these qties to be processed.
        # So picking with no qties processed are release and backorder are
        # created for picking partially processed.
        self.batch.action_assign()
        self.assertEqual("assigned", self.picking.state)
        self.assertEqual("assigned", self.picking2.state)
        self.picking.move_line_ids[0].write({"quantity": 10, "picked": True})
        self.picking2.move_line_ids[0].write({"quantity": 5, "picked": True})
        self.picking2.move_line_ids[1].write({"quantity": 10, "picked": True})
        # confirm w/ backorder
        back_order_wizard_dict = self.batch.action_done()
        self.assertTrue(back_order_wizard_dict)
        back_order_wizard = Form(
            self.env[back_order_wizard_dict["res_model"]].with_context(
                **back_order_wizard_dict["context"]
            )
        ).save()
        self.assertEqual(len(back_order_wizard.pick_ids), 2)
        back_order_wizard.process()
        self.batch.remove_undone_pickings()
        self.assertEqual(len(self.batch.picking_ids), 2)
        self.assertEqual("done", self.picking.state)
        # Second picking is filled and his state is done too
        self.assertEqual("done", self.picking2.state)
        self.assertTrue(self.picking2.batch_id)
        picking_backorder = self.picking_model.search(
            [("backorder_id", "=", self.picking.id)]
        )
        self.assertEqual(1, len(picking_backorder.move_ids))

    def test_wizard_batch_grouped_by_field(self):
        Wiz = self.env["stock.picking.to.batch"]
        self.picking.origin = "A"
        self.picking2.origin = "B"
        pickings = self.picking + self.picking2

        wiz = Wiz.with_context(active_ids=pickings.ids).create(
            {"name": "Unittest wizard", "mode": "new"}
        )
        # Read values from config parameters, before first execution there
        # are no values
        self.assertFalse(wiz.batch_by_group)
        self.assertFalse(wiz.group_field_ids)

        # Add fields no to do one batch picking per grouped picking
        # create_date field
        origin_field = self.env.ref("stock.field_stock_picking__origin")
        wiz.batch_by_group = True
        wiz.group_field_ids = [(0, 0, {"sequence": 1, "field_id": origin_field.id})]
        # Raise error if any picking already is in other batch picking
        with self.assertRaises(UserError):
            wiz.action_create_batch()

        # Two picking has distinct origin so two batch pickings must be created
        pickings.write({"batch_id": False})
        res = wiz.action_create_batch()
        self.assertTrue(res["domain"])

        # Two picking has same origin so only one batch picking must be created
        pickings.write({"batch_id": False})
        self.picking2.origin = "A"
        res = wiz.action_create_batch()
        self.assertTrue(res["res_id"])

        # Test if group field create_date has been stored into config
        # parameters
        self.assertEqual(origin_field, wiz.load_store_fields())

    def test_split_transfers_from_batch_setting(self):
        self.assertFalse(self.batch.split_transfers_from_batch)
        self.env["res.config.settings"].create(
            {"split_transfers_from_batch": True}
        ).execute()
        self.assertTrue(self.env.company.split_transfers_from_batch)
        self.batch.invalidate_recordset(["split_transfers_from_batch"])
        self.assertTrue(self.batch.split_transfers_from_batch)

    def test_split_picking(self):
        self.batch.action_assign()
        move6 = self.picking.move_ids.filtered(lambda m: m.product_id == self.product6)
        move7 = self.picking.move_ids.filtered(lambda m: m.product_id == self.product7)
        move6.quantity = 4
        move7.quantity = 3
        batch = self.batch.with_user(self.stock_user)
        action = batch.action_split_picking()
        self.assertEqual(action["res_model"], "split.picking.from.batch")
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(self.stock_user)
            .with_context(**action["context"])
        ).save()
        self.assertEqual(wizard.picking_batch_id, self.batch)
        self.assertEqual(wizard.move_ids, self.batch.move_ids)
        wizard.split_pickings()
        self.assertEqual(move6.product_uom_qty, 4)
        self.assertEqual(move7.product_uom_qty, 3)
        backorder = self.picking_model.search([("backorder_id", "=", self.picking.id)])
        self.assertEqual(len(backorder), 1)
        self.assertFalse(backorder.batch_id)
        self.assertEqual(backorder.move_ids.product_id, self.product6 + self.product7)
        backorder_move6 = backorder.move_ids.filtered(
            lambda m: m.product_id == self.product6
        )
        backorder_move7 = backorder.move_ids.filtered(
            lambda m: m.product_id == self.product7
        )
        self.assertEqual(backorder_move6.product_uom_qty, 6)
        self.assertEqual(backorder_move7.product_uom_qty, 7)
        self.assertEqual(self.batch.picking_ids, self.picking + self.picking2)
        self.assertFalse(
            self.picking_model.search([("backorder_id", "=", self.picking2.id)])
        )
        self.assertEqual(self.picking2.move_ids.mapped("product_uom_qty"), [10, 10])

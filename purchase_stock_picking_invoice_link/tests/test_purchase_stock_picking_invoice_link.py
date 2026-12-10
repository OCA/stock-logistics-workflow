# Copyright 2019 Vicent Cubells <pedro.baeza@tecnativa.com>
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html
from odoo import Command, fields
from odoo.tests import Form, common, tagged


@tagged("-at_install", "post_install")
class TestPurchaseSTockPickingInvoiceLink(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.supplier = cls.env["res.partner"].create({"name": "Supplier for Test"})
        cls.product = cls.env["product.product"].create({"name": "Product for Test"})
        po_form = Form(cls.env["purchase.order"])
        po_form.partner_id = cls.supplier
        with po_form.order_line.new() as po_line_form:
            po_line_form.product_id = cls.product
            po_line_form.price_unit = 15.0
        cls.po = po_form.save()

    def test_puchase_stock_picking_invoice_link(self):
        # Purchase order confirm
        self.po.button_confirm()
        # Validate shipment
        picking = self.po.picking_ids[0]
        # Process pickings
        picking.move_line_ids.quantity = 1.0
        picking.button_validate()
        # Create and post invoice
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        invoice.invoice_date = self.po.create_date
        invoice._compute_picking_ids()
        invoice.action_post()
        # Only one invoice line has been created
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        line = invoice.invoice_line_ids
        # Move lines are set in invoice lines
        self.assertEqual(len(line.mapped("move_line_ids").mapped("move_line_ids")), 1)
        self.assertEqual(
            line.mapped("move_line_ids").mapped("move_line_ids"), picking.move_line_ids
        )
        # Invoices are set in pickings
        self.assertEqual(picking.invoice_ids, invoice)

    def test_link_transfer_after_invoice_creation(self):
        self.product.purchase_method = "purchase"
        # Purchase order confirm
        self.po.button_confirm()
        # create and post invoice
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        invoice.invoice_date = self.po.create_date
        invoice.action_post()
        # Validate shipment
        picking = self.po.picking_ids[0]
        # Process pickings
        picking.move_line_ids.quantity = 1.0
        picking.button_validate()
        # Only one invoice line has been created
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        line = invoice.invoice_line_ids
        # Move lines are set in invoice lines
        self.assertEqual(len(line.mapped("move_line_ids").mapped("move_line_ids")), 1)
        self.assertEqual(
            line.mapped("move_line_ids").mapped("move_line_ids"), picking.move_line_ids
        )
        self.assertEqual(len(invoice.picking_ids), 1)
        # Invoices are set in pickings
        self.assertEqual(picking.invoice_ids, invoice)

    def test_invoice_refund_invoice(self):
        """Check that the invoice created after a refund is linked to the stock
        picking.
        """
        self.po.button_confirm()
        # Validate shipment
        picking = self.po.picking_ids[0]
        # Process pickings
        picking.move_line_ids.quantity = 1.0
        picking.button_validate()
        # Create invoice
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        invoice.invoice_date = self.po.create_date
        invoice.action_post()
        # Refund invoice
        wiz_invoice_refund = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create(
                {
                    "reason": "test",
                    "journal_id": invoice.journal_id.id,
                }
            )
        )
        wiz_invoice_refund.refund_moves()
        # Create invoice again
        inv_action = self.po.action_create_invoice()
        new_inv = self.env["account.move"].browse([(inv_action["res_id"])])
        # Assert that new invoice has related picking
        self.assertEqual(new_inv.picking_ids, picking)

    def test_invoice_refund_modify(self):
        """Check that the invoice created when the option "Full refund and new draft
        invoice" is selected, is linked to the picking.
        """
        self.po.button_confirm()
        # Validate shipment
        picking = self.po.picking_ids[0]
        # Process pickings
        picking.move_line_ids.quantity = 1.0
        picking.button_validate()
        # Create invoice
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        invoice.invoice_date = self.po.create_date
        invoice.action_post()
        # Refund invoice
        wiz_invoice_refund = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create(
                {
                    "reason": "test",
                    "journal_id": invoice.journal_id.id,
                }
            )
        )
        invoice_id = wiz_invoice_refund.modify_moves()["res_id"]
        new_inv = self.env["account.move"].browse(invoice_id)
        # Maintain order due to a bug in the ORM that does not populate compute before
        # evaluating the len() function.
        # Bug reported on: https://github.com/odoo/odoo/issues/98981
        self.assertEqual(new_inv.picking_ids, picking)
        self.assertEqual(len(picking.invoice_ids), 3)

    def test_purchase_invoice_backorder_no_linked_policy_receive(self):
        self.product.purchase_method = "receive"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        picking = self.po.picking_ids[0]
        picking.move_line_ids.quantity = 8.0
        action_data = picking.button_validate()
        backorder_wizard = Form(
            self.env["stock.backorder.confirmation"].with_context(
                **action_data["context"]
            )
        ).save()
        backorder_wizard.process()
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        self.assertEqual(invoice.picking_ids, picking)
        self.assertEqual(len(picking.invoice_ids), 1)
        backorder_picking = self.po.picking_ids.filtered(lambda p: p.state != "done")
        backorder_picking.move_line_ids.quantity = 2.0
        backorder_picking.button_validate()
        self.assertFalse(len(backorder_picking.invoice_ids))
        self.assertEqual(invoice.picking_ids, picking)

    def test_purchase_invoice_backorder_linked_policy_purchase(self):
        self.product.purchase_method = "purchase"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        picking = self.po.picking_ids[0]
        picking.move_line_ids.quantity = 8.0
        action_data = picking.button_validate()
        backorder_wizard = Form(
            self.env["stock.backorder.confirmation"].with_context(
                **action_data["context"]
            )
        ).save()
        backorder_wizard.process()
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        self.assertEqual(invoice.picking_ids, picking)
        self.assertEqual(len(picking.invoice_ids), 1)
        backorder_picking = self.po.picking_ids.filtered(lambda p: p.state != "done")
        backorder_picking.move_line_ids.quantity = 2.0
        backorder_picking.button_validate()
        self.assertEqual(invoice.picking_ids, picking + backorder_picking)

    def test_partial_invoice_full_link(self):
        """Check that the partial invoices are linked to the stock
        picking.
        """
        self.product.purchase_method = "purchase"
        self.po.order_line.product_qty = 2.0
        self.po.button_confirm()
        picking = self.po.picking_ids[0]
        picking.move_line_ids.quantity = 2.0
        picking.button_validate()
        # Create invoice
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse([(inv_action["res_id"])])
        inv_form = Form(invoice)
        inv_form.invoice_date = fields.Date.today()
        for i in range(len(inv_form.invoice_line_ids)):
            with inv_form.invoice_line_ids.edit(i) as line_form:
                line_form.quantity = 1
        inv = inv_form.save()
        inv.action_post()
        self.assertEqual(inv.picking_ids, picking)
        inv_action = self.po.action_create_invoice()
        inv2 = self.env["account.move"].browse([(inv_action["res_id"])])
        self.assertEqual(inv2.picking_ids, picking)

    def test_link_transfer_after_cancelled_invoice(self):
        """A transfer is not linked to the cancelled bills of its order."""
        self.product.purchase_method = "purchase"
        self.po.button_confirm()
        inv_action = self.po.action_create_invoice()
        cancelled_invoice = self.env["account.move"].browse(inv_action["res_id"])
        cancelled_invoice.button_cancel()
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse(inv_action["res_id"])
        picking = self.po.picking_ids
        picking.move_line_ids.quantity = 1.0
        picking.button_validate()
        self.assertEqual(invoice.picking_ids, picking)
        self.assertFalse(cancelled_invoice.picking_ids)

    def test_partial_invoices_before_receptions(self):
        """Each reception is linked to the bill of its own quantity.

        Steps:
            1. Order 10 units of a product billed on ordered quantities.
            2. Create a bill and change its quantity to 5.
            3. Create a second bill: it gets the 5 other units.
            4. Receive 5 units, with a backorder for the 5 others.
            5. Receive the backorder.
        Expected:
            - The first bill is linked to the first reception only.
            - The second bill is linked to the backorder only.
        """
        self.product.purchase_method = "purchase"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        inv_action = self.po.action_create_invoice()
        invoice_1 = self.env["account.move"].browse(inv_action["res_id"])
        with Form(invoice_1) as inv_form:
            with inv_form.invoice_line_ids.edit(0) as line_form:
                line_form.quantity = 5
        inv_action = self.po.action_create_invoice()
        invoice_2 = self.env["account.move"].browse(inv_action["res_id"])
        self.assertEqual(invoice_2.invoice_line_ids.quantity, 5)
        picking = self.po.picking_ids
        picking.move_line_ids.quantity = 5
        action_data = picking.button_validate()
        Form(
            self.env["stock.backorder.confirmation"].with_context(
                **action_data["context"]
            )
        ).save().process()
        backorder = picking.backorder_ids
        backorder.move_line_ids.quantity = 5
        backorder.button_validate()
        self.assertEqual(invoice_1.picking_ids, picking)
        self.assertEqual(invoice_2.picking_ids, backorder)

    def test_partial_invoices_before_receptions_other_uoms(self):
        """Partial bills are linked by quantity across units of measure.

        Steps:
            1. Order 2 packs of 6 of a product billed on ordered quantities,
               stocked in units: the reception is in units.
            2. Create a bill and change it to 6 units.
            3. Create a second bill: it gets the other pack.
            4. Receive 6 units, with a backorder for the 6 others.
            5. Receive the backorder.
        Expected:
            - The first bill is linked to the first reception only.
            - The second bill is linked to the backorder only.
        """
        unit = self.env.ref("uom.product_uom_unit")
        pack = self.env.ref("uom.product_uom_pack_6")
        self.product.purchase_method = "purchase"
        self.po.order_line.write({"product_uom_id": pack.id, "product_qty": 2})
        self.po.button_confirm()
        picking = self.po.picking_ids
        self.assertEqual(picking.move_ids.product_uom, unit)
        inv_action = self.po.action_create_invoice()
        invoice_1 = self.env["account.move"].browse(inv_action["res_id"])
        with Form(invoice_1) as inv_form:
            with inv_form.invoice_line_ids.edit(0) as line_form:
                line_form.product_uom_id = unit
                line_form.quantity = 6
        inv_action = self.po.action_create_invoice()
        invoice_2 = self.env["account.move"].browse(inv_action["res_id"])
        self.assertRecordValues(
            invoice_2.invoice_line_ids, [{"product_uom_id": pack.id, "quantity": 1}]
        )
        picking.move_line_ids.quantity = 6
        action_data = picking.button_validate()
        Form(
            self.env["stock.backorder.confirmation"].with_context(
                **action_data["context"]
            )
        ).save().process()
        backorder = picking.backorder_ids
        backorder.move_line_ids.quantity = 6
        backorder.button_validate()
        self.assertEqual(invoice_1.picking_ids, picking)
        self.assertEqual(invoice_2.picking_ids, backorder)

    def test_cancelled_move_does_not_cover_invoice(self):
        """A cancelled move linked to a bill doesn't cover its quantity.

        Steps:
            1. Order 10 units of a product billed on ordered quantities, and
               bill them.
            2. Another module links a pending move of 10 units to the bill,
               and that move is cancelled.
            3. Receive the 10 units.
        Expected:
            - The reception is linked to the bill.
        """
        self.product.purchase_method = "purchase"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse(inv_action["res_id"])
        picking = self.po.picking_ids
        cancelled_move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 10,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "invoice_line_ids": [Command.link(invoice.invoice_line_ids.id)],
            }
        )
        cancelled_move._action_cancel()
        picking.move_line_ids.quantity = 10
        picking.button_validate()
        self.assertEqual(invoice.picking_ids, picking)

    def test_partial_invoices_after_reception(self):
        """A bill is not linked to a reception already billed by another bill.

        Steps:
            1. Order 10 units of a product billed on ordered quantities.
            2. Receive 6 units, with a backorder for the 4 others.
            3. Create a bill, change its quantity to 6, and post it.
            4. Create a second bill: it gets the 4 other units.
            5. Receive the backorder.
        Expected:
            - The first bill is linked to the first reception only.
            - The second bill is not linked to the first reception, already
              billed by the first bill, but to the backorder.
        """
        self.product.purchase_method = "purchase"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        picking = self.po.picking_ids
        picking.move_line_ids.quantity = 6
        action_data = picking.button_validate()
        Form(
            self.env["stock.backorder.confirmation"].with_context(
                **action_data["context"]
            )
        ).save().process()
        inv_action = self.po.action_create_invoice()
        invoice_1 = self.env["account.move"].browse(inv_action["res_id"])
        with Form(invoice_1) as inv_form:
            inv_form.invoice_date = fields.Date.today()
            with inv_form.invoice_line_ids.edit(0) as line_form:
                line_form.quantity = 6
        invoice_1.action_post()
        inv_action = self.po.action_create_invoice()
        invoice_2 = self.env["account.move"].browse(inv_action["res_id"])
        self.assertEqual(invoice_2.invoice_line_ids.quantity, 4)
        self.assertFalse(invoice_2.picking_ids)
        backorder = picking.backorder_ids
        backorder.move_line_ids.quantity = 4
        backorder.button_validate()
        self.assertEqual(invoice_1.picking_ids, picking)
        self.assertEqual(invoice_2.picking_ids, backorder)

    def test_over_reception_billed_in_two_bills(self):
        """The last bill of an over-reception is linked to the reception.

        Steps:
            1. Order 10 units of a product billed on received quantities.
            2. Receive 12 units.
            3. Create a bill, change its quantity to 11, and post it.
            4. Create a second bill: it gets the last unit.
        Expected:
            - Both bills are linked to the reception.
        """
        self.product.purchase_method = "receive"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        picking = self.po.picking_ids
        picking.move_ids.quantity = 12
        picking.button_validate()
        inv_action = self.po.action_create_invoice()
        invoice_1 = self.env["account.move"].browse(inv_action["res_id"])
        with Form(invoice_1) as inv_form:
            inv_form.invoice_date = fields.Date.today()
            with inv_form.invoice_line_ids.edit(0) as line_form:
                line_form.quantity = 11
        invoice_1.action_post()
        inv_action = self.po.action_create_invoice()
        invoice_2 = self.env["account.move"].browse(inv_action["res_id"])
        self.assertEqual(invoice_2.invoice_line_ids.quantity, 1)
        self.assertEqual(invoice_1.picking_ids, picking)
        self.assertEqual(invoice_2.picking_ids, picking)

    def test_return_refund(self):
        """A return to refund is linked to its credit note.

        Steps:
            1. Order 10 units of a product billed on received quantities.
            2. Receive them, then bill them.
            3. Return 3 units, to refund.
            4. Create the bill of the order: it is a credit note of 3 units.
        Expected:
            - The bill is linked to the reception only.
            - The credit note is linked to the return only.
        """
        self.product.purchase_method = "receive"
        self.po.order_line.product_qty = 10
        self.po.button_confirm()
        picking = self.po.picking_ids
        picking.move_line_ids.quantity = 10
        picking.button_validate()
        inv_action = self.po.action_create_invoice()
        invoice = self.env["account.move"].browse(inv_action["res_id"])
        invoice.invoice_date = fields.Date.today()
        invoice.action_post()
        return_wizard = Form(
            self.env["stock.return.picking"].with_context(
                active_id=picking.id, active_model="stock.picking"
            )
        ).save()
        return_wizard.product_return_moves.write({"quantity": 3, "to_refund": True})
        return_picking = return_wizard._create_return()
        return_picking.move_ids.quantity = 3
        return_picking.button_validate()
        inv_action = self.po.action_create_invoice()
        refund = self.env["account.move"].browse(inv_action["res_id"])
        self.assertRecordValues(
            refund, [{"move_type": "in_refund", "picking_ids": return_picking.ids}]
        )
        self.assertEqual(invoice.picking_ids, picking)

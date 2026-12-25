# Copyright (C) 2019 IBM Corp.
# Copyright (C) 2019 Open Source Integrators
# Copyright 2023 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import Form

from odoo.addons.base.tests.common import BaseCommon


class StockScrap(BaseCommon):
    _test_user_groups = (
        "base.group_user",
        "base.group_partner_manager",
        "stock.group_stock_user",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.stock_location = cls.env.ref("stock.stock_location_stock")
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.categ_1 = cls.env.ref("product.product_category_goods")
        cls.categ_2 = cls.env["product.category"].create({"name": "Test category"})
        stock_location_locations_virtual = cls.env["stock.location"].create(
            {"name": "Virtual Locations", "usage": "view"}
        )
        cls.scrapped_location = cls.env["stock.location"].create(
            {
                "name": "Scrapped",
                "location_id": stock_location_locations_virtual.id,
                "usage": "inventory",
            }
        )

        cls.scrap_product = cls.env["product.product"].create(
            {
                "name": "Scrap Product A",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.categ_1.id,
            }
        )
        cls.scrap_product_2 = cls.env["product.product"].create(
            {
                "name": "Scrap Product A",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.categ_2.id,
            }
        )

        cls.reason_code = cls.env["scrap.reason.code"].create(
            {
                "name": "DM300",
                "description": "Product is damage",
                "location_id": cls.scrapped_location.id,
            }
        )
        cls.reason_code_only_categ_2 = cls.env["scrap.reason.code"].create(
            {
                "name": "Test Code 2",
                "description": "Test description",
                "product_category_ids": [(6, 0, cls.categ_2.ids)],
            }
        )

        cls.uom_unit = cls.env.ref("uom.product_uom_unit")

    def _picking_moves(self, picking):
        return self.env["stock.move"].search([("picking_id", "=", picking.id)])

    def test_scrap_reason_code(self):
        """Scrap the product of a picking. Then modify the
        done linked stock move and ensure the scrap quantity is also
        updated and verify scrap reason code
        """
        self.env["stock.quant"]._update_available_quantity(
            self.scrap_product, self.stock_location, 10
        )
        partner = self.env["res.partner"].create({"name": "BOdedra"})
        picking = self.env["stock.picking"].create(
            {
                "name": "A single picking with one move to scrap",
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "partner_id": partner.id,
                "picking_type_id": self.env.ref("stock.picking_type_out").id,
            }
        )
        move1 = self.env["stock.move"].create(
            {
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "product_id": self.scrap_product.id,
                "uom_id": self.uom_unit.id,
                "product_uom_qty": 1.0,
                "picking_id": picking.id,
            }
        )
        move1._action_confirm()

        self.assertEqual(move1.state, "assigned")
        scrap = self.env["stock.move"].create(
            {
                "is_scrap": True,
                "product_id": self.scrap_product.id,
                "uom_id": self.scrap_product.uom_id.id,
                "quantity": 5,
                "picking_id": picking.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.scrapped_location.id,
                "company_id": self.env.company.id,
                "reason_code_id": self.reason_code.id,
            }
        )
        scrap._onchange_reason_code_id()
        scrap._action_scrap()
        self.assertEqual(len(self._picking_moves(picking)), 2)
        scrapped_move = self._picking_moves(picking).filtered(
            lambda m: m.is_scrap and m.state == "done"
        )
        self.assertTrue(scrapped_move, "No scrapped move created.")
        self.assertEqual(scrapped_move.id, scrap.id, "Wrong scrap linked to the move.")
        self.assertEqual(
            scrap.quantity,
            5,
            "Scrap quantity has been modified and is not correct anymore.",
        )
        self.assertEqual(scrap.reason_code_id.id, self.reason_code.id)

        scrapped_move.quantity = 8
        self.assertEqual(scrap.quantity, 8, "Scrap quantity is not updated.")

    def test_scrap_reason_code_write(self):
        """Scrap the product of a picking2. Then modify the
        done linked stock move and ensure the scrap quantity is also
        updated and verify scrap reason code
        """
        self.env["stock.quant"]._update_available_quantity(
            self.scrap_product, self.stock_location, 10
        )
        partner2 = self.env["res.partner"].create({"name": "BOdedra 2"})
        picking2 = self.env["stock.picking"].create(
            {
                "name": "A single picking with one move to scrap 2",
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "partner_id": partner2.id,
                "picking_type_id": self.env.ref("stock.picking_type_out").id,
            }
        )
        move2 = self.env["stock.move"].create(
            {
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "product_id": self.scrap_product.id,
                "uom_id": self.uom_unit.id,
                "product_uom_qty": 1.0,
                "picking_id": picking2.id,
            }
        )
        move2._action_confirm()

        self.assertEqual(move2.state, "assigned")
        scrap2 = self.env["stock.move"].create(
            {
                "is_scrap": True,
                "product_id": self.scrap_product.id,
                "uom_id": self.scrap_product.uom_id.id,
                "quantity": 5,
                "picking_id": picking2.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.scrapped_location.id,
                "company_id": self.env.company.id,
            }
        )
        scrap2.write(
            {
                "reason_code_id": self.reason_code.id,
            }
        )
        scrap2._onchange_reason_code_id()
        scrap2._action_scrap()
        self.assertEqual(len(self._picking_moves(picking2)), 2)
        scrapped_move = self._picking_moves(picking2).filtered(
            lambda m: m.is_scrap and m.state == "done"
        )
        self.assertTrue(scrapped_move, "No scrapped move created.")
        self.assertEqual(scrapped_move.id, scrap2.id, "Wrong scrap linked to the move.")
        self.assertEqual(
            scrap2.quantity,
            5,
            "Scrap quantity has been modified and is not correct anymore.",
        )
        self.assertEqual(scrap2.reason_code_id.id, self.reason_code.id)

        scrapped_move.quantity = 8
        self.assertEqual(scrap2.quantity, 8, "Scrap quantity is not updated.")

    def test_allowed_reason_codes(self):
        with self.assertRaises(ValidationError):
            self.env["stock.move"].create(
                {
                    "is_scrap": True,
                    "product_id": self.scrap_product.id,
                    "uom_id": self.scrap_product_2.uom_id.id,
                    "quantity": 5,
                    "location_id": self.stock_location.id,
                    "location_dest_id": self.scrapped_location.id,
                    "company_id": self.env.company.id,
                    "reason_code_id": self.reason_code_only_categ_2.id,
                }
            )
        scrap = self.env["stock.move"].create(
            {
                "is_scrap": True,
                "product_id": self.scrap_product.id,
                "uom_id": self.scrap_product.uom_id.id,
                "quantity": 5,
                "location_id": self.stock_location.id,
                "location_dest_id": self.scrapped_location.id,
                "company_id": self.env.company.id,
                "reason_code_id": self.reason_code.id,
            }
        )
        self.assertEqual(scrap.allowed_reason_code_ids, self.reason_code)
        with self.assertRaises(ValidationError):
            scrap.write({"reason_code_id": self.reason_code_only_categ_2.id})
        scrap = self.env["stock.move"].create(
            {
                "is_scrap": True,
                "product_id": self.scrap_product_2.id,
                "uom_id": self.scrap_product_2.uom_id.id,
                "quantity": 5,
                "location_id": self.stock_location.id,
                "location_dest_id": self.scrapped_location.id,
                "company_id": self.env.company.id,
                "reason_code_id": self.reason_code_only_categ_2.id,
            }
        )
        with self.assertRaises(ValidationError):
            scrap.write({"product_id": self.scrap_product.id})
        self.assertEqual(
            scrap.allowed_reason_code_ids,
            (self.reason_code + self.reason_code_only_categ_2),
        )
        scrap.write({"reason_code_id": self.reason_code.id})

    def _create_scrap(self, **vals):
        return self.env["stock.move"].create(
            {
                "is_scrap": True,
                "product_id": self.scrap_product.id,
                "quantity": 5,
                "location_id": self.stock_location.id,
                "reason_code_id": self.reason_code.id,
                **vals,
            }
        )

    def test_reason_code_location_from_picking(self):
        """The scrap location is readonly in the form, so it is not sent: the
        default of the picking must not win over the reason code.
        """
        self.env.user.group_ids += self.env.ref("stock.group_stock_multi_locations")
        self.env["stock.quant"]._update_available_quantity(
            self.scrap_product, self.stock_location, 10
        )
        picking = self.env["stock.picking"].create(
            {
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
                "picking_type_id": self.env.ref("stock.picking_type_out").id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.scrap_product.id,
                            "product_uom_qty": 1.0,
                            "location_id": self.stock_location.id,
                            "location_dest_id": self.customer_location.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        action = picking.action_scrap()
        scrap_form = Form(
            self.env["stock.move"].with_context(**action["context"]),
            view="stock.view_scrap_move_form",
        )
        scrap_form.product_id = self.scrap_product
        scrap_form.quantity = 2
        scrap_form.reason_code_id = self.reason_code
        self.assertEqual(scrap_form.location_dest_id, self.scrapped_location)
        scrap = scrap_form.save()
        self.assertEqual(scrap.location_dest_id, self.scrapped_location)
        scrap.action_scrap()
        self.assertEqual(scrap.state, "done")
        self.assertEqual(scrap.move_line_ids.location_dest_id, self.scrapped_location)

    def test_reason_code_location_not_scrap(self):
        """A reason code does not change the destination of other moves."""
        move = self._create_scrap(
            is_scrap=False, location_dest_id=self.customer_location.id
        )
        self.assertEqual(move.location_dest_id, self.customer_location)

    def test_reason_code_location_done(self):
        """The reason of a done scrap can change, not where it went."""
        other_location = self.scrapped_location.sudo().copy({"name": "Other scrap"})
        other_reason = self.reason_code.sudo().copy({"location_id": other_location.id})
        self.env["stock.quant"]._update_available_quantity(
            self.scrap_product, self.stock_location, 10
        )
        scrap = self._create_scrap()
        scrap.action_scrap()
        scrap.reason_code_id = other_reason
        self.assertEqual(scrap.reason_code_id, other_reason)
        self.assertEqual(scrap.location_dest_id, self.scrapped_location)

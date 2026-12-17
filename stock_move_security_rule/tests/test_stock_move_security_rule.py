# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from contextlib import contextmanager

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


class TestStockMoveSecurityRule(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env["res.groups"].create({"name": "Loss Transfers"})
        cls.other_group = cls.env["res.groups"].create({"name": "Other"})
        cls.user = new_test_user(
            cls.env, login="rule_user", groups="stock.group_stock_user"
        )
        cls.allowed_user = new_test_user(
            cls.env, login="rule_allowed_user", groups="stock.group_stock_user"
        )
        cls.allowed_user.group_ids = [Command.link(cls.group.id)]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.loc_stock = cls.warehouse.lot_stock_id
        cls.loc_shelf = cls.env["stock.location"].create(
            {"name": "Shelf", "usage": "internal", "location_id": cls.loc_stock.id}
        )
        cls.loc_loss = cls.env["stock.location"].create(
            {"name": "Loss", "usage": "inventory"}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Product", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.loc_stock, 100
        )
        cls.rule = cls.env["stock.move.security.rule"].create(
            {
                "name": "Loss transfers",
                "domain": "[('location_dest_usage', '=', 'inventory')]",
                "group_ids": [Command.link(cls.group.id)],
            }
        )

    def _transfer(self, location, location_dest, product=None, picking_type=None):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": (picking_type or self.warehouse.int_type_id).id,
                "location_id": location.id,
                "location_dest_id": location_dest.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": (product or self.product).id,
                            "product_uom_qty": 1,
                            "location_id": location.id,
                            "location_dest_id": location_dest.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.write({"quantity": 1, "picked": True})
        return picking

    def _validate(self, picking, user):
        picking.with_user(user).button_validate()
        self.assertEqual(picking.state, "done")

    @contextmanager
    def _blocked(self, rule_name="Loss transfers"):
        # assertRaisesRegex, unlike Odoo's assertRaises, opens no savepoint.
        with self.assertRaisesRegex(UserError, rule_name), self.env.cr.savepoint():
            yield

    def test_invalid_domain(self):
        """A domain that cannot be evaluated on move lines is refused on save."""
        for domain in ("[(", "[('no_such_field', '=', 1)]"):
            with self.assertRaises(ValidationError):
                self.rule.domain = domain

    def test_completion(self):
        """Only the rule's groups complete the move lines its domain matches."""
        picking = self._transfer(self.loc_stock, self.loc_loss)
        with self._blocked():
            picking.with_user(self.user).button_validate()
        self._validate(picking, self.allowed_user)
        self._validate(self._transfer(self.loc_stock, self.loc_shelf), self.user)
        # Superuser mode, another company's rule and an archived rule stop nobody.
        picking = self._transfer(self.loc_stock, self.loc_loss)
        picking.with_user(self.user).sudo().button_validate()
        self.assertEqual(picking.state, "done")
        self.rule.company_id = self._create_company(name="Other")
        self._validate(self._transfer(self.loc_stock, self.loc_loss), self.user)
        self.rule.write({"company_id": False, "active": False})
        self._validate(self._transfer(self.loc_stock, self.loc_loss), self.user)

    def test_several_rules(self):
        """Passing one of the matching rules is not enough."""
        self.rule.copy(
            {"name": "Second", "group_ids": [Command.set(self.other_group.ids)]}
        )
        picking = self._transfer(self.loc_stock, self.loc_loss)
        with self._blocked("Second"):
            picking.with_user(self.allowed_user).button_validate()

    def test_inventory_adjustment(self):
        """An applied count is checked; one that moves no stock is not."""
        quant = (
            self.env["stock.quant"]
            .with_user(self.user)
            .search(
                [
                    ("product_id", "=", self.product.id),
                    ("location_id", "=", self.loc_stock.id),
                ]
            )
        )
        quant.inventory_quantity = 100
        quant.action_apply_inventory()
        quant.inventory_quantity = 90
        with self._blocked():
            quant.action_apply_inventory()

    def test_lot_created_at_validation(self):
        """A rule can read what core only fills on completion, such as the lot."""
        self.rule.domain = "[('lot_id.name', '=like', 'R%')]"
        product = self.env["product.product"].create(
            {"name": "Tracked", "is_storable": True, "tracking": "lot"}
        )
        loc_supplier = self.env["stock.location"].create(
            {"name": "Vendors", "usage": "supplier"}
        )
        picking = self._transfer(
            loc_supplier, self.loc_stock, product, self.warehouse.in_type_id
        )
        picking.move_line_ids.lot_name = "R001"
        with self._blocked():
            picking.with_user(self.user).button_validate()

    def test_done_line_edit(self):
        """A completed line is judged on what it moved and on what it now moves."""
        picking = self._transfer(self.loc_stock, self.loc_loss)
        self._validate(picking, self.allowed_user)
        line = picking.move_line_ids.with_user(self.user)
        # A write that changes nothing moves no stock.
        line.write({"quantity": 1, "location_dest_id": self.loc_loss.id})
        with self._blocked():
            line.location_dest_id = self.loc_shelf
        with self._blocked():
            line.quantity = 0
        with self._blocked():
            line.create(
                {
                    "picking_id": picking.id,
                    "product_id": self.product.id,
                    "quantity": 1,
                    "location_id": self.loc_stock.id,
                    "location_dest_id": self.loc_loss.id,
                }
            )
        # A line emptied by an allowed user moves nothing any more.
        line.with_user(self.allowed_user).quantity = 0
        line.location_dest_id = self.loc_shelf
        picking = self._transfer(self.loc_stock, self.loc_shelf)
        self._validate(picking, self.user)
        with self._blocked():
            picking.move_line_ids.with_user(self.user).location_dest_id = self.loc_loss

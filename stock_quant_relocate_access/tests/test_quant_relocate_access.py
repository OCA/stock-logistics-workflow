# Copyright 2026 Simone Rubino - PyTech
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import exceptions, tests

from odoo.addons.base.tests.common import BaseCommon


class TestQuantRelocateAccess(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.relocate_model = cls.env["stock.quant.relocate"]
        cls.stock_user = cls._create_new_internal_user(
            login="test_relocate_stock_user",
            groups="stock.group_stock_user",
        )
        cls.relocate_user = cls._create_new_internal_user(
            login="test_relocate_user",
            groups="stock_quant_relocate_access.group_quant_relocation",
        )
        cls.stock_manager = cls._create_new_internal_user(
            login="test_relocate_stock_manager",
            groups="stock.group_stock_manager",
        )

        cls.product = cls.env["product.product"].create(
            {"name": "Test product", "is_storable": True}
        )
        cls.location = cls.env["stock.location"].create({"name": "Test location"})
        cls.dest_location = cls.env["stock.location"].create({"name": "Test location"})
        cls.quant = cls.env["stock.quant"].create(
            {
                "quantity": 100,
                "location_id": cls.location.id,
                "product_id": cls.product.id,
            }
        )

    def _get_quant(self):
        # Quant relocation deletes the old quant and creates a new one
        return self.env["stock.quant"].search([("product_id", "=", self.product.id)])

    def _run_wizard(self):
        quant = self._get_quant()
        # Reset the quant that may have been moved by other users
        quant.location_id = self.location
        wizard_form = tests.Form.from_action(
            self.env, quant.action_stock_quant_relocate()
        )
        wizard_form.dest_location_id = self.dest_location
        wizard = wizard_form.save()
        self.assertEqual(wizard._name, self.relocate_model._name)
        wizard.action_relocate_quants()
        return self._get_quant()

    @tests.users(
        "test_relocate_user",
        "test_relocate_stock_manager",
    )
    def test_relocate_allowed(self):
        moved_quant = self._run_wizard()
        self.assertEqual(moved_quant.location_id, self.dest_location)

    @tests.users(
        "test_relocate_stock_user",
    )
    def test_relocate_forbidden(self):
        with (
            self.assertRaisesRegex(
                exceptions.AccessError,
                f"You are not allowed to access.*{self.relocate_model._name}",
            ),
            self.env.cr.savepoint(),
        ):
            self._run_wizard()

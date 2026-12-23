# Copyright 2023 Jacques-Etienne Baudoux (BCIM) <je@bcim.be>
# Copyright 2023 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.addons.base.tests.common import BaseCommon


class TestAutomaticPackage(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.product = cls.env["product.product"].create(
            {
                "name": "Product Test",
                "type": "consu",
                "is_storable": True,
            }
        )
        cls.product_packaging = cls.env["product.packaging"].create(
            {
                "name": "Box",
                "qty": "2",
                "product_id": cls.product.id,
            }
        )
        cls.product_delivery = cls.env["product.product"].create(
            {
                "name": "Delivery Test",
                "type": "service",
            }
        )
        cls.stock = cls.env.ref("stock.stock_location_stock")
        cls.customers = cls.env.ref("stock.stock_location_customers")
        cls.env["stock.quant"]._update_available_quantity(
            cls.product,
            cls.stock,
            10,
        )
        cls.picking = cls._create_picking()
        cls.picking.move_ids.update({"quantity": 5.0})

    @classmethod
    def _create_picking(cls):
        vals = {
            "location_id": cls.stock.id,
            "location_dest_id": cls.customers.id,
            "picking_type_id": cls.env.ref("stock.picking_type_out").id,
            "move_ids": [
                (
                    0,
                    0,
                    {
                        "name": "Product Test",
                        "location_id": cls.stock.id,
                        "location_dest_id": cls.customers.id,
                        "product_id": cls.product.id,
                        "product_uom_qty": 5.0,
                        "product_uom": cls.product.uom_id.id,
                    },
                )
            ],
        }
        return cls.env["stock.picking"].create(vals)

    def test_automatic_no(self):
        """
        Disable the automatic package creation
        Create a picking, fill in quantities and validate it
        The move line should not contain a package
        """
        self.picking.picking_type_id.automatic_package_creation_mode = False
        self.picking._action_done()
        self.assertFalse(self.picking.move_line_ids.result_package_id)

    def test_automatic_single(self):
        """
        Enable the automatic package creation with mode "single"
        Create a picking, fill in quantities and validate it
        The move line should contain a package
        """
        self.picking.picking_type_id.automatic_package_creation_mode = "single"
        self.picking._action_done()
        self.assertTrue(self.picking.move_line_ids.result_package_id)
        self.assertEqual(len(self.picking.move_line_ids.result_package_id), 1)

    def test_automatic_packaging(self):
        """
        Enable the automatic package creation with mode "packaging"
        Create a picking, fill in quantities and validate it
        The move line should contain a package per product packaging
        """
        self.picking.picking_type_id.automatic_package_creation_mode = "packaging"
        self.picking._action_done()
        self.assertTrue(self.picking.move_line_ids.result_package_id)
        self.assertEqual(len(self.picking.move_line_ids.result_package_id), 3)

    def test_automatic_packaging_no_product_packaging(self):
        self.picking.picking_type_id.automatic_package_creation_mode = "packaging"
        self.product_packaging.unlink()
        self.picking._action_done()
        self.assertTrue(self.picking.move_line_ids.result_package_id)
        self.assertEqual(len(self.picking.move_line_ids.result_package_id), 5)

    def test_automatic_packaging_with_qty_zero_on_packaging(self):
        self.picking.picking_type_id.automatic_package_creation_mode = "packaging"
        self.product_packaging.qty = 0
        self.picking._action_done()
        self.assertTrue(self.picking.move_line_ids.result_package_id)
        self.assertEqual(len(self.picking.move_line_ids.result_package_id), 5)

    def _create_picking_from_shelves(self, quantities, packaging_qty):
        """Reserved delivery with one move and one move line per quantity,
        each taken from its own shelf"""
        product = self.env["product.product"].create(
            {
                "name": "Product On Shelves",
                "type": "consu",
                "is_storable": True,
                "packaging_ids": [(0, 0, {"name": "Box", "qty": packaging_qty})],
            }
        )
        shelves = self.env["stock.location"].create(
            [
                {"name": f"Shelf {index}", "location_id": self.stock.id}
                for index in range(len(quantities))
            ]
        )
        for shelf, quantity in zip(shelves, quantities, strict=True):
            self.env["stock.quant"]._update_available_quantity(product, shelf, quantity)
        picking_type = self.env.ref("stock.picking_type_out")
        picking_type.automatic_package_creation_mode = "packaging"
        picking = self.env["stock.picking"].create(
            {
                "location_id": self.stock.id,
                "location_dest_id": self.customers.id,
                "picking_type_id": picking_type.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "name": product.name,
                            "location_id": self.stock.id,
                            "location_dest_id": self.customers.id,
                            "product_id": product.id,
                            "product_uom_qty": sum(quantities),
                            "product_uom": product.uom_id.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(len(picking.move_line_ids), len(quantities))
        return picking

    def test_automatic_packaging_multiple_move_lines(self):
        """
        The move lines of a move fill the packages together: two lines of 3
        units with a packaging of 2 give 3 full packages, not 2 lines split
        into 2 + 1 each.
        """
        picking = self._create_picking_from_shelves([3, 3], 2)
        picking.button_auto_create_delivery_package()
        packages = picking.move_line_ids.result_package_id
        self.assertEqual(len(packages), 3)
        for package in packages:
            package_lines = picking.move_line_ids.filtered(
                lambda ml, package=package: ml.result_package_id == package
            )
            self.assertEqual(sum(package_lines.mapped("quantity")), 2)

    def test_automatic_packaging_multiple_move_lines_fractional(self):
        """
        Fractional quantities that fill a package exactly do not leave a
        rounding error behind: three lines of 0.1 fit in one package of 0.3.
        """
        picking = self._create_picking_from_shelves([0.1, 0.1, 0.1], 0.3)
        picking.button_auto_create_delivery_package()
        package = picking.move_line_ids.result_package_id
        self.assertEqual(len(package), 1)
        self.assertEqual(len(picking.move_line_ids), 3)
        self.assertAlmostEqual(sum(picking.move_line_ids.mapped("quantity")), 0.3)

    def test_automatic_packaging_multiple_move_lines_destinations(self):
        """
        A package only holds move lines going to the same location: two lines
        of 1 unit with a packaging of 2 and different destinations give one
        package each.
        """
        picking = self._create_picking_from_shelves([1, 1], 2)
        customer_dock = self.env["stock.location"].create(
            {
                "name": "Customer Dock",
                "usage": "customer",
                "location_id": self.customers.id,
            }
        )
        picking.move_line_ids[1].location_dest_id = customer_dock
        picking.button_auto_create_delivery_package()
        packages = picking.move_line_ids.result_package_id
        self.assertEqual(len(packages), 2)
        for package in packages:
            package_lines = picking.move_line_ids.filtered(
                lambda ml, package=package: ml.result_package_id == package
            )
            self.assertEqual(len(package_lines.location_dest_id), 1)

    def test_automatic_packaging_before_done(self):
        """
        Check automatic packaging using the button when picking is Ready
        """
        self.picking.picking_type_id.automatic_package_creation_mode = "packaging"
        self.picking.button_auto_create_delivery_package()
        self.assertTrue(self.picking.move_line_ids.result_package_id)
        self.assertEqual(len(self.picking.move_line_ids.result_package_id), 3)

    def test_automatic_packaging_selected_packaging(self):
        """
        The packages take the quantity and the type of the packaging returned
        by the selection method, not of the smallest one.
        """
        package_type = self.env["stock.package.type"].create({"name": "Large Box"})
        large_packaging = self.env["product.packaging"].create(
            {
                "name": "Large Box",
                "qty": 4,
                "product_id": self.product.id,
                "package_type_id": package_type.id,
            }
        )
        self.picking.picking_type_id.automatic_package_creation_mode = "packaging"
        self.assertEqual(
            self.picking._get_auto_create_package_packaging(self.picking.move_line_ids),
            self.product_packaging,
        )
        with patch.object(
            self.env.registry["stock.picking"],
            "_get_auto_create_package_packaging",
            lambda picking, move_lines: large_packaging,
        ):
            self.picking.button_auto_create_delivery_package()
        self.assertEqual(
            sorted(self.picking.move_line_ids.mapped("quantity")), [1.0, 4.0]
        )
        packages = self.picking.move_line_ids.result_package_id
        self.assertEqual(len(packages), 2)
        self.assertEqual(packages.package_type_id, package_type)

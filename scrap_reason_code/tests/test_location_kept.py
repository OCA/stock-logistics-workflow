# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests import Form

from odoo.addons.base.tests.common import BaseCommon


class TestScrapLocationKept(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.scrap_location = cls.env["stock.location"].create(
            {"name": "Scrap by reason code", "usage": "inventory"}
        )
        cls.reason_code = cls.env["scrap.reason.code"].create(
            {
                "name": "LOC-KEPT",
                "description": "Reason code with its own scrap location",
                "location_id": cls.scrap_location.id,
            }
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Scrap location product", "type": "consu", "is_storable": True}
        )

    def test_create_keeps_reason_code_location(self):
        """The reason code location must survive create().

        scrap_location_id is a stored precomputed field: if it is declared
        readonly at field level, the ORM drops it from the create values and
        the company default scrap location is used instead.
        """
        scrap = self.env["stock.scrap"].create(
            {
                "product_id": self.product.id,
                "scrap_qty": 1.0,
                "reason_code_id": self.reason_code.id,
            }
        )
        self.assertEqual(scrap.scrap_location_id, self.scrap_location)

    def test_form_keeps_reason_code_location(self):
        """Same check going through the form view (onchange + first save)."""
        # The scrap location is only shown with multi-locations enabled
        self.env.user.group_ids += self.env.ref("stock.group_stock_multi_locations")
        scrap_form = Form(self.env["stock.scrap"])
        scrap_form.product_id = self.product
        scrap_form.reason_code_id = self.reason_code
        self.assertEqual(scrap_form.scrap_location_id, self.scrap_location)
        scrap = scrap_form.save()
        self.assertEqual(scrap.scrap_location_id, self.scrap_location)

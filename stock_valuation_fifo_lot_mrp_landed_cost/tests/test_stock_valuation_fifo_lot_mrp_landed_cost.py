# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html)

from odoo.tests import Form, tagged

from odoo.addons.stock_account.tests.test_anglo_saxon_valuation_reconciliation_common import (  # noqa: E501
    ValuationReconciliationTestCommon,
)


@tagged("post_install", "-at_install")
class TestStockValuationFifoLotMrpLandedCost(ValuationReconciliationTestCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {
                "name": "Finished Product",
                "type": "product",
                "tracking": "lot",
                "categ_id": cls.stock_account_product_categ.id,
            }
        )
        cls.landed_cost_product = cls.env["product.product"].create(
            {"name": "Landed Cost", "type": "service"}
        )

    def _produce(self, qty):
        mo_form = Form(self.env["mrp.production"])
        mo_form.product_id = self.product
        mo_form.product_qty = qty
        mo = mo_form.save()
        mo.action_confirm()
        mo.action_generate_serial()
        mo_form = Form(mo)
        mo_form.qty_producing = qty
        mo = mo_form.save()
        mo.button_mark_done()
        return mo

    def test_landed_cost_lot_per_production(self):
        mo_1 = self._produce(2.0)
        mo_2 = self._produce(2.0)
        self.assertNotEqual(mo_1.lot_producing_id, mo_2.lot_producing_id)
        landed_cost = Form(self.env["stock.landed.cost"]).save()
        landed_cost.target_model = "manufacturing"
        landed_cost.mrp_production_ids = [(6, 0, (mo_1 | mo_2).ids)]
        landed_cost.cost_lines = [
            (
                0,
                0,
                {
                    "product_id": self.landed_cost_product.id,
                    "price_unit": 20.0,
                    "split_method": "equal",
                },
            )
        ]
        landed_cost.compute_landed_cost()
        landed_cost.button_validate()
        self.assertEqual(landed_cost.state, "done")
        for mo in mo_1 | mo_2:
            svl = landed_cost.stock_valuation_layer_ids.filtered(
                lambda x, mo=mo: x.stock_move_id == mo.move_finished_ids
            )
            self.assertEqual(svl.value, 10.0)
            self.assertEqual(svl.lot_ids, mo.lot_producing_id)
        # The landed cost stays with the lot it was added to.
        move_line = mo_2.move_finished_ids.move_line_ids
        self.assertEqual(move_line.value_remaining, 10.0)

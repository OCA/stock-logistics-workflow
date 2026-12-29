# Copyright 2026 Rifyat Chaesa Kaffarozi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    """Convert route_id Many2one field to route_ids Many2many field."""
    openupgrade.m2o_to_x2m(
        env.cr, env["sale.order"], "sale_order", "route_ids", "route_id"
    )

# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    pickings = env["stock.picking"].search(
        [
            ("interwarehouse_transfer_id", "=", False),
            ("move_ids.interwh_transfer_line_id", "!=", False),
        ]
    )
    pickings._compute_interwarehouse_transfer_id()
    env.flush_all()

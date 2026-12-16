# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

import csv

from odoo.tools import file_open


def uninstall_hook(env):
    # Uninstalling does not revert the core access rows this module edits.
    with file_open("stock/security/ir.model.access.csv") as f:
        rows = {row["id"]: row for row in csv.DictReader(f)}
    for xmlid in ("access_stock_scrap_user", "access_stock_scrap_manager"):
        row = rows[xmlid]
        env.ref(f"stock.{xmlid}").write(
            {k: row[k] == "1" for k in ("perm_write", "perm_create", "perm_unlink")}
        )

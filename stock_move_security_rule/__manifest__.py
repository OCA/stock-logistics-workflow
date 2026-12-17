# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Stock Move Security Rule",
    "summary": "Restrict who may complete stock moves, by rules on move lines",
    "version": "19.0.1.0.0",
    "category": "Warehouse Management",
    "website": "https://github.com/OCA/stock-logistics-workflow",
    "author": "Quartile, Odoo Community Association (OCA)",
    "maintainers": ["yostashiro"],
    "license": "AGPL-3",
    "installable": True,
    "depends": ["stock"],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_move_security_rule_views.xml",
    ],
}

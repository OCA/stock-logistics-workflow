# Copyright 2026 Simone Rubino - PyTech
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Access to Quant relocation",
    "summary": "Add a security group to relocate quants.",
    "version": "18.0.1.0.0",
    "category": "Inventory",
    "license": "AGPL-3",
    "author": "PyTech, Odoo Community Association (OCA)",
    "maintainers": [
        "HekkiMelody",
        "SirPyTech",
    ],
    "website": "https://github.com/OCA/stock-logistics-workflow",
    "depends": [
        "stock",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/stock_quant_views.xml",
    ],
}

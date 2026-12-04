# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Stock Inter-Warehouse Transfer",
    "summary": "Push-style transfers between warehouses of the same company.",
    "version": "19.0.1.1.0",
    "category": "Inventory",
    "website": "https://github.com/OCA/stock-logistics-workflow",
    "author": "ForgeFlow S.L., Odoo Community Association (OCA)",
    "maintainers": ["GuillemCForgeFlow"],
    "license": "AGPL-3",
    "depends": ["stock"],
    "data": [
        "security/ir.model.access.csv",
        "security/stock_interwarehouse_transfer_security.xml",
        "data/ir_sequence_data.xml",
        "views/stock_interwarehouse_transfer_views.xml",
    ],
}

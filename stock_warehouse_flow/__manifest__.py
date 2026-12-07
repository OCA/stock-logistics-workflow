# Copyright 2022 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)
{
    "name": "Stock Warehouse Flow",
    "summary": "Configure routing flow for stock moves",
    "author": "Camptocamp, BCIM, Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/stock-logistics-workflow",
    "category": "Warehouse Management",
    "version": "18.0.1.0.0",
    "license": "AGPL-3",
    "depends": [
        # core
        "stock",
        "delivery",
        # OCA/stock-logistics-workflow
        "delivery_procurement_group_carrier",
        # OCA/stock-logistics-warehouse
        "stock_warehouse_out_pull",
    ],
    "demo": [
        "demo/stock_warehouse_flow.xml",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_route.xml",
        "views/stock_warehouse_flow.xml",
        "views/stock_warehouse.xml",
        "views/delivery_carrier.xml",
    ],
    "installable": True,
    "development_status": "Alpha",
}

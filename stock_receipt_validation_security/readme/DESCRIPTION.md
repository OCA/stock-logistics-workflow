This module restricts the validation of receipts that have no source document
to a dedicated group, *Validate Receipts Without Source Document*. Inventory
administrators are in it.

A receipt has no source document when it brings goods into stock from a
vendor, customer or inventory location and is not a return. Such a receipt
changes the stock with nothing to account for it, so a user who may only
process planned operations should not validate it alone.

The check looks at the locations of each move and of its detailed operations
rather than at the operation type, so goods received through an internal
transfer out of a vendor location are caught as well.

Install `purchase_stock_receipt_validation_security` (installed automatically
with Purchase) to accept receipts that come from a purchase order.

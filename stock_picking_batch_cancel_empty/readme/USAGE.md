1. Create a batch transfer with several transfers, some of them without
   available stock.
2. Validate the batch and choose **No Backorder** in the backorder
   confirmation.
3. The transfers with nothing reserved are cancelled and stay in the batch.

With **Create Backorder**, Odoo's standard behaviour applies: those transfers
are removed from the batch and stay waiting. Transfers with reserved quantities
that were not picked are never cancelled. A batch where no transfer has reserved
quantities is not validated, as in standard Odoo.

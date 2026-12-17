When a batch transfer is validated, Odoo removes from the batch the transfers
with nothing reserved, before asking whether to create backorders. They stay
waiting even when the user chooses **No Backorder**, while the empty lines of a
transfer with other products are cancelled.

With this module, those transfers are taken into account in the backorder
confirmation, which is also shown when the other transfers of the batch are
complete. With **No Backorder**, they are cancelled and kept in the batch, like
the empty lines of the other transfers. The same is done, without asking, when
the operation type is set to **Never** create backorders.

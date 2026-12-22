This module adds a *Restrict Partial Validation* option on operation types.

Transfers of a restricted operation type can only be validated when they are
fully reserved and processed in full:

- Validation is blocked while the transfer is not in *Ready* state, so
  quantities cannot be forced on stock that is not reserved.
- Validation is blocked when any line is processed for less than the demanded
  quantity, so no backorder can ever be created for these transfers.
- Validation is blocked when a line is reserved beyond the stock physically
  in its location, as quantities entered by hand reserve stock even when there
  is none. Lines left unpicked next to picked ones are not checked, as Odoo
  removes them on validation and releases their reservation.

With *Allow Taking Reserved Stock*, the last check does not count what other
transfers have reserved but not picked yet, so a transfer can take that stock.
On validation, Odoo releases those reservations and reserves the other
transfers again from the stock that is left: a transfer that cannot be
reserved again is no longer *Ready*. Stock that another transfer has already
picked cannot be taken, and neither can the stock that the transfers validated
at the same time move.

A typical use case is all-or-nothing internal transfers, such as kit
transfers that must always travel complete. Combined with the *When all
products are ready* shipping policy, operators only see these transfers as
Ready when everything can be moved, and cannot process them any other way.
Reserve a transfer from a location set to unpack at reception, e.g. the
receipt from a transit location:

- its lines take the goods from their package, without destination package,
  so any quantity can be received, and so can its backorder;
- the packages stay in the location with what is left in them;
- the transfer to the location keeps them as destination packages, and the
  transfer from it as source packages, so the moves history shows them on
  both sides.

A package added to a transfer with "Add package" is still moved as a whole.
Transfers from other locations move whole packages as before.

Transfers reserved before the option was set keep their whole packages:
unreserve them, then check their availability again to apply the option.

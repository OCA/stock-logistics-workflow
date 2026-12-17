This module restricts who may complete stock moves, with rules an
administrator defines on stock move lines.

A rule names the move lines it applies to, with a domain, and the groups
allowed to complete them. A user who is in none of these groups cannot complete a move line
the rule applies to, whatever the operation: a transfer, a scrap or an
inventory adjustment.

For example, a rule can leave to inventory administrators the transfers
that take goods out of stock into a loss location, or the receipts that
are not linked to a purchase order.

When several rules apply to a move line, the user must be allowed by
every one of them. A rule can therefore only restrict, and the order of
the rules does not matter.

Operations run as superuser are not checked.

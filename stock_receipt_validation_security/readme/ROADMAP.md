- Lowering the quantity of a delivered sale order line creates a receipt from
  the customer that is linked to the line but is not a return. A bridge module
  for `sale_stock` would accept such a receipt; until then it needs a member of
  the group.
- Transfers validated without `button_validate` (by code calling
  `_action_done` directly) are not checked.

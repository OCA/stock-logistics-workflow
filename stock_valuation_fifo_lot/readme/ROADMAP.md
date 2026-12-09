Updating the quantity of completed stock move lines for valued
and tracked FIFO products is not supported, in order to avoid
overcomplicating the logic. Attempting to perform such an operation will
result in a user error.

Creating a landed cost for a specific receipt after revaluing a specific
lot may not work correctly. However, this scenario is highly unlikely to
occur in real-world operations.

At installation, the balances of existing incoming move lines are
rebuilt from the remaining quantity of their valuation layers, which
standard FIFO consumed product-wide, oldest receipt first; within a
receipt, the consumption is allocated to its move lines in order. For
lots/serials received before the installation, the remaining balances
may therefore not match the lots/serials actually in stock; use the
'Force FIFO Lot/Serial' field to deliver those.

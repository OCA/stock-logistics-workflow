1. Go to *Inventory > Configuration > Operation Types* and open the operation
   type to restrict.
2. Enable *Restrict Partial Validation*.
3. Optionally, enable *Allow Taking Reserved Stock* to let these transfers
   take stock that other transfers have reserved but not picked yet.

From then on, transfers of that operation type cannot be validated until they
are fully reserved, and cannot be validated for less than the demanded
quantities or with lines reserved beyond the stock in their location.
Attempting any of these shows a blocking message explaining the reason.
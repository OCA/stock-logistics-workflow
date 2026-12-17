Go to *Inventory \> Configuration \> Warehouse Management \> Stock Move
Security Rules*, as a user with the *Administration / Settings* access
right, and create a rule:

- **Domain**: the move lines the rule applies to, for example
  *Destination Location Type = Inventory Loss*. An exception to the rule
  is written here as well, for example *Move \> Purchase Order Line is
  not set*. An empty domain applies the rule to every move line.
- **Allowed Groups**: the groups whose users can complete the move lines
  the rule applies to.

No rule is created at installation.

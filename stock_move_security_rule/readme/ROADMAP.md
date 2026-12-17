- The user is told only when completing the move, after entering the
  quantities. Hiding buttons from the users a rule would stop is out of
  scope.
- A later change to a value that the domain of a rule reads, other than
  on the move line itself, is not checked again.
- A rule cannot name a location together with the locations under it
  from the domain editor alone. Since Odoo 19.0 the editor no longer
  offers the `child_of` operator, by design: it has to be typed in the
  editor's code box, in developer mode.

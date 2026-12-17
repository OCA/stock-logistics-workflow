# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.exceptions import UserError

# The fields whose change on a done line moves stock, as in the core write().
STOCK_FIELDS = (
    "location_id",
    "location_dest_id",
    "lot_id",
    "package_id",
    "result_package_id",
    "owner_id",
    "product_uom_id",
    "quantity",
)


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # A line added to a transfer or move that is already done moves stock at once.
        done_lines = lines.filtered(lambda line: line.state == "done")
        done_lines._raise_security_rule_failures(done_lines._security_rule_failures())
        return lines

    def write(self, vals):
        if self.env.su or not vals.keys() & {"quant_id", *STOCK_FIELDS}:
            return super().write(vals)
        # A done line edited, for example on an unlocked transfer, moves stock again.
        done_lines = self.filtered(lambda line: line.state == "done")
        values_before = {line.id: line._stock_values() for line in done_lines}
        # Judged on the old values too: the edit takes the old movement back, which
        # a user who could not have made that movement must not do.
        failures = done_lines._security_rule_failures()
        res = super().write(vals)
        changed_lines = done_lines.filtered(
            lambda line: line._stock_values() != values_before[line.id]
        )
        # Only the lines that changed count, on their old and their new values.
        failures = {rule: lines & changed_lines for rule, lines in failures.items()}
        for rule, lines in changed_lines._security_rule_failures().items():
            failures[rule] = failures.get(rule, self.browse()) | lines
        self._raise_security_rule_failures(failures)
        return res

    def _action_done(self):
        res = super()._action_done()
        # Checked after super: core fills values a rule may read, such as the lot.
        lines = self.exists()
        lines._raise_security_rule_failures(lines._security_rule_failures())
        return res

    def _stock_values(self):
        self.ensure_one()
        return [
            self[fname] if fname == "quantity" else self[fname].id
            for fname in STOCK_FIELDS
        ]

    def _security_rule_failures(self):
        """Return the lines that move stock, by security rule the user does not pass."""
        failures = {}
        if self.env.su:
            return failures
        lines = self.sudo().filtered(
            lambda line: line.product_uom_id.compare(line.quantity, 0) > 0
        )
        if not lines:
            return failures
        rules = (
            self.env["stock.move.security.rule"]
            .sudo()
            .search([("group_ids", "not in", self.env.user.all_group_ids.ids)])
        )
        for rule in rules:
            matched = rule._filter_move_lines(lines)
            if matched:
                failures[rule] = matched
        return failures

    def _raise_security_rule_failures(self, failures):
        details = [
            f"- {rule.name}: {', '.join(lines.product_id.mapped('display_name'))}"
            for rule, lines in failures.items()
            if lines
        ]
        if details:
            raise UserError(
                self.env._(
                    "You are not in the groups allowed to move these products:\n"
                    "%(details)s",
                    details="\n".join(details),
                )
            )

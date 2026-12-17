# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain


class StockMoveSecurityRule(models.Model):
    _name = "stock.move.security.rule"
    _description = "Stock Move Security Rule"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company")
    domain = fields.Char(
        default="[]",
        required=True,
        help="The move lines the rule applies to.",
    )
    group_ids = fields.Many2many(
        "res.groups",
        string="Allowed Groups",
        required=True,
        help="Only users in one of these groups can complete the move lines "
        "the rule applies to.",
    )

    @api.constrains("domain")
    def _check_domain(self):
        for rule in self:
            try:
                Domain(ast.literal_eval(rule.domain)).validate(
                    self.env["stock.move.line"]
                )
            except Exception as e:
                raise ValidationError(
                    self.env._(
                        "The domain of the rule %(rule)s is not valid: %(error)s",
                        rule=rule.display_name,
                        error=e,
                    )
                ) from e

    def _filter_move_lines(self, lines):
        """Return the move lines among ``lines`` that the rule applies to."""
        self.ensure_one()
        if self.company_id:
            lines = lines.filtered(lambda line: line.company_id == self.company_id)
        return lines.filtered_domain(ast.literal_eval(self.domain))

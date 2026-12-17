# Copyright 2015-2016 Agile Business Group (<http://www.agilebg.com>)
# Copyright 2016 BREMSKERL-REIBBELAGWERKE EMMERLING GmbH & Co. KG
#    Author Marco Dieckhoff
# Copyright 2018 Alex Comba - Agile Business Group
# Copyright 2023 Simone Rubino - TAKOBI
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models

from .stock_move_line import check_date


class StockMove(models.Model):
    _inherit = "stock.move"

    def _get_date_backdating(self):
        """Return the Actual Movement Date to apply to the moves in `self`.

        It is the one of the first operation that has one.
        """
        return self.move_line_ids.filtered("date_backdating")[:1].date_backdating

    def _action_done(self, cancel_backorder=False):
        date_backdating = self._get_date_backdating()
        if not date_backdating:
            return super()._action_done(cancel_backorder=cancel_backorder)
        check_date(self, date_backdating)
        # The context is used by the quants (incoming date) and by the
        # accounting entries of the valuation (period date)
        moves = self.with_context(
            date_backdating=date_backdating,
            force_period_date=fields.Date.context_today(self, date_backdating),
        )
        moves_done = super(StockMove, moves)._action_done(
            cancel_backorder=cancel_backorder
        )
        moves_to_backdate = moves_done.filtered(lambda move: move.state == "done")
        # Writing the date of a done move replays its valuation from that date
        moves_to_backdate.write({"date": date_backdating})
        moves_to_backdate.move_line_ids.write({"date": date_backdating})
        # Do not leak the backdating context to the caller
        return moves_done.with_env(self.env)

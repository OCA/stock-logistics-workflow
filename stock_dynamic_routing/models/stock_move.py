# Copyright 2019-2020 Camptocamp (https://www.camptocamp.com)
# Copyright 2021 Jacques-Etienne Baudoux (BCIM) <je@bcim.be>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
import logging
import uuid
from collections import OrderedDict, defaultdict, namedtuple

from psycopg2 import sql

from odoo import api, models
from odoo.tools.float_utils import float_compare, float_is_zero

_logger = logging.getLogger(__name__)


class StockMove(models.Model):
    _inherit = "stock.move"

    RoutingDetails = namedtuple(
        "RoutingDetails",
        # rule is the routing rule to apply
        # push_original_destination is used only for push rules, store the
        # original location
        "rule push_original_destination",
    )

    def _no_routing_details(self):
        return self.RoutingDetails(
            rule=self.env["stock.routing.rule"].browse(),
            push_original_destination=self.env["stock.location"].browse(),
        )

    def write(self, values):
        result = super().write(values)
        if not self.env.context.get("__applying_routing_rule") and values.get(
            "location_id"
        ):
            self.filtered(lambda r: r.state == "waiting")._chain_apply_routing()
        return result

    def _chain_apply_routing(self):
        """Apply routing on moves waiting for another one in a chained flow

        When the first move of a chain is reserved, it might trigger a change
        in the routing, we want to adapt the moves along the chained flow.
        """
        if not self:
            return
        move_routing_rules = self.env["stock.routing"]._routing_rule_for_moves(self)
        moves_with_routing_details = {}
        for move, rule in move_routing_rules.items():
            if rule:
                moves_with_routing_details[move] = self.RoutingDetails(
                    rule=rule,
                    # Never change the destination of push rules in a chain,
                    # it's done only on the first move re-routed
                    push_original_destination=self.env["stock.location"].browse(),
                )
            else:
                moves_with_routing_details[move] = self._no_routing_details()
        self._apply_routing_rule(moves_with_routing_details)

    def _action_assign(self, force_qty=False):
        if self.env.context.get("exclude_apply_dynamic_routing"):
            super()._action_assign(force_qty=force_qty)
        else:
            # These methods will call _action_assign in a savepoint and modify
            # the routing if necessary. Call to super is done in the method.
            self._split_and_apply_routing()
        return

    def _split_and_apply_routing(self):
        """Apply routing rules

        * calls super()._action_assign() (in a savepoint) on moves not yet
          available to compute the routing rules
        * split the moves if their move lines have different source or
          destination locations and need routing
        * apply the routing rules (pull and push)
        """
        moves_routing = self._prepare_routing_pull()
        if not moves_routing:
            # When we have no routing rules, _prepare_routing_pull already
            # called _action_assign(), returning an empty recordset will
            # prevent the caller of the method to call _action_assign() again
            # on the same moves
            return
        # apply the routing
        moves_with_routing_details = self._routing_splits(moves_routing)
        moves = self.browse(move.id for move in moves_with_routing_details)
        moves._apply_routing_rule(moves_with_routing_details, assign=True)

    def _prepare_routing_pull(self):
        """Prepare pull routing rules for moves

        When a move has move lines with different routing rules or lines with
        routing rules and lines without, on the source/dest location, we have
        to split the moves. This method assigns the moves in a savepoint to
        compute the routing rules according the move lines.

        If no routing has to be applied, the savepoint is released and, as in
        the core, the putaway is applied on the moves that got a new reservation.
        If routing must be applied on at least one move, the savepoint is
        rollbacked and will be called after the routing rules have been applied.

        Return the computed routing rules for the next step, which will be
        to split the moves.
        """
        if not self:
            return self

        savepoint_name = uuid.uuid1().hex
        self.env.flush_all()
        # pylint: disable=sql-injection
        self.env.cr.execute(
            sql.SQL("SAVEPOINT {}").format(sql.Identifier(savepoint_name))
        )
        _logger.debug("Prepare pull re-routing")
        reserved_before = {
            move.id: (move.quantity, set(move.move_line_ids.ids)) for move in self
        }
        super(
            StockMove,
            self.with_context(bypass_entire_pack=True, avoid_putaway_rules=True),
        )._action_assign()

        moves_routing = self._routing_compute_rules()
        if not any(
            details.rule for routing in moves_routing.values() for details in routing
        ):
            # no routing to apply, so the reservations done by _action_assign
            # are valid and we can resolve to a normal flow
            self.env.flush_all()
            # pylint: disable=sql-injection
            self.env.cr.execute(
                sql.SQL("RELEASE SAVEPOINT {}").format(sql.Identifier(savepoint_name))
            )
            if not self.env.context.get("bypass_entire_pack"):
                self.picking_id._check_entire_pack()
            self.filtered(
                lambda move: float_compare(
                    move.quantity,
                    reserved_before[move.id][0],
                    precision_rounding=move.product_uom.rounding,
                )
                > 0
                or set(move.move_line_ids.ids) != reserved_before[move.id][1]
            ).move_line_ids._apply_putaway_strategy()
            return {}

        _logger.debug("Rollback computation for applying pull re-routing")
        # rollback _action_assign, it'll be called again after the routing
        self.env.clear()
        # pylint: disable=sql-injection
        self.env.cr.execute(
            sql.SQL("ROLLBACK TO SAVEPOINT {}").format(sql.Identifier(savepoint_name))
        )
        return moves_routing

    def _routing_compute_rules(self):
        """Compute routing pull rules

        Called in a savepoint (_prepare_routing_pull).
        Return a dictionary {move: {rule: reserved quantity}}. The rule for a quantity
        can be an empty recordset, which means no routing rule.
        """
        move_routing_rules = self.env["stock.routing"]._routing_rule_for_move_ids(self)
        moves_routing = {}
        no_loc = self.env["stock.location"].browse()
        for move in self:
            if move.state not in ("assigned", "partially_available"):
                continue

            # Group move lines per their rule, some may need an additional
            # operations while others not. Store the number of products to
            # take from each location, so we'll be able to split the move
            # if needed.
            routing_rules = move_routing_rules[move]
            moves_routing[move] = {}
            # use product_qty and not product_uom_qty, because we'll use
            # this for the _split() and this method expect product_qty
            # units
            for rule, move_lines in routing_rules.items():
                if rule.method == "push":
                    dests = defaultdict(lambda: 0.0)
                    for line in move_lines:
                        dests[line.location_dest_id] += line.quantity_product_uom
                    for destination, qty in dests.items():
                        moves_routing[move][self.RoutingDetails(rule, destination)] = (
                            qty
                        )
                else:
                    moves_routing[move][self.RoutingDetails(rule, no_loc)] = sum(
                        move_lines.mapped("quantity_product_uom")
                    )
            if move.state == "partially_available":
                # consider unreserved quantity as without routing, so it will
                # be split if another part of the quantity need a routing
                missing_reserved_uom_quantity = move.product_uom_qty - move.quantity
                missing_reserved_quantity = move.product_uom._compute_quantity(
                    missing_reserved_uom_quantity,
                    move.product_id.uom_id,
                    # this matches what is done in StockMove._action_assign()
                    rounding_method="HALF-UP",
                )
                routing_details = self._no_routing_details()
                moves_routing[move].setdefault(routing_details, 0)
                moves_routing[move][routing_details] += missing_reserved_quantity
        return moves_routing

    def _routing_splits(self, moves_routing):
        """Split moves according to routing rules

        This method splits the move in as many routing pull rules they have.

        This method returns the routing details that will be passed to
        ``_apply_routing_rule_pull`` / ``_apply_routing_rule_push`` to apply
        them.
        """
        moves_with_routing_details = {}
        for move, routing_quantities in moves_routing.items():
            moves_with_routing_details[move] = self._no_routing_details()
            for routing_details, qty in routing_quantities.items():
                # When the rule is empty, it means we have no dynamic routing
                # for the move, so we have nothing to do, it will behave as
                # normally.
                if not routing_details.rule:
                    continue
                # If we have a dynamic routing, the move may have several
                # lines with different routing (or lines with a dynamic
                # routing, lines without). We split the lines according to
                # these.
                # NOTE: starting from Odoo 18.0, '_split' method doesn't check
                # anymore the move quantity against the qty to split, and performs
                # a split in all cases, letting an empty move behind. Avoid this.
                new_move_vals_list = []
                if (
                    float_compare(
                        move.product_qty,
                        qty,
                        precision_rounding=move.product_id.uom_id.rounding,
                    )
                    == 1
                ):
                    new_move_vals_list = move.with_context(
                        bypass_log_message=True
                    )._split(qty)
                if new_move_vals_list:
                    confirm_dict = dict(
                        state=move.state, reservation_date=move.reservation_date
                    )
                    [d.update(confirm_dict) for d in new_move_vals_list]
                    # Only create the move, do not call _action_confirm as
                    # since Odoo 15.0, it calls _action_assign() or we only
                    # want to split
                    new_move = self.env["stock.move"].create(new_move_vals_list)
                else:
                    # If no split occurred keep the current move
                    new_move = move
                moves_with_routing_details[new_move] = routing_details

        return moves_with_routing_details

    def _after_apply_dynamic_routing_rule(self):
        # Hook used by stock_move_source_relocate to also relocate confirmed
        # moves causing them to get merged back with relocated available moves.
        # That will prevent next moves to be split.
        return self

    def _apply_routing_rule(self, routing_details, assign=False):
        non_relocated_moves = self.browse()
        pull_routing_details = {}
        push_routing_details = {}
        for move in self:
            move_routing_details = routing_details[move]
            routing_rule = move_routing_details.rule
            if not routing_rule:
                non_relocated_moves |= move
                continue
            if move.picking_type_id == routing_rule.picking_type_id:
                # no routing to apply
                non_relocated_moves |= move
                continue
            if routing_rule.method == "pull":
                pull_routing_details[move] = move_routing_details
            if routing_rule.method == "push":
                push_routing_details[move] = move_routing_details
        push_moves = self._apply_routing_rule_push(push_routing_details)
        next_moves_to_update = self._apply_routing_rule_pull(
            pull_routing_details, assign=assign
        )
        moves = non_relocated_moves | push_moves
        moves = moves._after_apply_dynamic_routing_rule()
        if assign:
            # assign the moves that have not been relocated.
            # Do this before updating next moves.
            super(StockMove, moves)._action_assign()
        # Update the destination moves. This might trigger a new routing on the
        # destination move.
        next_moves_to_update._routing_pull_switch_source()
        return

    @api.model
    def _apply_routing_rule_pull(self, routing_details, assign=False):
        """Apply pull dynamic routing

        When a move has a dynamic routing configured on its location and the
        destination of the move does not match the destination of the routing,
        this method updates the move's destination and it's picking type with
        the routing ones and creates a new chained move after it.
        """
        pickings_to_check_for_emptiness = self.env["stock.picking"]
        move_ids_to_assign_per_location = defaultdict(list)
        next_moves_to_update = self.browse()
        routing_to_apply = [
            (move, detail.rule) for move, detail in routing_details.items()
        ]
        for move, routing_rule in routing_to_apply:
            # Add the routing rule to the context for stock_dynamic_routing_delivery
            move = move.with_context(__routing_rule=routing_rule)

            # we expect all the lines to go to the same destination for
            # pull routing rules
            original_destination = move.location_dest_id
            current_picking_type = move.picking_id.picking_type_id
            _logger.debug(
                f"Rerouting {move} with pull rule of transfer {move.picking_id.name}"
            )

            # Use the source location of the routing rule, if not already done
            # If a sublocation is used, it's respected.
            if not move.location_id._child_of(routing_rule.location_src_id):
                _logger.debug(
                    "- changed source location: "
                    f"{routing_rule.location_src_id.display_name}"
                )
                move.with_context(
                    __applying_routing_rule=True
                ).location_id = routing_rule.location_src_id

            # Use the picking type of the routing rule, if not already done
            if move.picking_type_id != routing_rule.picking_type_id:
                _logger.debug(
                    f"- changed picking type: {routing_rule.picking_type_id.name}"
                )
                move.picking_type_id = routing_rule.picking_type_id

            if move.location_dest_id == routing_rule.location_dest_id:
                next_moves_to_update |= move.move_dest_ids.filtered(
                    lambda r: r.state == "waiting"
                )
            elif routing_rule.location_dest_id._child_of(move.location_dest_id):
                _logger.debug(
                    "- changed destination location: "
                    f"{routing_rule.location_dest_id.display_name}"
                )
                # The destination of the move, is a parent of the destination
                # of the routing, goes to the correct place, but is not precise
                # enough: set the new destination to match the rule's one.
                move.location_dest_id = routing_rule.location_dest_id
                # After the reservation, the source of the dest. move will be
                # changed to match it, which may reapply a new routing rule on
                # the dest. move.
                next_moves_to_update |= move.move_dest_ids.filtered(
                    lambda r: r.state == "waiting"
                )
            elif not move.location_dest_id._child_of(routing_rule.location_dest_id):
                _logger.debug(
                    "- changed destination location: "
                    f"{routing_rule.location_dest_id.display_name}"
                )
                # The destination of the move is unrelated (nor identical, nor
                # a parent or a child) to the routing destination: in this case
                # we have to add a routing move after to reach the original destination
                move.location_dest_id = routing_rule.location_dest_id
                # create a copy of the move with the current picking type and
                # going to its original destination: it will be assigned to the
                # same picking as the original picking of our move
                routing_move = move._insert_routing_moves(
                    current_picking_type,
                    # the source of the next move has to be the same as the
                    # destination of the current move
                    routing_rule.location_dest_id,
                    original_destination,
                )
                # Get any routing for this new move
                routing_rule = self.env["stock.routing"]._routing_rule_for_moves(
                    routing_move
                )[routing_move]
                if routing_rule:
                    # Add a new routing to apply for this new move
                    routing_to_apply.append((routing_move, routing_rule))

            pickings_to_check_for_emptiness |= move.picking_id
            move._assign_picking()
            move_ids_to_assign_per_location[move.location_id].append(move.id)

        # We have two kind of "routed" moves:
        #
        # * The ones where only the picking type / destination has been changed
        # * The ones which are assigned to a new picking and a new move is inserted
        #   to reach the destination
        #
        # For these 2 kinds, we have to call _action_assign() here because if
        # the move has been split because of partial availability, we want to
        # ensure to reserve the move which has been "routed" before the moves
        # without routing. Even if _action_assign() is called again, it will
        # not be an issue (unless a custom module does not check the current
        # state) because the move's state will be "assigned" and will be
        # excluded by the method.
        #
        # Now among these moves, some may have their source location changed by
        # the dynamic routing, for instance:
        #
        # * A move of 20 units has a source location: Stock
        # * We have this in stock:
        #   * 10 in Stock/Shelving
        #   * 10 in Stock/Reserve
        # * a routing is configured to insert a new move to do Stock/Reserve ->
        #   Stock/Shelving
        #
        # The source location for the reserve move is now Stock/Reserve. The
        # source location for the other move is still "Stock".
        # If the move to reserve the first move in "Stock" is reserved
        # first, it may take the goods in Stock/Reserve, which should be
        # reserved by the second one.
        #
        # Besides this, we have to reserve them in the same order as they were
        # initially, otherwise we may not reserve the correct quant (e.g., we
        # reserve in X in the savepoint, the dynamic routing changes the
        # picking type, and the new reservation reserves in Y because X has
        # been reserved by another move).
        #
        # To ensure moves don't reserve something which was initially reserved
        # by another move, sort the moves by their source location, from the
        # most precise to the least precise. The order of the move ids within
        # one location is preserved.

        if assign:
            sorted_locations = sorted(
                move_ids_to_assign_per_location,
                key=lambda loc: loc.parent_path,
                reverse=True,
            )
            to_assign_ids = []
            for location in sorted_locations:
                to_assign_ids += move_ids_to_assign_per_location[location]

            super(
                StockMove,
                self.browse(to_assign_ids).with_context(
                    exclude_apply_dynamic_routing=True
                ),
            )._action_assign()

        pickings_to_check_for_emptiness._dynamic_routing_handle_empty()

        return next_moves_to_update

    def _routing_pull_switch_source(self):
        """Switch the source location of the move in place.

        When the destination of the next move has changed, we do not insert a
        new move but switch the source location of the current move.  This
        might trigger a new routing on the destination move.
        """
        next_move_in_chain_ids = []
        for moves in self._group_by_common_orig_moves():
            origmoves_by_location = OrderedDict()
            for orig_move in moves.move_orig_ids:
                origmoves_by_location.setdefault(
                    orig_move.location_dest_id, self.browse()
                )
                origmoves_by_location[orig_move.location_dest_id] |= orig_move
            # Remaining quantity of each move, remembered across the location group
            move_qty = {move.id: move.product_qty for move in moves}
            for location_id, orig_moves in reversed(origmoves_by_location.items()):
                for product in orig_moves.mapped("product_id"):
                    product_orig_moves = orig_moves.filtered(
                        lambda move, product=product: move.product_id == product
                    )
                    all_dest_moves = product_orig_moves.move_dest_ids
                    rounding = product.uom_id.rounding
                    # Part of the need already covered by destination moves
                    # that are past the waiting state
                    covered_qty = sum(
                        all_dest_moves.filtered(
                            lambda move: move.state
                            not in ("waiting", "cancel", "draft")
                        ).mapped("product_qty")
                    )
                    remaining_qty = (
                        sum(product_orig_moves.mapped("product_qty")) - covered_qty
                    )
                    waiting_moves = moves & all_dest_moves.filtered(
                        lambda move: move.state == "waiting"
                    )
                    for move in waiting_moves:
                        qty = move_qty[move.id]
                        if (
                            float_compare(remaining_qty, 0, precision_rounding=rounding)
                            <= 0
                        ):
                            # The need is covered, remove the link to orig_moves
                            move.move_orig_ids -= product_orig_moves
                            continue
                        if float_is_zero(qty, precision_rounding=rounding):
                            # Fully consumed in a previous location group
                            move.move_orig_ids -= product_orig_moves
                            continue
                        if (
                            float_compare(
                                qty, remaining_qty, precision_rounding=rounding
                            )
                            == 1
                        ):
                            # When the move qty is bigger than the need, split it
                            split_move_vals = move._split(remaining_qty)
                            split_move = self.create(split_move_vals)
                            split_move._action_confirm(merge=False)
                            move.move_orig_ids -= product_orig_moves
                            # _split copies all the orig links on the new move,
                            # restrict them to the orig moves of this group
                            split_move.move_orig_ids = product_orig_moves
                            if split_move.location_id != location_id:
                                split_move.with_context(
                                    __applying_routing_rule=True
                                ).location_id = location_id
                            next_move_in_chain_ids.append(split_move.id)
                            move_qty[move.id] = qty - remaining_qty
                            remaining_qty = 0  # set need to 0
                        else:
                            # otherwise decrease the need
                            remaining_qty -= qty
                            move_qty[move.id] = 0
                            if move.location_id != location_id:
                                move.with_context(
                                    __applying_routing_rule=True
                                ).location_id = location_id
                            next_move_in_chain_ids.append(move.id)
        # Apply dynamic routing on next waiting moves in the chain
        self.browse(next_move_in_chain_ids).filtered(
            lambda r: r.state == "waiting"
        )._chain_apply_routing()

    def _group_by_common_orig_moves(self):
        """Group the moves that share origin moves.

        Destination moves chained to the same origin moves must have their
        need pooled together (e.g. several deliveries re-supplied by the same
        re-routed pick), while unrelated moves must not influence each other.
        """
        parent = {move.id: move.id for move in self}

        def find(move_id):
            """Return the representative of the group the move belongs to.

            Follows the chain of parents up to the root of the group.
            """
            while parent[move_id] != move_id:
                parent[move_id] = parent[parent[move_id]]
                move_id = parent[move_id]
            return move_id

        group_by_orig = {}
        for move in self:
            for orig_move in move.move_orig_ids:
                if orig_move.id in group_by_orig:
                    root_a, root_b = find(move.id), find(group_by_orig[orig_move.id])
                    if root_a != root_b:
                        parent[root_a] = root_b
                else:
                    group_by_orig[orig_move.id] = move.id
        groups = defaultdict(self.browse)
        for move in self:
            groups[find(move.id)] |= move
        return groups.values()

    @api.model
    def _apply_routing_rule_push(self, routing_details):
        """Apply push dynamic routing

        When a move has a dynamic routing configured on its location and the
        destination of the move does not match the destination of the routing,
        this method updates the move's destination and it's picking type with
        the routing ones and creates a new chained move after it.
        """
        pickings_to_check_for_emptiness = self.env["stock.picking"]
        push_moves = self.browse()
        for move, move_routing_details in routing_details.items():
            routing_rule = move_routing_details.rule
            push_moves |= move
            # Add the routing rule to the context for stock_dynamic_routing_delivery
            move = move.with_context(__routing_rule=routing_rule)

            if move.location_dest_id == routing_rule.location_src_id:
                # the routing rule has already been applied and added a new
                # routing move after this one
                continue

            if move.location_id._child_of(routing_rule.location_src_id):
                # The source is already correct (or more precise than the routing),
                # but we still want to classify the move in the routing's picking
                # type.
                # If the source location of the move is a child of the routing's
                # source location, we don't need to change it.
                picking = move.picking_id
                move._routing_push_switch_picking_type(routing_rule)
                pickings_to_check_for_emptiness |= picking
            else:
                # Fall here when the source location is unrelated to the
                # routing's one. Redirect the move and move line to go through
                # the routing and add a new move after it to reach the
                # destination of the routing.
                move._routing_push_insert_move(
                    routing_rule, move_routing_details.push_original_destination
                )

        pickings_to_check_for_emptiness._dynamic_routing_handle_empty()
        return push_moves

    def _routing_push_switch_picking_type(self, routing_rule):
        """Switch the picking type of the move in place

        In this case, do not insert a new move but only change the picking type
        and reassign to a picking, so the move will be included in a transfer
        of the same type or a new transfer will be created.
        """
        self.picking_type_id = routing_rule.picking_type_id
        self._assign_picking()

    def _routing_push_insert_move(self, routing_rule, destination):
        """Change destination of the current move and add a move after it

        The routing rules are applied on the move after its destination has
        been changed in case it would need again a new move or a switch of
        picking type.

        When the new move is the one that triggered the routing in the first
        place (put-away assigned in the final Bin for instance), the initial
        destination of the original move line is kept so we are sure the move
        goes to the correct place. For all other moves, the destination is the
        one of the picking type to respect the locations chain.
        """
        # Do not compute putaway for the new move location dest by first
        # setting the new location on the move line because the putaway will
        # not consider the package
        self.move_line_ids.location_dest_id = routing_rule.location_src_id
        self.location_dest_id = routing_rule.location_src_id
        # Recompute putaway considering the package if any
        self.move_line_ids._apply_putaway_strategy()
        routing_move = self._insert_routing_moves(
            routing_rule.picking_type_id,
            routing_rule.location_src_id,
            # destination should be set only for the initial move, which
            # was the destination location of the stock.move.line generated
            # for the initial move (by a put-away rule for instance).
            destination or routing_rule.location_dest_id,
        )
        routing_move._assign_picking()
        # recursively apply chain in case we have several routing steps (since
        # the destination of the move has changed, a new push rule may apply)
        self._chain_apply_routing()

    def _insert_routing_moves(self, picking_type, location, destination):
        """Create a chained move for a routing rule"""
        self.ensure_one()
        _logger.debug(
            f"- changed with inserted move from {location.display_name} to "
            f"{destination.display_name}"
        )
        dest_moves = self.move_dest_ids
        # Insert move between the source and destination for the new
        # operation
        routing_move_values = self._prepare_routing_move_values(
            picking_type, location, destination
        )
        routing_move = self.copy(routing_move_values)
        # force picking_type since it's a computed field from the stock_picking
        # and the copy method will assign the one from the original move
        routing_move.picking_type_id = picking_type

        # modify the chain to include the new move
        self.write(
            {"move_dest_ids": [(3, m.id) for m in dest_moves] + [(4, routing_move.id)]}
        )
        if dest_moves:
            dest_moves.write({"move_orig_ids": [(3, self.id), (4, routing_move.id)]})
        routing_move._action_confirm(merge=False)
        return routing_move

    def _prepare_routing_move_values(self, picking_type, source, destination):
        return {
            "location_id": source.id,
            "location_dest_id": destination.id,
            "state": "waiting",
            "picking_type_id": picking_type.id,
            # copy=False was missing on this field up to
            # https://github.com/odoo/odoo/commit/ecf726ae
            # to be on the safe side, force it to False
            "package_level_id": False,
            # A routing move is always in MTO
            "procure_method": "make_to_order",
        }

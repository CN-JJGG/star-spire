"""Battle-only checkpoint rewards and durable victory submission for the desktop."""
import asyncio
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from queue import Queue

from NetUtils import ClientStatus
from websockets.exceptions import ConnectionClosed

KEY = "pending_battle_victory"
ABSENT = object()


def merge(before, after, current):
    if before == after:
        return current
    if isinstance(after, dict) and isinstance(current, dict) and (before is ABSENT or isinstance(before, dict)):
        before = {} if before is ABSENT else before
        for key in before.keys() | after.keys():
            value = merge(before.get(key, ABSENT), after.get(key, ABSENT), current.get(key, ABSENT))
            if value is ABSENT:
                current.pop(key, None)
            else:
                current[key] = value
        return current
    if isinstance(before, int) and type(before) is type(after) is type(current) is int:
        return current + after - before
    if isinstance(before, list) and isinstance(after, list) and isinstance(current, list) and after[:len(before)] == before:
        return current + deepcopy(after[len(before):])
    if current != before and current != after:
        raise ValueError("Checkpoint state changed during the battle")
    return ABSENT if after is ABSENT else deepcopy(after)


class Attempt:
    def __init__(self):
        self.locations = set()
        self.base = self.local = self.last_saved = None
        self.announcements = Queue()

    def bookmark(self):
        return frozenset(self.locations), deepcopy(self.local)

    @contextmanager
    def scope(self, rules, ctx):
        from slay_performance import invalidate
        saved = rules.state(ctx)
        if self.base is None:
            self.base = deepcopy(saved)
            self.local = deepcopy(saved)
        elif saved is not self.last_saved:
            self.local = merge(self.base, self.local, deepcopy(saved))
            self.base = deepcopy(saved)
        self.last_saved = saved
        items = ctx.items_received
        announcements = ctx.announcements
        scouts = getattr(ctx, "slay_last_ap_scouts", {}) | ctx.locations_info
        slot = ctx.slot if ctx.slot is not None else getattr(ctx, "slay_last_ap_slot", None)
        baseline = items if getattr(ctx, "slay_ap_items_ready", True) else getattr(ctx, "slay_last_ap_items", items)
        received = {item.location for item in baseline}
        ctx.slay_state = self.local
        ctx.items_received = baseline + [item for loc in sorted(self.locations - received)
                                         if (item := scouts.get(loc)) is not None and item.player == slot]
        ctx.announcements = self.announcements
        ctx.slay_checkpoint_preview = True
        invalidate(ctx)
        try:
            yield
        finally:
            self.local = ctx.slay_state
            ctx.slay_state, ctx.items_received, ctx.announcements = saved, items, announcements
            ctx.slay_checkpoint_preview = False
            invalidate(ctx)

    def observe(self, rules, ctx, mid, locations):
        fresh = set(locations) - self.locations - ctx.checked_locations
        fresh.intersection_update(ctx.locations_for_mission_id(mid))
        if not fresh:
            return
        with self.scope(rules, ctx):
            reserve(rules, ctx, mid, fresh)
        self.locations.update(fresh)
        rules._request_live_item_refresh(ctx)


def battle_view(rules, bot):
    attempt = getattr(bot, "slay_checkpoint_attempt", None)
    if attempt is not None and attempt.locations and not bot.mission_completed:
        return attempt.scope(rules, bot.ctx)
    return nullcontext()


def reserve(rules, ctx, mid, locations):
    mode = ctx.slay_config.get("game_mode")
    if mode == "expedition":
        from slay_expedition import checkpoint
        checkpoint(ctx, mid, locations)
    elif mode == "adventure":
        from slay_checkpoint_cards import standard_checks
        standard_checks(rules, ctx, mid, locations)


def is_goal(rules, ctx, mid, locations):
    return (not rules.endless_mode(ctx) and mid in ctx.final_mission_ids
            and set(ctx.final_locations) <= ctx.checked_locations | set(locations))


def pending(rules, ctx):
    return rules.state(ctx).get("rooms", {}).get(KEY)


def recover_interrupted_battle(rules, ctx):
    """A loaded journey is never in a battle; an unfinished committed node is a failed attempt.

    `chosen` keeps the last committed battle node, while ``ctx.slay_battle_failed``
    was process-local and vanished on restart. Restore it from durable state so the
    level stays skippable and does not hold the facility/shop lock forever.
    """
    if not rules.enabled(ctx) or not rules.state_ready(ctx):
        return None
    if pending(rules, ctx) is not None:
        return None
    task = getattr(ctx, "sc2_run_task", None)
    if task is not None and not task.done():
        return None
    path = rules.chosen_path(ctx)
    if not path:
        return None
    mid = int(path[-1])
    if ctx.is_mission_completed(mid):
        return None
    if ((rules.node(ctx, mid) or {}).get("room_type") or "battle") != "battle":
        return None
    if mid not in rules.current_frontier(ctx):
        return None
    ctx.slay_battle_failed = mid
    return mid


def failed_mission(rules, ctx):
    """The level whose last attempt ended without a victory, while it stays skippable.

    `ctx.slay_battle_failed` is written by the desktop session when a launch returns
    (defeat, an unexpected SC2 exit, or a launch error), and restored from durable
    state when a saved journey is loaded. Settling or replaying the level clears it,
    so the route stays the single source of truth.
    """
    mid = getattr(ctx, "slay_battle_failed", None)
    if type(mid) is not int or pending(rules, ctx) is not None or ctx.is_mission_completed(mid):
        return None
    if (mid not in ctx.mission_id_to_location_ids or mid not in rules.current_frontier(ctx)
            or ((rules.node(ctx, mid) or {}).get("room_type") or "battle") != "battle"
            or not rules.can_launch(ctx, mid)):
        return None
    return mid


def skip_target(rules, ctx, mid, floor_token):
    """Shared precondition for writing a battle off without playing it."""
    floor = rules.state(ctx).get("endless", {}).get("floor", -1)
    if (type(mid) is not int or type(floor_token) is not int or floor_token != floor
            or pending(rules, ctx) is not None
            or (ctx.sc2_run_task is not None and not ctx.sc2_run_task.done())
            or mid not in ctx.mission_id_to_location_ids or mid not in rules.current_frontier(ctx)
            or ((rules.node(ctx, mid) or {}).get("room_type") or "battle") != "battle"
            or not rules.can_launch(ctx, mid)):
        return None, "当前无法跳过这场战斗。"
    if ctx.slot is None or not ctx.server or not ctx.server.socket.open:
        return None, "旅程尚未连接，请在连接恢复后重试。"
    from worlds.sc2.client import get_location_id
    locations = set(ctx.locations_for_mission_id(mid)) & set(ctx.server_locations)
    if get_location_id(mid, 0) not in locations:
        return None, "本关的检查点尚未同步，请在连接恢复后重试。"
    return (floor, locations), ""


def commit_skip(rules, ctx, mid, floor, locations, *, perfect):
    """Freeze the mission as written off. `perfect` pays every checkpoint and bounty."""
    if not rules.commit_mission(ctx, mid):
        return "路线已变化，请重新选择关卡。"
    prepare(rules, ctx, mid, floor, locations, is_goal(rules, ctx, mid, locations),
            played=False, developer_victory=perfect, rewarded=perfect)
    return ""


def prepare_perfect(rules, ctx, mid, floor_token):
    """Commit the actual route and freeze the full registered mission, never another floor."""
    if not (ctx.slay_config.get("developer_skip_battles") is True or rules.state(ctx).get("auto_victory_next")):
        return "当前无法跳过这场战斗。"
    target, message = skip_target(rules, ctx, mid, floor_token)
    if target is None:
        return message
    floor, locations = target
    return commit_skip(rules, ctx, mid, floor, locations, perfect=True)


def prepare_retreat(rules, ctx, mid, floor_token, *, reward):
    """Write off a battle that ended without a victory.

    `reward=True` settles it as a perfect victory (every registered checkpoint and
    accepted bounty, exactly like the /victory command). `reward=False` only checks
    the victory location the route needs to advance and pays nothing for the level.
    """
    if failed_mission(rules, ctx) != mid:
        return "当前没有需要放弃的关卡。"
    target, message = skip_target(rules, ctx, mid, floor_token)
    if target is None:
        return message
    floor, locations = target
    if not reward:
        # Advancing the route needs the victory check and nothing else.
        from worlds.sc2.client import get_location_id
        locations = {get_location_id(mid, 0)}
    return commit_skip(rules, ctx, mid, floor, locations, perfect=reward)


async def submit_perfect(rules, ctx):
    if getattr(ctx, "slay_settle_victory", None):
        return await ctx.slay_settle_victory()
    # Standalone AP clients have no desktop save callback. Still wait for AP checks.
    async def acknowledged(**kwargs):
        pass
    return await settle(rules, ctx, acknowledged)


def prepare(rules, ctx, mid, floor, locations, goal, *, attempt=None, played=True, developer_victory=False,
            rewarded=True):
    from slay_expedition import transaction
    row = dict(mid=mid, floor=floor, locations=sorted(set(locations) & set(ctx.server_locations)),
               goal=goal, played=played)
    if not rewarded:
        # Written off without pay: the level's credits and checkpoint rewards stay unclaimed.
        row["rewarded"] = False
    old = pending(rules, ctx)
    if old is not None:
        if (old['mid'], old['floor']) != (mid, floor):
            raise ValueError("Another battle victory is awaiting confirmation")
        return

    # Freeze confirmed uses before AP synchronization; the Bank may change on reconnect.
    gear = rules.state(ctx).get("rooms", {}).get("expedition", {}).get("gear", {})
    if played and gear.get("combat_attempt") == [int(mid), floor if rules.endless_mode(ctx) else None]:
        rules._POTION_BANK_USE_CACHE.pop(rules.test_potion_run_token(ctx), None)
        serials = {slot["serial"] for slot in gear.get("combat_slots", [])}
        row["potion_uses"] = sorted(serials.intersection(rules._potion_bank_uses(ctx)))

    attempt = attempt or Attempt()
    # Keep the winning simulation frame across AP retries and launcher restarts.
    if played and getattr(attempt, "victory_loop", 0):
        row["victory_loop"] = int(attempt.victory_loop)
    import slay_raynor_bounty as bounty
    if played and __import__('slay_kerrigan').enabled(ctx):
        row['kh_stats']=__import__('slay_kerrigan').freeze(ctx,mid)
    elif not played and developer_victory:
        # Never consult a previous SC2 Bank on a skip. Snapshot contracts before AP advances the route.
        row["developer_victory"] = True
        row["perfect"] = True
        if bounty.enabled(ctx):
            row["bounty_checks"] = {b["id"]: True for b in bounty.state(rules, ctx).get("active", ())}
    if played and bounty.enabled(ctx):
        row["bounty_checks"] = bounty.freeze_bounties(rules, ctx, row, attempt)
    with attempt.scope(rules, ctx):
        if rewarded:
            # A written-off level reserves nothing, so no checkpoint reward is granted.
            reserve(rules, ctx, mid, set(row["locations"]) - attempt.locations)
    row["before"] = {k: v for k, v in attempt.base.items() if v != attempt.local.get(k, ABSENT)}
    row["after"] = {k: v for k, v in attempt.local.items() if v != attempt.base.get(k, ABSENT)}

    def change():
        if row.get("perfect"):
            # Consume the one-shot command in the same durable write as its receipt.
            rules.state(ctx)["auto_victory_next"] = False
        rules.state(ctx).setdefault("rooms", {})[KEY] = row

    transaction(rules, ctx, change)


async def settle(rules, ctx, confirm):
    row = pending(rules, ctx)
    if row is None:
        return True
    if ctx.slot is None or not ctx.server or not ctx.server.socket.open:
        return False
    locations = set(row['locations'])
    ctx.locations_checked.update(locations)
    messages = []
    if not locations <= ctx.checked_locations:
        messages.append({"cmd": "LocationChecks", "locations": row['locations']})
    if row['goal']:
        messages.append({"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL})
    try:
        if messages:
            await ctx.send_msgs(messages)
        async with asyncio.timeout(4):
            while not locations <= ctx.checked_locations:
                if ctx.slot is None or not ctx.server or not ctx.server.socket.open:
                    return False
                await asyncio.sleep(.05)
        if not getattr(ctx, "slay_ap_items_ready", True):
            return False
        await confirm(require_goal=row['goal'])
    except (TimeoutError, OSError, ValueError, ConnectionClosed):
        return False

    from slay_adventure_shop import record_victory
    from slay_expedition import transaction

    def finish():
        from slay_performance import invalidate
        state = rules.state(ctx)
        for key in row["before"].keys() | row["after"].keys():
            value = merge(row["before"].get(key, ABSENT), row["after"].get(key, ABSENT), state.get(key, ABSENT))
            if value is ABSENT:
                state.pop(key, None)
            else:
                state[key] = value
        invalidate(ctx)
        if row.get("bounty_checks"):
            import slay_raynor_bounty as bounty
            bounty.state(rules, ctx)["victory_checks"] = row["bounty_checks"]
        if row.get("rewarded") is False:
            # Completing the node is what pays its credit_reward. Take it back in the
            # same write, so the written-off level costs the player nothing but a level.
            rooms = state.setdefault("rooms", {})
            payout = int((rules.node(ctx, row["mid"]) or {}).get("credit_reward", 0) or 0)
            if payout:
                rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - payout
            # No battle supplies, samples or relic payouts for a written-off level.
            ledger = state.setdefault("rooms", {}).setdefault("expedition", {}).setdefault(
                "battle_supplies", {"claimed": [], "offers": {}})
            skipped = ledger.setdefault("rewardless", [])
            if str(row["mid"]) not in skipped:
                skipped.append(str(row["mid"]))
        record_victory(rules, ctx, row['mid'], row['floor'], played=row['played'],
                       developer_victory=row.get("developer_victory") is True,
                       rewarded=row.get("rewarded") is not False)
        if rules.endless_mode(ctx):
            if not rules.complete_endless_mission(ctx, row['mid'], row['floor']):
                raise ValueError("Pending victory does not match the current floor")
        rules.state(ctx)["rooms"].pop(KEY)
        if not rules.endless_mode(ctx):
            # Durable node completion: the next layer opens from local state
            # even before/without AP checked-location synchronization.
            completed = rules.state(ctx)["rooms"].setdefault("completed", [])
            if str(row['mid']) not in completed:
                completed.append(str(row['mid']))
        if row['goal']:
            # Durable completion marker: a settled final battle counts as a clear
            # even when it was skipped (played=False) or its victory frame was missed.
            rules.state(ctx)["rooms"]["journey_cleared"] = True
        # Credits and the new act become visible only when the pending row is gone.
        invalidate(ctx)
        if row.get("perfect") and row.get("bounty_checks"):
            bounty.sync_victory(rules, ctx)
        __import__("slay_relic_rewards50").sync(rules, ctx)

    try:
        transaction(rules, ctx, finish)
    except OSError:
        return False
    # AP checks can already be cached while the pending row still masks this win.
    # Committing the local transaction changes completion without changing AP checks.
    ctx.slay_completed_missions_signature = None
    if row['goal']:
        ctx.finished_game = True
    return True

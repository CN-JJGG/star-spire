"""Run-scoped pickup, node and victory rewards. All mutations use the caller's save transaction."""
from slay_expedition import records
from slay_performance import invalidate
from slay_relic_expansion import rng


def _data(s, c):
    return records(s, c).setdefault("spire_rewards", {})


def _relics(s, c):
    return records(s, c).get("gear", {}).get("relics", ())


def _credit(s, c, delta):
    if delta:
        rooms = s.state(c).setdefault("rooms", {})
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + delta
        invalidate(c)


def _reroll(s, c):
    from slay_checkpoint_cards import ledger
    cards = ledger(s, c)
    cards["bonus_charges"] = int(cards.get("bonus_charges", 0)) + 1


def _support(s, c, seed, *, compensate=False):
    from slay_adventure_gear import POTION, add_gear, available_catalog
    from slay_battle_potions import commander_allows_potion, is_combat
    full = len(records(s, c)["gear"].get("support", ())) >= 6
    if compensate and full:
        # The vacuum jar awards credits directly, even when overflow would be consumed.
        _credit(s, c, 120)
        return
    pool = sorted(key for key, item in available_catalog(c, "potion").items()
                  if 2 <= int(item.get("quality", 1)) <= 3 and is_combat(key)
                  and commander_allows_potion(c, key))
    rng(s, c, seed).shuffle(pool)
    for key in pool:
        if add_gear(s, c, POTION + key):
            return
        if full:
            # Normal runs have a reserve. Nightmare consumes excess inside add_gear.
            supplies = records(s, c).setdefault("battle_supplies", {"claimed": [], "offers": {}})
            supplies.setdefault("stored_potions", {})[seed] = key
            return


def _act(s, c):
    # A shop quote can call sync many times. Only inspect the committed node
    # and its immediate successors, without rebuilding the route or changing it.
    path = s.state(c).get("chosen", ())
    if s.endless_mode(c) or not path:
        return 1
    nodes = c.slay_config.get("nodes", {})
    last = nodes.get(str(path[-1]), {})
    act = int(last.get("act") or 1)
    if c.is_mission_completed(int(path[-1])):
        for mid in last.get("next", ()):
            act = max(act, int(nodes.get(str(mid), {}).get("act") or 1))
    return act


def acquired(s, c, key):
    """Called only after a new relic has entered the inventory, including gifts."""
    from slay_relic_shop50 import acquired as market_acquired
    market_acquired(s, c, key)
    if key != "spire_14" and "spire_14" in _relics(s, c):
        _reroll(s, c)
    if key == "spire_09":
        deposit = max(0, min(200, int(s.credits(c))))
        _data(s, c).update(box_funds=deposit, box_battles=0)
        _credit(s, c, -deposit)
    elif key == "spire_12":
        _data(s, c).update(scale_act=_act(s, c), scale_battles=0, scale_win=None, scale_paid=None)
    elif key == "spire_14":
        _support(s, c, "clip")
    elif key == "spire_46":
        # A compass obtained inside a revealed event must not count that same event.
        shown = records(s, c).get("encounters", {})
        _data(s, c).update(compass_nodes=0, compass_seen=list(shown))


def _token(s, c, mid):
    if s.endless_mode(c):
        return f"{mid}:{s.state(c).get('endless', {}).get('floor', 0)}"
    return str(mid)


def _evolve_compass(s, c, mid, unknown):
    from slay_gear_rules import mechanics
    gear = records(s, c)["gear"]
    relics = gear["relics"]
    if "spire_46_plus" in relics:
        relics.remove("spire_46")
    else:
        relics[relics.index("spire_46")] = "spire_46_plus"
    ownership = gear.setdefault("relic_effect_ownership", {})
    ownership.setdefault("spire_46_plus", ownership.pop("spire_46", []))
    if not unknown:
        # The gear commit precedes prepare(). Include the fourth high-risk node.
        mission = records(s, c).get("gear_missions", {}).get(str(mid), {})
        for entry in mission.get("sources", ()):
            if entry["name"] == "relic::spire_46":
                entry.update(name="relic::spire_46_plus", mechanics=mechanics("spire_46_plus"))
    invalidate(c)


def enter(s, c, mid, *, unknown=False):
    """Only the committed node (or a revealed encounter) counts, never a hover."""
    keys = _relics(s, c)
    if "spire_46" not in keys and (unknown or "spire_07" not in keys):
        return False
    if not unknown and not (s.node(c, mid) or {}).get("high_risk"):
        return False
    data, token = _data(s, c), _token(s, c, mid)
    changed = False
    if not unknown and "spire_07" in keys and data.get("map_entry") != token:
        data["map_entry"] = token
        _credit(s, c, 110)
        changed = True
    if "spire_46" in keys and token not in data.setdefault("compass_seen", []):
        data["compass_seen"].append(token)
        data["compass_nodes"] = int(data.get("compass_nodes", 0)) + 1
        if data["compass_nodes"] >= 4:
            _evolve_compass(s, c, mid, unknown)
            data.pop("compass_seen", None)
        changed = True
    return changed


def enter_revealed(s, c, mid):
    # Tassadar's vision routes a mystery straight to cache or event handling.
    # Count the original node when the player commits, never on event preview.
    source = c.slay_config.get("nodes", {}).get(str(mid), {})
    if source.get("room_type") in ("merchant", "mystery"):
        enter(s, c, mid, unknown=True)


def _spent(s, c):
    return int(s.state(c).get("rooms", {}).get("checkpoint_cards", {}).get("spent", 0))


def prepare(s, c, mid):
    enter(s, c, mid)
    if "spire_22" in _relics(s, c) or "spire_13" in _relics(s, c):
        _data(s, c)["rerolls_at_launch"] = _spent(s, c)


def _lock_draw(s, c, mid, node, data, rerolls):
    import slay_checkpoint_cards as cards
    if data.get("lock_cooldown", 0):
        data["lock_cooldown"] -= 1
        return
    if rerolls or cards.limit_reached(s, c, mid) or not cards.pool(s, c):
        return
    # Like Dehaka's sequence bonus, a non-victory postbattle row uses the
    # regular technology/organ picker, including its Nightmare choice count.
    missions = cards.ledger(s, c)["missions"]
    loc = -1_000_000_000 - len(missions)
    while str(loc) in missions:
        loc -= 1
    boosted = node.get("high_risk") or node.get("boss") or node.get("act") == 4
    missions[str(loc)] = dict(loc=loc, mid=mid, victory=False, postbattle=True,
                              base=2 if boosted else 1, pending_deal=True)
    data["lock_cooldown"] = 2
    _credit(s, c, 50)


def _scale_reward(s, c, data):
    from slay_adventure_gear import RELIC, add_gear
    from slay_relic_rewards import pool
    data["scale_rewards"] = int(data.get("scale_rewards", 0)) + 1
    if s.credits(c) > 600:
        candidates = pool(s, c, quality=3) or pool(s, c, quality=2)
        rng(s, c, f"scale:{data['scale_rewards']}").shuffle(candidates)
        for key in candidates:
            if add_gear(s, c, RELIC + key):
                return
    # The cash alternative also covers depleted rare and uncommon pools.
    _credit(s, c, 325)


def sync(s, c):
    """Finish balance-dependent payouts after AP unmasks the win, once only."""
    rooms = s.state(c).get("rooms", {})
    data = rooms.get("expedition", {}).get("spire_rewards", {})
    if not data or rooms.get("pending_battle_victory"):
        return False
    changed = False
    if data.pop("late_win", False):
        _credit(s, c, -min(50, max(0, int(s.credits(c)))))
        changed = True
    if "spire_12" in _relics(s, c):
        act = _act(s, c)
        entered = act > data.get("scale_act", act)
        if entered or data.get("scale_battles", 0) >= 4:
            data.update(scale_act=act, scale_battles=0)
            # Old clients can advance the frontier one tick after their fourth win.
            if data.get("scale_win") is None or data["scale_win"] != data.get("scale_paid"):
                data["scale_paid"] = data.get("scale_win")
                _scale_reward(s, c, data)
            changed = True
    return changed


def victory(s, c, mid, token, *, played=True, developer_victory=False, used_support=False, victory_loop=0):
    """Called once by record_victory inside its deduplicated victory receipt."""
    from slay_relic_expansion import settle50
    from slay_relic_shop50 import refreshed, settle_lamp
    keys = set(_relics(s, c))
    if not any(key.startswith("spire_") for key in keys):
        if "spire_market" in records(s, c):
            settle_lamp(s, c)
        return
    data = _data(s, c)
    pending = s.state(c).get("rooms", {}).get("pending_battle_victory") or {}
    spent = _spent(s, c)
    rerolls = max(0, spent - data.pop("rerolls_at_launch", spent))
    if pending.get("mid") == mid:
        used_support = used_support or bool(pending.get("potion_uses"))
        victory_loop = pending.get("victory_loop", 0)
    settle50(s, c, mid, rerolls)
    no_refresh = "spire_06" in keys and not refreshed(s, c)
    settle_lamp(s, c)
    node = s.node(c, mid) or {}
    if node.get("room_type"):
        return
    if "spire_02" in keys and not (node.get("high_risk") or node.get("boss") or node.get("act") == 4):
        data["stamps"] = (int(data.get("stamps", 0)) + 1) % 3
        if not data["stamps"]:
            _credit(s, c, 160)
    if no_refresh:
        _credit(s, c, 65)
    if "spire_07" in keys and node.get("high_risk"):
        _reroll(s, c)
    if "spire_09" in keys and data.get("box_battles", 4) < 4:
        data["box_battles"] += 1
        data["box_funds"] += 80
        if data["box_battles"] == 4:
            _credit(s, c, data["box_funds"])
            data["box_funds"] = 0
    if "spire_12" in keys:
        data["scale_battles"] = int(data.get("scale_battles", 0)) + 1
        data["scale_win"] = token
    if "spire_19" in keys and not used_support:
        _support(s, c, "vacuum:" + token, compensate=True)
    if "spire_22" in keys:
        _lock_draw(s, c, mid, node, data, rerolls)
    if "spire_47" in keys and played and not developer_victory and victory_loop > 0:
        # The campaign simulation clock runs 16 loops per game second.
        if victory_loop <= 15 * 60 * 16:
            _credit(s, c, 200)
        elif victory_loop > 20 * 60 * 16:
            data["late_win"] = True
    sync(s, c)

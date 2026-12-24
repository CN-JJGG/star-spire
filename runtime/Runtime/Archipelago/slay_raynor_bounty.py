"""Raynor Bounty Board: random tiered contracts, boss hunts, penalties, and Bank settlement."""
import random
import slay_raynor_bar as bar
from slay_expedition import records, transaction

# Boss index table shared with APRogueRaynorBounty.galaxy (index -> (tier, unit_link, zh_name, en_name))
BOSS_TABLE = (
    (1, "AP_HammerSecurity", "铁腕巴克", "Ironarm Buck"),
    (1, "AP_DevilDog", "血指老猎人", "Bloodfinger Hunter"),
    (1, "AP_Hydralisk", "剧毒蛇眼", "Venom Snake-Eye"),
    (1, "AP_SpartanCompany", "黑帮打手·大锤", "Enforcer Sledge"),
    (2, "APRogueMercRI13", "失控电球·蓝胖子", "Rogue Archon"),
    (2, "AP_DuskWing", "腐败毒牙", "Rotfang"),
    (2, "AP_RG_HERCMengsk", "荒原游侠·麦克雷", "Wasteland McCree"),
    (2, "AP_RG_WarhoundMengsk", "暴走保安队长", "Rampaging Warden"),
    (3, "AP_ColossusTaldarim", "大树守卫·光束版", "Tree Sentinel MK-II"),
    (3, "AP_ThorMengsk", "铁驭泰坦·BT", "Titan BT-7274"),
    (3, "AP_Ultralisk", "红狮子·拉塔恩", "Starscourge Radahn"),
    (3, "AP_SiegeBreaker", "焚世长脚怪", "Worldburner Strider"),
    (4, "AP_ThorMengsk", "铁男·莫德凯撒", "Iron Revenant"),
    (4, "AP_Ultralisk", "暴君哥斯拉", "Tyrant Godzilla"),
    (4, "AP_ImmortalTaldarim", "深渊漫步者·亚尔特留斯", "Abysswalker Artorias"),
    (4, "AP_ColossusTaldarim", "无名王者", "Nameless King"),
    (5, "AP_Battlecruiser", "星际海盗·杰克船长", "Captain Jack's Flagship"),
    (5, "AP_Battlecruiser", "黑曜石·大和号", "Obsidian Yamato"),
    (5, "AP_CarrierTaldarim", "薪王化身", "Soul of Cinder"),
    (5, "AP_HotSLeviathan", "古龙·米狄尔", "Darkeater Midir"),
    (5, "AP_SOAMothershipv4", "女武神·玛莲妮亚", "Malenia, Blade of Void"),
)

PENALTIES = {1: 50, 2: 90, 3: 140, 4: 200, 5: 280}
CANCEL_FEES = {1: 80, 2: 150, 3: 240, 4: 350, 5: 500}
CREDIT_REWARDS = {1: 150, 2: 260, 3: 400, 4: 500, 5: 650}
REFRESH_COST = 100

KIND_CODES = {
    "speedrun": 1,
    "kill_any": 2,
    "kill_armored": 3,
    "kill_structure": 4,
    "collect_minerals": 5,
    "max_losses": 6,
    "boss_hunt": 7, "kill_air": 8, "kill_light": 9,
    "factor": 10, "train": 11, "potions": 12, "shopping": 13,
    "all_bonus": 14, "timed_bonus": 15, "gas": 16,
}


def enabled(ctx):
    cfg = getattr(ctx, "slay_config", {}) or {}
    return bool(cfg.get("commander_mode") and cfg.get("commander_id") == "raynor")


def state(s, ctx):
    d = records(s, ctx).setdefault("raynor_bounty", {})
    bar.migrate(d)
    return d


def max_active(s, ctx):
    # Default 2 active bounties; expandable to 5 via future relics/techs.
    d = state(s, ctx)
    return max(2, min(5, int(d.get("max_slots", 2))))


def _tier_weights(wins):
    if wins <= 3:
        return [(1, 37), (2, 37), (3, 20), (4, 5), (5, 1)]
    if wins <= 8:
        return [(1, 18), (2, 31), (3, 33), (4, 13), (5, 5)]
    return [(1, 10), (2, 23), (3, 35), (4, 22), (5, 10)]


def _pick_tier(rng, wins):
    weights = _tier_weights(wins)
    total = sum(w for _, w in weights)
    r = rng.randrange(total)
    acc = 0
    for tier, w in weights:
        acc += w
        if r < acc:
            return tier
    return 1


def _build_reward(s, ctx, rng, tier):
    # Choose reward type appropriate for tier
    if tier == 1:
        rtype = rng.choice(["credits", "credits", "support"])
    elif tier == 2:
        rtype = rng.choice(["credits", "unit", "relic", "support"])
    elif tier == 3:
        rtype = rng.choice(["credits", "merc_perm", "relic", "unit"])
    elif tier == 4:
        rtype = rng.choice(["credits", "merc_perm", "relic"])
    else:
        rtype = rng.choice(["credits", "hyperion", "relic", "merc_perm"])

    if rtype == "hyperion":
        return {"kind": "hyperion", "label": "休伯利安呼叫器 + 150 军费", "credits": 150}
    if rtype == "support":
        return {"kind": "support", "label": "随机支援消耗品 + 80 军费", "credits": 80}
    if rtype == "unit":
        return {"kind": "unit", "label": "随机人类单位（若集齐改发军费）", "credits": CREDIT_REWARDS[tier]}
    if rtype == "merc_perm":
        return {"kind": "merc_perm", "label": "随机佣兵部署权限（若集齐改发军费）", "credits": CREDIT_REWARDS[tier] + 100}
    if rtype == "relic":
        q_map = {1: 1, 2: 1, 3: 2, 4: 3, 5: 4}
        q_name = {1: "普通", 2: "精良", 3: "稀有", 4: "史诗"}
        q = q_map[tier]
        return {"kind": "relic", "quality": q, "label": f"随机{q_name[q]}遗物", "credits": CREDIT_REWARDS[tier]}
    return {"kind": "credits", "label": f"{CREDIT_REWARDS[tier]} 军费", "credits": CREDIT_REWARDS[tier]}


# Local checkpoint IDs linked to Secondary / Extra objectives in the campaign
# scripts. Primary progress, challenge and mastery checks do not count.
SIDE_CHECKS = {
    "ap_back_in_the_saddle": (2, 3),
    "ap_conviction": (1, 2),
    "ap_death_from_above": (1, 2, 3, 4, 5),
    "ap_domination": (1, 2, 3, 4, 5, 6, 7, 8, 9),
    "ap_enemy_within": (1, 3, 4),
    "ap_fire_in_the_sky": (1, 2, 3, 5, 6, 7, 8, 9),
    "ap_hand_of_darkness": (1, 2),
    "ap_harvest_of_screams": (2, 3, 8),
    "ap_infested": (1, 2, 3, 7, 8, 9, 10, 11),
    "ap_lab_rat": (2, 3, 4),
    "ap_old_soldiers": (1, 2, 6, 7),
    "ap_phantoms_of_the_void": (1, 2, 3),
    "ap_planetfall": (1, 2, 3, 9, 10, 11, 12),
    "ap_rendezvous": (1, 2, 3),
    "ap_shoot_the_messenger": (1, 2, 3, 5, 6, 7, 8, 9),
    "ap_supreme": (1, 2, 3, 4),
    "ap_the_crucible": (1,),
    "ap_the_reckoning": (1, 2, 3, 4),
    "ap_waking_the_ancient": (1, 2, 3),
    "ap_with_friends_like_these": (1, 2, 3, 4),
    "ap_amon_s_reach": (1, 2, 3),
    "ap_brothers_in_arms": (1, 2, 3, 4, 5),
    "ap_dark_whispers": (3, 4),
    "ap_evil_awoken": (3, 4, 5),
    "ap_for_aiur": (1, 2, 3, 4),
    "ap_forbidden_weapon": (1, 2, 3, 4),
    "ap_ghosts_in_the_fog": (1, 2, 3),
    "ap_harbinger_of_oblivion": (6, 7, 8),
    "ap_into_the_void": (2, 3, 4, 5),
    "ap_last_stand": (5,),
    "ap_purification": (13,),
    "ap_rak_shir": (1, 2, 3, 4),
    "ap_sky_shield": (1, 2, 3, 9, 10),
    "ap_steps_of_the_rite": (6, 7),
    "ap_templar_s_charge": (4, 5),
    "ap_temple_of_unification": (6,),
    "ap_the_essence_of_eternity": (2, 3, 4, 5),
    "ap_the_growing_shadow": (1, 2, 3),
    "ap_the_host": (6, 7, 8),
    "ap_the_infinite_cycle": (3, 4, 5),
    "ap_the_spear_of_adun": (1, 2, 3),
    "ap_unsealing_the_past": (6, 7),
    "ap_dark_skies": (4,),
    "ap_end_game": (2, 3, 4, 5),
    "ap_enemy_intelligence": (7,),
    "ap_flashpoint": (5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15),
    "ap_in_the_enemy_s_shadow": (1, 2, 6, 7, 8, 9, 10, 11, 12, 13),
    "ap_night_terrors": (6, 7, 8, 9, 10),
    "ap_sudden_strike": (1, 2, 3, 4),
    "ap_the_escape": (3, 4, 5),
    "ap_trouble_in_paradise": (1, 2, 3, 4, 5, 6, 11),
    "ap_a_sinister_turn": (1, 2, 3, 4, 6),
    "ap_belly_of_the_beast": (4, 5, 6),
    "ap_breakout": (1, 2, 3, 4),
    "ap_cutthroat": (2, 3, 4, 5, 6, 7),
    "ap_devils_playground": (1, 2, 3, 4, 5, 6, 7),
    "ap_echoes_of_the_future": (1, 2),
    "ap_engine_of_destruction": (3, 4, 5),
    "ap_evacuation": (1, 2, 3, 5),
    "ap_gates_of_hell": (2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "ap_ghost_of_a_chance": (3, 4, 5),
    "ap_havens_fall": (9, 10, 11),
    "ap_in_utter_darkness": (1,),
    "ap_liberation_day": (1, 2, 3, 4, 5, 6, 7, 8),
    "ap_maw_of_the_void": (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13),
    "ap_media_blitz": (4, 5, 6, 7),
    "ap_outbreak": (1, 2, 3, 4, 5, 6, 7),
    "ap_piercing_the_shroud": (1, 2, 3, 4, 5, 7, 8, 9),
    "ap_safe_haven": (4, 5, 6),
    "ap_shatter_the_sky": (5, 6, 7, 8),
    "ap_smash_and_grab": (1, 2, 3, 4, 5, 6),
    "ap_supernova": (1, 2, 3, 4, 6, 7),
    "ap_the_dig": (1, 2, 3),
    "ap_the_great_train_robbery": (1, 2, 3, 4, 5, 6, 7, 8, 9),
    "ap_the_moebius_factor": (3, 4, 5, 6, 7, 8),
    "ap_the_outlaws": (1, 2, 3, 4),
    "ap_welcome_to_the_jungle": (1, 2, 3, 4),
    "ap_whispers_of_doom": (1, 2, 3),
    "ap_zero_hour": (1, 2, 3),
}


def _sides(ctx, mid):
    from worlds.sc2.mission_tables import lookup_id_to_mission
    mission = lookup_id_to_mission.get(mid)
    enabled_ids = getattr(ctx, "mission_id_to_location_ids", {}).get(mid, ())
    return [n for n in SIDE_CHECKS.get(getattr(mission, "map_file", ""), ()) if n in enabled_ids]


from slay_coop_mutators import MUTATORS as _COOP
_CONTRACT_FACTORS = {r[0]: (r[3], r[6]) for r in _COOP if r[0] in {
    "coop_barrier", "coop_concussive", "coop_side_step", "coop_life_leech",
    "coop_fear", "coop_avenger", "coop_diffusion", "coop_silence"}}


def _factor_desc(effect):
    name, detail = _CONTRACT_FACTORS[effect]
    return f"下一战额外启用「{name}」并获胜。{detail} 未达成则扣款并结束合同。"


def contract_effects(run, ctx):
    if enabled(ctx):
        for b in run.get("rooms", {}).get("expedition", {}).get("raynor_bounty", {}).get("active", ()):
            if b.get("kind") == "factor" and b.get("additional") and b.get("effect") in _CONTRACT_FACTORS:
                yield b["effect"]


def _offers(s, ctx):
    from worlds.sc2.client import get_location_id
    from worlds.sc2.locations import DEFAULT_LOCATION_LIST
    from slay_zhcn import tr
    effects, sides = set(_CONTRACT_FACTORS), []
    found = False
    names = {loc.code: loc.name.split(": ",1)[-1] for loc in DEFAULT_LOCATION_LIST}
    for mid in s.current_frontier(ctx):
        if (s.node(ctx, mid) or {}).get("room_type"):
            continue
        found = True
        effects.difference_update((s.node(ctx, mid) or {}).get("mutators", ()))
        effects.difference_update(s._effective_mutations(ctx, mid))
        effects = {e for e in effects if s._mutation_allowed_for_mission(ctx, mid, e)}
        for n in _sides(ctx, mid):
            name = names.get(get_location_id(mid,n))
            if name:
                sides.append((mid, n, tr(name)))
    return sorted(effects) if found else [], sorted(sides)


def _make_bounty(s, ctx, rng, bid, tier, used_kinds, offers=((), ())):
    kinds = ["kill_air", "kill_light", "boss_hunt", "kill_any", "kill_armored", "kill_structure", "collect_minerals", "max_losses", "speedrun"]
    effects, sides = offers
    kinds.extend(["train","potions","shopping","gas"])
    if effects:
        kinds.append("factor")
    if sides:
        kinds.extend(["all_bonus","timed_bonus"])
    pool = [k for k in kinds if k not in used_kinds] or kinds
    # Bias toward boss_hunt so players regularly see fun boss bounties
    if "boss_hunt" in pool and rng.randrange(100) < 35:
        kind = "boss_hunt"
    else:
        kind = rng.choice(pool)
    used_kinds.add(kind)

    boss_idx = -1
    unit_link = ""
    params = {}
    if kind == "factor":
        params["additional"] = True
        params["effect"] = rng.choice(effects)
        title, target = "险境求胜", 1
        desc = _factor_desc(params["effect"])
    elif kind == "train":
        title, target = "扩军备战", (15,30,50,75,100)[tier-1]
        desc = f"本关至少训练 {target} 个单位。召唤和增援不计入。"
    elif kind == "potions":
        title, target = "有限补给", 6-tier
        desc = f"本关使用的消耗品少于 {target} 件，包含战前生效的消耗品和局内支援。"
    elif kind == "shopping":
        title, target = "节制采购", 6-tier
        desc = f"本层购买商店物品少于 {target} 件，接取前也计入。佣兵和酒馆不计入。"
    elif kind == "gas":
        title, target = "节气作战", (6000,4000,2500,1500,750)[tier-1]
        desc = f"本关累计消耗瓦斯不超过 {target}。"
    elif kind == "all_bonus":
        title, target = "事无巨细", 1
        desc = "完成本关所有奖励目标的检查点。无支线时顺延，不扣军费。"
    elif kind == "timed_bonus":
        from worlds.sc2.mission_tables import lookup_id_to_mission
        from slay_zhcn import tr
        mid, local, label = rng.choice(sides)
        params.update(mission=mid, objective=local)
        title, target = "争分夺秒", (30,25,20,16,12)[tier-1]*60
        desc = f"在《{tr(lookup_id_to_mission[mid].mission_name)}》开战 {target//60} 分钟内完成「{label}」。选择其他关卡时失效，不扣军费。"
    elif kind == "speedrun":
        mins = {1: 16, 2: 13, 3: 10, 4: 8, 5: 6}[tier]
        target = mins * 60
        title = f"闪电突袭（{mins}分钟）"
        desc = f"在 {mins} 分钟内赢得下一场战斗。"
    elif kind in ("kill_air", "kill_light"):
        air = kind == "kill_air"
        target = ([4, 8, 12, 18, 25] if air else [15, 30, 45, 65, 90])[tier-1]
        title = "净空行动" if air else "清扫前线"
        desc = f"在下一场战斗中击杀 {target} 个敌方{'空中' if air else '轻甲'}非建筑单位。"
    elif kind == "kill_any":
        target = {1: 80, 2: 150, 3: 240, 4: 350, 5: 500}[tier]
        title = f"战场清剿（{target}杀）"
        desc = f"在下一场战斗中累计击杀 {target} 个敌方单位。"
    elif kind == "kill_armored":
        target = {1: 15, 2: 30, 3: 50, 4: 75, 5: 110}[tier]
        title = f"破甲猎手（{target}重甲）"
        desc = f"在下一场战斗中击杀 {target} 个敌方重甲单位。"
    elif kind == "kill_structure":
        target = {1: 10, 2: 20, 3: 35, 4: 50, 5: 70}[tier]
        title = f"拆迁大队（{target}建筑）"
        desc = f"在下一场战斗中摧毁 {target} 座敌方建筑。"
    elif kind == "collect_minerals":
        target = {1: 3000, 2: 5000, 3: 8000, 4: 11000, 5: 15000}[tier]
        title = f"黄金矿工（{target}矿）"
        desc = f"在下一场战斗中累计采集 {target} 点晶体矿。"
    elif kind == "max_losses":
        target = {1: 45, 2: 30, 3: 18, 4: 8, 5: 0}[tier]
        title = "零伤亡行动" if target == 0 else f"精锐保全（阵亡≤{target}）"
        desc = "在下一场战斗中己方战斗单位零阵亡通关。" if target == 0 else f"在下一场战斗中己方战斗单位阵亡总数不超过 {target}。"
    else:
        boss_cands = [i for i, row in enumerate(BOSS_TABLE) if row[0] == tier]
        boss_idx = rng.choice(boss_cands)
        _, unit_link, zh_name, _ = BOSS_TABLE[boss_idx]
        target = 1
        title = f"通缉：{zh_name}"
        desc = f"下一场战斗将在敌方防区刷出悬赏目标「{zh_name}」，将其击杀即可完成悬赏。"

    reward = _build_reward(s, ctx, rng, tier)
    return {
        "id": bid,

        "tier": tier,
        "kind": kind,
        "kind_code": KIND_CODES[kind],
        **params,
        "target": target,
        "boss_idx": boss_idx,
        "unit_link": unit_link,
        "title": title,
        "description": desc,
        "reward": reward,
        "penalty": PENALTIES[tier],
        "cancel_fee": CANCEL_FEES[tier],
        "penalties_paid": 0,
    }


def ensure_board(s, ctx, force_refresh=False, persist=True):
    if not enabled(ctx):
        return {}
    d = state(s, ctx)
    cycle = int(s.victory_count(ctx))
    d.setdefault("active", [])
    d.setdefault("history", [])
    count = bar.unlocked_count(s,ctx)
    for b in d["active"] + d.get("board",[]):
        if b.get("patron",count)>=count:
            b["patron"]=bar.assign(ctx,b["id"],count)
    if any(b.get("kind") == "factor" and not b.get("additional") for b in d.get("board", [])):
        d.pop("cycle", None)
    if force_refresh or d.get("cycle") != cycle or "board" not in d:
        nonce = int(d.get("refresh_nonce", 0)) + (1 if force_refresh else 0)
        rng = random.Random(f"{ctx.slay_config.get('run_seed')}:raynor-bounty:{cycle}:{nonce}")
        used_kinds = set()
        board = []
        offers = _offers(s, ctx)
        for idx in range(5 if "intel" in d.get("tech", []) else 3):
            tier = _pick_tier(rng, cycle)
            board.append(_make_bounty(s, ctx, rng, f"b:{cycle}:{nonce}:{idx}", tier, used_kinds, offers))
        patrons = list(range(count))
        rng.shuffle(patrons)
        focus = d.get("focus")
        if focus in patrons:
            patrons.remove(focus)
            patrons.insert(0,focus)
            board[0]["priority"]=True
        for b,patron in zip(board,patrons):
            b["patron"]=patron
        d["cycle"] = cycle
        d["refresh_nonce"] = nonce
        d["board"] = board
        if persist:
            s._persist_state(ctx)
    return d


def accept(s, ctx, bid):
    if not enabled(ctx):
        return False
    def action():
        d = ensure_board(s, ctx, persist=False)
        active = d.setdefault("active", [])
        if len(active) >= max_active(s, ctx):
            return False
        board = d.get("board", [])
        picked = next((b for b in board if b.get("id") == bid), None)
        if not picked:
            return False
        if picked.get("kind") == "factor" and picked["effect"] not in _offers(s, ctx)[0]:
            return False
        d["board"] = [b for b in board if b.get("id") != bid]
        picked = dict(picked)
        picked["accepted_cycle"] = int(s.victory_count(ctx))
        if picked["kind"] == "shopping":
            picked["bought"] = _shopping_count(s, ctx, d)
        active.append(picked)
        return True
    return bool(transaction(s, ctx, action))


def cancel(s, ctx, bid):
    if not enabled(ctx):
        return False
    def action():
        d = state(s, ctx)
        active = d.get("active", [])
        target = next((b for b in active if b.get("id") == bid), None)
        if not target:
            return False
        fee = int(target.get("cancel_fee", 100))
        rooms = s.state(ctx).setdefault("rooms", {})
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - fee
        d["active"] = [b for b in active if b.get("id") != bid]
        d.setdefault("history", []).append(f"退约：{target['title']}（支付 {fee} 军费）")
        return True
    return bool(transaction(s, ctx, action))


def refresh_board(s, ctx):
    if not enabled(ctx):
        return False
    def action():
        floor = -300 if __import__("slay_relic_expansion").owned(s, ctx, "iou_note") else 0
        if int(s.credits(ctx)) - REFRESH_COST < floor:
            return False
        rooms = s.state(ctx).setdefault("rooms", {})
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - REFRESH_COST
        ensure_board(s, ctx, force_refresh=True, persist=False)
        return True
    return bool(transaction(s, ctx, action))


def _receipt(token, bounty):
    import hashlib
    identity = f"{token}:{bounty['id']}:{bounty.get('accepted_cycle', 0)}"
    digest = hashlib.sha256(identity.encode("utf-8")).digest()
    return (int.from_bytes(digest[:4], "big") % 2147483646) + 1


def _bank_results(s, ctx, active):
    import xml.etree.ElementTree as ET
    from slay_battle_potions import bank_paths

    token = s.test_potion_run_token(ctx)
    banks = bank_paths()
    expected = [_receipt(token, b) for b in active]
    results = {}
    legacy = None
    candidates = []
    for path in banks:
        try:
            candidates.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    for _, path in sorted(candidates, reverse=True):
        try:
            root = ET.parse(path)
            section = root.find(".//Section[@name='RelicStats']")
            if section is None:
                continue
            values = {v.get("int") for i in range(5)
                      if (v := section.find(f"Key[@name='BountyContract{i}']/Value")) is not None}
            if not values and legacy is None:
                old = [section.find(f"Key[@name='BountySlot{i}']/Value") for i in range(len(active))]
                if all(v is not None for v in old) and any(v.get("int") == str(token) for v in old):
                    legacy = {i for i, v in enumerate(old) if v.get("int") == str(token)}
            # A newer profile may contain only some of the signed contracts.
            for i, value in enumerate(expected):
                if str(value) in values or str(-value) in values:
                    results.setdefault(i, str(value) in values)
        except (OSError, ET.ParseError):
            continue
    if results or legacy is None:
        return results
    return {i: i in legacy for i in range(len(active))}


def _read_bank_bounty_slots(s, ctx, active):
    return {i for i, done in _bank_results(s, ctx, active).items() if done}


def freeze_bounties(s, ctx, row, attempt):
    checks = victory_checks(s, ctx, row, attempt)
    active = state(s, ctx).get("active", [])
    if any(b["id"] not in checks for b in active):
        signed = _bank_results(s, ctx, active)
        for i, b in enumerate(active):
            if b["id"] not in checks:
                checks[b["id"]] = signed.get(i)
    return checks


def _zh_name(s, name):
    try:
        from slay_zhcn import tr
        if hasattr(s, "shop_entry_display_name"):
            return tr(s.shop_entry_display_name(name))
        return tr(name)
    except Exception:
        return str(name)


def _zh_relic(rid):
    try:
        from slay_adventure_gear import gear_catalog
        row = gear_catalog().get("relic", {}).get(rid, {})
        n = row.get("name", {})
        if isinstance(n, dict):
            return n.get("zhCN") or n.get("enUS") or rid
        return str(n or rid)
    except Exception:
        return str(rid)


def _localize_history_line(s, line):
    for prefix, fn in (("人类单位：", lambda x: _zh_name(s, x)), ("佣兵权限：", lambda x: _zh_name(s, x)), ("遗物：", _zh_relic)):
        if prefix in line:
            head, tail = line.rsplit(prefix, 1)
            if tail and tail.isascii():
                return head + prefix + fn(tail)
    return line


def _grant_reward(s, ctx, bounty):
    rew = bounty.get("reward", {})
    kind = rew.get("kind", "credits")
    rooms = s.state(ctx).setdefault("rooms", {})
    if kind == "hyperion":
        from slay_commanders import grant_hyperion
        grant_hyperion(s, ctx, f"bounty:{bounty['id']}")
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + int(rew.get("credits", 250))
        return rew.get("label", "休伯利安呼叫器")
    if kind == "support":
        from slay_relic_expansion import _grant_random_support
        _grant_random_support(s, ctx, f"bounty:{bounty['id']}")
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + int(rew.get("credits", 80))
        return rew.get("label", "随机支援消耗品")
    if kind == "unit":
        from slay_commanders import RAYNOR_UNITS
        from slay_features import award
        owned = s._logic_owned_item_counts(ctx)
        cands = [u for u in RAYNOR_UNITS if owned.get(u, 0) == 0 and u in s._item_table()]
        if cands:
            pick = random.Random(f"{ctx.slay_config.get('run_seed')}:bounty-unit:{bounty['id']}").choice(cands)
            award(s, ctx, [pick])
            return f"人类单位：{_zh_name(s, pick)}"
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + int(rew.get("credits", 260))
        return f"{rew.get('credits', 260)} 军费（单位已齐）"
    if kind == "merc_perm":
        from slay_commanders import raynor_permissions
        from slay_features import award
        owned = s._logic_owned_item_counts(ctx)
        cands = [m for m in sorted(raynor_permissions(s)) if owned.get(m, 0) == 0]
        if cands:
            pick = random.Random(f"{ctx.slay_config.get('run_seed')}:bounty-merc:{bounty['id']}").choice(cands)
            award(s, ctx, [pick])
            return f"佣兵权限：{_zh_name(s, pick)}"
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + int(rew.get("credits", 500))
        return f"{rew.get('credits', 500)} 军费（佣兵已齐）"
    if kind == "relic":
        from slay_relic_rewards import pool as rpool
        from slay_adventure_gear import add_gear
        q = int(rew.get("quality", 1))
        cands = rpool(s, ctx, quality=q)
        if not cands:
            cands = rpool(s, ctx)
        if cands:
            pick = random.Random(f"{ctx.slay_config.get('run_seed')}:bounty-relic:{bounty['id']}").choice(cands)
            if add_gear(s, ctx, "relic::" + pick):
                return f"遗物：{_zh_relic(pick)}"
        rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + int(rew.get("credits", 400))
        return f"{rew.get('credits', 400)} 军费"
    amt = int(rew.get("credits", 150))
    rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + amt
    return f"{amt} 军费"


def _counts_for_shopping(s, name):
    from slay_stukov_culture import mercenaries
    from slay_commanders import BROOD_WAR_MERCS
    return (name not in BROOD_WAR_MERCS and name not in mercenaries()
            and not s._is_mercenary_unit(name))


def _shopping_count(s, ctx, d, increment=0):
    wins = int(s.victory_count(ctx))
    if d.get("shopping_cycle") == wins:
        return d["shopping_count"] + increment
    # Old saves may only have stock history or the active contract. They overlap.
    st = s.state(ctx)
    stock = 0
    if st.get("shop_cycle_purchase_victory_count", st.get("shop_cycle")) == wins:
        stock = sum(int(n) for name, n in st.get("shop_cycle_purchases", {}).items()
                    if _counts_for_shopping(s, name))
    prior = max((b.get("bought", 0) for b in d.get("active", ())
                 if b["kind"] == "shopping" and b.get("accepted_cycle", wins) == wins), default=0)
    # The shop has already recorded this transaction in stock history.
    return max(stock, prior + increment)


def record_purchase(s, ctx, name):
    if not enabled(ctx) or not _counts_for_shopping(s, name):
        return
    d = state(s, ctx)
    d["shopping_count"] = _shopping_count(s, ctx, d, 1)
    d["shopping_cycle"] = int(s.victory_count(ctx))
    for b in d.get("active", ()):
        if b["kind"] == "shopping":
            b["bought"] = d["shopping_count"]


def _prebattle_items(s, ctx, mid):
    from slay_adventure_gear import POTION
    from slay_gear_rules import mission_snapshot
    snapshot = mission_snapshot(s, ctx, mid) or {}
    return sum(entry["name"].startswith(POTION) for entry in snapshot.get("sources", ()))


def victory_checks(s, ctx, row, attempt):
    """Freeze mission-dependent checks before the route changes or the bank is reused."""
    from worlds.sc2.client import get_location_id
    results = {}
    mid = row["mid"]
    for b in state(s, ctx).get("active", ()):
        kind, limit = b["kind"], b["target"]
        if kind == "factor":
            ok = b["effect"] in s._effective_mutations(ctx, mid)
        elif kind == "shopping":
            ok = _shopping_count(s, ctx, state(s, ctx)) < limit
        elif kind == "potions":
            ok = len(row.get("potion_uses", ())) + _prebattle_items(s,ctx,mid) < limit
        elif kind == "gas":
            spent = getattr(attempt, "spent_gas", None)
            ok = None if spent is None else spent <= limit
        elif kind == "all_bonus":
            ids = _sides(ctx, mid)
            ok = all(get_location_id(mid,n) in row["locations"] for n in ids) if ids else None
        elif kind == "timed_bonus" and b["mission"] != mid:
            ok = None
        else:
            continue
        results[b["id"]] = ok
    return results


def sync_victory(s, ctx):
    if not enabled(ctx):
        return False
    d = state(s, ctx)
    wins = int(s.victory_count(ctx))
    if int(d.get("settled_wins", -1)) == wins:
        return False
    active = list(d.get("active", []))
    if not active:
        d["settled_wins"] = wins
        ensure_board(s, ctx, persist=False)
        return True
    if all(int(b.get("accepted_cycle", wins)) >= wins for b in active):
        d["settled_wins"] = wins
        return True
    return transaction(s, ctx, lambda: _settle(s, ctx, d, wins, active))


def _settle(s, ctx, d, wins, active):
    remaining = []
    rooms = s.state(ctx).setdefault("rooms", {})
    hist = d.setdefault("history", [])
    checks = d.pop("victory_checks", {})
    completed_slots = _read_bank_bounty_slots(s, ctx, active) if any(b["id"] not in checks for b in active) else set()
    for slot_idx, bounty in enumerate(active):
        # Only settle bounties that were accepted BEFORE this victory
        if int(bounty.get("accepted_cycle", wins)) >= wins:
            remaining.append(bounty)
            continue
        result = checks.get(bounty["id"], slot_idx in completed_slots)
        if result is None:
            if bounty["kind"] != "timed_bonus":
                remaining.append(bounty)
            hist.append(f"本关不适用：{bounty['title']}，免除违约金。")
            continue
        if result:
            got = _grant_reward(s, ctx, bounty) + bar.fulfill(s,ctx, d, bounty, rooms)
            hist.append(f"完成悬赏：{bounty['title']} -> 获得 {got}")
        else:
            pen = bar.penalty(d, bounty)
            rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) - pen
            bounty["penalties_paid"] = int(bounty.get("penalties_paid", 0)) + 1
            bounty["accepted_cycle"] = wins
            if bounty["kind"] == "shopping":
                bounty["bought"] = 0
            if bounty["kind"] in ("timed_bonus", "factor"):
                hist.append(f"悬赏违约：{bounty['title']} -> 扣除 {pen} 军费，合同结束。")
                continue
            remaining.append(bounty)
            hist.append(f"悬赏违约：{bounty['title']} -> 扣除 {pen} 军费（悬赏延续至下一关）")
    d["settled_wins"] = wins
    d["active"] = remaining
    ensure_board(s, ctx, persist=False)
    return True


def native_commands(s, ctx, mid):
    if not enabled(ctx):
        return []
    d = state(s, ctx)
    active = list(d.get("active", []))
    cmds = bar.commands(s, ctx, d, mid)
    for slot_idx, b in enumerate(active[:5]):
        unit_link = b.get("unit_link") or "NONE"
        extra = ""
        if b["kind"] == "timed_bonus":
            if mid != b["mission"]:
                continue
            extra = f" {b['objective']}"
        elif b["kind"] == "potions":
            extra = f" {_prebattle_items(s,ctx,mid)}"
        elif b["kind"] == "shopping":
            extra = f" {_shopping_count(s, ctx, d)}"
        elif b["kind"] == "factor":
            extra = f" {int(b['effect'] in s._effective_mutations(ctx,mid))}"
        elif b["kind"] == "all_bonus":
            sides = _sides(ctx, mid)
            if not sides:
                continue
            extra = f" {sum(1 << i for i in sides)}"
        elif b["kind_code"] == 7:
            if s.endless_mode(ctx):
                act = 1 + int(s.state(ctx).get("endless", {}).get("floor", 0)) // 4
            else:
                act = bar.node_act(s.node(ctx, mid) or {})
            extra = f" {max(1, min(4, act))}"
        cmds.append(
            f"?SlayBounty {slot_idx} {int(b['kind_code'])} {int(b['target'])} {int(b['tier'])} {unit_link} {int(b.get('boss_idx', -1))} {_receipt(s.test_potion_run_token(ctx), b)}{extra}"
        )
    return cmds


def snapshot(s, ctx):
    if not enabled(ctx):
        return None
    d = ensure_board(s, ctx)
    floor = -300 if __import__("slay_relic_expansion").owned(s, ctx, "iou_note") else 0
    can_refresh = int(s.credits(ctx)) - REFRESH_COST >= floor
    def describe(b):
        if b["kind"] == "factor" and not b.get("additional"):
            from slay_boss_factors import FACTOR_DEFINITIONS
            from slay_zhcn import tr
            effect = b["effect"]
            name = FACTOR_DEFINITIONS.get(effect, {}).get("zh_name") or tr(s.EFFECT_DISPLAY_NAMES[effect])
            b = dict(b, description=f"启用「{name}」因子并赢得下一场战斗。未达成则扣款并结束合同。")
        if b["kind"] == "shopping":
            n = _shopping_count(s, ctx, d)
            b = dict(b, bought=n, description=f"本层购买商店物品少于 {b['target']} 件，接取前也计入。佣兵和酒馆不计入。已购买 {n} 件。")
        return bar.describe(ctx,d,b)
    return {
        "maxActive": max_active(s, ctx),
        "refreshCost": REFRESH_COST,
        "canRefresh": can_refresh,
        "active": [describe(b) for b in d.get("active", [])],
        "board": [describe(b) for b in d.get("board", [])],
        "history": [_localize_history_line(s, x) for x in list(d.get("history", []))[-6:]],
    }

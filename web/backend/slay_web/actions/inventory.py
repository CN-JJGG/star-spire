"""物资：背包页、使用/丢弃，以及待领取物资。"""
from secrets import token_hex

from ..assets_url import asset_url, icons

# 装备档案的槽位 = slay_adventure_gear.gear() 账本里的四个列表（slay_adventure_gear.py:133-139 的初始
# dict：relics/potions/support 都在，pending 由 use_potion 追加）。前缀同 Kivy 的 split()（:11）。
ARCHIVE_SLOTS = (("relics", "RELIC"), ("potions", "POTION"), ("pending", "POTION"), ("support", "POTION"))


def archive(env):
    """装备档案：Kivy slay_room_ui.gear_collection(:238-266) 的浏览页 + gear_details(:192-236) 的详情。

    条目的标题/说明/图标/品质色/遗物计数一律调 Kivy 用的同一批函数，前端只排版：
    title(:322) / description(:341) / icon_path(:306) / relic_counter(slay_initial_relics.py:128) /
    item_color 的色表 slay_item_quality.QUALITIES(:5-15) / 禁用名单 slay_run_options.disabled_items(:229)。
    筛选键 unit_relic / initial_only 来自 catalog_entry（:301）；四档筛选文案照 :262 的第二行。
    """
    gear = env.gear
    if not gear.enabled(env.ctx):
        return None
    s, ctx = env.rules, env.ctx
    from slay_battle_potions import is_combat
    from slay_expedition import lang
    from slay_gear_rules import mechanics, race_change_blocked
    from slay_initial_relics import relic_counter
    from slay_item_quality import QUALITIES, grade
    from slay_run_options import disabled_items
    data = gear.gear(s, ctx)
    disabled = set(disabled_items(s, ctx))
    ledger, entries = {}, []
    for storage, prefix_name in ARCHIVE_SLOTS:
        prefix = getattr(gear, prefix_name)
        for index, effect in enumerate(data.get(storage, ())):
            name = prefix + effect
            catalog = gear.catalog_entry(name)
            quality = grade(s, name)
            token = token_hex(12)
            ledger[token] = (storage, index, effect, name)
            # 只有普通消耗品的「准备」按钮会被终章锁住（Kivy :221-223），其余行不发这个判断。
            blocked = bool(storage == "potions" and mechanics(effect).get("race_override")
                           and race_change_blocked(s, ctx))
            entries.append(dict(
                key=name, storage=storage, token=token,
                title=gear.title(s, name), description=gear.description(s, name),
                icon=asset_url(gear.icon_path(name)), quality=quality,
                color="#" + QUALITIES[quality][2],
                counter=relic_counter(s, ctx, effect) if storage == "relics" else None,
                unitRelic=bool(catalog.get("unit_relic")), initialOnly=bool(catalog.get("initial_only")),
                disabled=name in disabled, blocked=blocked,
                # 只有未准备的普通消耗品能「为下一战准备」（Kivy :214 的 storage in (None,'potions')
                # and not is_combat）；遗物是「临时禁用/恢复」（:229）；战斗支援在战斗里点，
                # 已准备的那份既不能再准备也不能丢（owned_selection 只认 potions/support，:69-88）。
                action=("toggle" if storage == "relics"
                        else "use" if storage == "potions" and not is_combat(effect) else ""),
                canDiscard=storage in ("potions", "support")))
    env.gear_tokens = ledger
    return dict(
        title=lang("Equipment Archive", "装备档案"),
        tabs=[dict(id=key, label=label) for key, label in (
            ("relics", lang("Permanent relics", "永久遗物")),
            ("potions", lang("Consumable", "消耗品")),
            ("pending", lang("Prepared for the next compatible battle", "已准备 · 下一场兼容战斗生效")),
            ("support", lang("Combat support", "战斗支援")))],
        filters=[dict(id=key, label=label) for key, label in (
            ("all", lang("All", "全部")), ("general", lang("General Relics", "普通遗物")),
            ("unit", lang("Unit Relics", "单位遗物")), ("initial", lang("Initial Relics", "初始遗物")))],
        labels=dict(close=lang("Close", "关闭"),
                    use=lang("Prepare for next battle", "为下一战准备"),
                    finale=lang("Cannot use in finale", "终章不可使用"),
                    disable=lang("Disable for next battle", "临时禁用（下关生效）"),
                    restore=lang("Restore for next battle", "下关恢复启用"),
                    discard=lang("Discard 1", "丢弃1份")),
        empty=lang("No items in this category.", "当前分类暂无物品。"),
        entries=entries)


def archive_action(env, record, discard):
    """档案行的三个按钮（Kivy gear_details :214-236）：准备 / 禁用与恢复 / 丢弃。"""
    storage, index, effect, name = record
    s, ctx = env.rules, env.ctx
    if discard:
        from slay_consumable_actions import discard_owned, owned_selection
        selection, _ = owned_selection(s, ctx, name, index=index, storage=storage)
        return bool(selection) and discard_owned(s, ctx, selection)[0]
    if storage == "relics":
        from slay_run_options import toggle_disabled
        return toggle_disabled(s, ctx, name)
    values = env.gear.gear(s, ctx).get(storage, ())
    if storage == "pending" or not 0 <= index < len(values) or values[index] != effect:
        return False
    from slay_battle_potions import is_combat, select_combat
    if is_combat(effect):
        return select_combat(ctx, index)
    from slay_gear_rules import mechanics, race_change_blocked
    if mechanics(effect).get("race_override") and race_change_blocked(s, ctx):
        return False
    return env.gear.use_potion(ctx, index)


SALVAGE_HINT = "这件物资已失效，请重新打开仓库。"


def salvage_names(env):
    """Kivy 的显示条件（slay_command_ui.py:546-548）：德哈卡基因启用，且单位在 salvage_choices 里。"""
    import slay_dehaka_genetics as genetics
    if not genetics.enabled(env.ctx) or not env.rules.state_ready(env.ctx):
        return set()
    return set(genetics.salvage_choices(env.rules, env.ctx))


def snapshot(env):
    """inventory 帧。行上补与商店同源的 holding / origin 两段文案，另加 salvage。

    holding / origin 不在这里重算：直接调 shop.py 的 holding_text / origin_text（Kivy
    slay_command_ui.py:219-230 的原样移植），入参形状来自 rules.inventory_rows
    （canonical_name / ap_count / shop_count / total，slay_the_starcraft.py:5913-5935）。
    inventory.py 的行带 canonical 是为了让档案/装备行也能对上同一份条目。
    """
    names = salvage_names(env)
    page = icons(env.inventory.snapshot())
    rows = page.get("rows", ())
    canonicals = [(row, row.pop("canonical", None)) for row in rows]
    if any(canonical for _row, canonical in canonicals):
        from shop import holding_text, origin_text
        held = {str(entry.get("canonical_name") or entry.get("name")): entry
                for entry in env.rules.inventory_rows(env.ctx)}
        for row, canonical in canonicals:
            if not canonical:
                continue
            entry = held.get(canonical) or dict(canonical_name=canonical, total=row.get("count", 1))
            row["holding"] = holding_text(env.rules, entry)
            row["origin"] = origin_text(env.rules, entry)
    if names:
        tokens = getattr(env.inventory, "tokens", {})
        page["rows"] = [dict(row, salvage=tokens.get(row.get("token"), (None, None, None))[2] in names)
                        for row in rows]
    return page


def salvage(env, payload):
    """分解：Kivy slay_command_ui.salvage_card(:558-584) → slay_dehaka_genetics.salvage(:931-972)。

    能不能分解、文案是什么都由那个函数判定（关卡进行中、当前没有该单位……），这里把 text 原样带给前端。
    """
    record = getattr(env.inventory, "tokens", {}).pop(payload.get("token"), None)
    if record is None or record[0] != "inventory":
        env.emit("notice", message=SALVAGE_HINT)
    else:
        import slay_dehaka_genetics as genetics
        _ok, text, _reward = genetics.salvage(env.rules, env.ctx, record[2])
        env.emit("notice", message=str(text))
    env.emit("inventory", **snapshot(env), running=env.running(), archive=archive(env))


def inventory(env, payload):
    command = payload
    action = command.get("action")
    token = command.get("token")
    record = getattr(env, "gear_tokens", {}).pop(token, None) if token else None
    if record is not None:
        ok = not env.running() and archive_action(env, record, action == "discard_material")
    else:
        ok = action == "inventory" or (not env.running() and env.inventory.use(token, action == "discard_material"))
    if not ok:
        env.emit("notice", message="当前状态下无法使用这件物资。")
    env.emit("inventory", **snapshot(env), running=env.running(), archive=archive(env))


def stored(env, payload):
    command = payload
    action = command.get("action")
    if action == "collect" and not env.running() and not env.collect_potion(env.rules, env.ctx, command.get("option")):
        env.emit("notice", message="暂时无法领取，请检查空余栏位。")
    options = [dict(id=key, title=env.gear.title(env.rules, env.gear.POTION + effect), description=env.gear.effect_description(env.rules, env.gear.POTION + effect), available=True) for key, effect in env.supply_stored(env.rules, env.ctx).items()]
    # 没有剩余项也发这一帧：choices 是面板快照，空的 collect 帧让前端收起面板。
    # 页头军费：与 route 快照同源（session.py:316 的 rules.credits(ctx)）。
    env.emit("choices", mission=0, credits=env.rules.credits(env.ctx), title="待领取物资", command="collect", options=options)
    if not options:
        env.report()

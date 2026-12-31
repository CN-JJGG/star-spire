"""Validate each edit in isolation and commit it before acknowledging the client."""
from copy import deepcopy

import slay_dehaka_genetics as genetics
from slay_dehaka_locale import L


def make_draft(s, ctx):
    """The returned view is detached from the run, including every nested slot."""
    return deepcopy(genetics.view(s, ctx))


def confirm_draft(s, ctx, draft, baseline=None):
    """Revalidate live copies and permissions; persist both editable loadouts."""
    if not genetics.enabled(ctx) or not s.state_ready(ctx):
        return False, L('德哈卡指挥官未启用或存档尚未就绪。')
    genetics.view(s, ctx)  # Perform the same legacy migration as opening the room.
    current = genetics.state(s, ctx)
    migrated = genetics.migrate_loadouts(current.get('loadouts', {}))
    current_genes = deepcopy(current.get('gene_loadouts', {}))
    expected = baseline.get('loadouts') if baseline is not None and 'loadouts' in baseline else baseline
    expected_genes = baseline.get('gene_loadouts', {}) if baseline is not None and 'loadouts' in baseline else current_genes
    if baseline is not None and (migrated != expected or current_genes != expected_genes):
        return False, L('配置已在其他窗口更新，请重新打开进化腔。')
    candidate = deepcopy(current)
    candidate['loadouts'] = genetics.migrate_loadouts(draft.get('loadouts', {}))
    candidate['gene_loadouts'] = deepcopy(draft.get('gene_loadouts', {}))
    unlocked = genetics.unlocked_unit_ids(s, ctx)
    for ident in set(candidate['loadouts']) | set(candidate['gene_loadouts']):
        changed = (candidate['loadouts'].get(ident, {}) != migrated.get(ident, {}) or
                   candidate['gene_loadouts'].get(ident, []) != current_genes.get(ident, []))
        if changed and ident not in unlocked:
            return False, L('该单位尚未解锁，请先在商店购买。')
    ok, message = genetics.validate_loadout(candidate)
    if not ok:
        return False, message
    if candidate['loadouts'] == current.get('loadouts', {}) and candidate['gene_loadouts'] == current_genes:
        return True, L('配置未改变。')

    from slay_expedition import transaction

    def action():
        # Preserve rewards and inventory copies earned while the room was open.
        __import__('slay_relic_expansion').punch_card(s, ctx, migrated, candidate['loadouts'])
        genetics.state(s, ctx)['loadouts'] = deepcopy(candidate['loadouts'])
        genetics.state(s, ctx)['gene_loadouts'] = deepcopy(candidate['gene_loadouts'])
        return True, L('改造已确认；下次启动关卡时应用。')

    return transaction(s, ctx, action)


class PrimalChamber:
    def __init__(self, rules, ctx):
        self.rules, self.ctx = rules, ctx
        self.reset()

    def reset(self):
        self.draft = make_draft(self.rules, self.ctx)
        self.baseline = {key: deepcopy(self.draft.get(key, {})) for key in ("loadouts", "gene_loadouts")}

    @property
    def dirty(self):
        return any(self.draft.get(k, {}) != value for k, value in self.baseline.items())

    def sync_inventory(self):
        live = genetics.state(self.rules, self.ctx)
        self.draft.update(owned_modules=genetics.module_counts(live), organ_capacity=live["organ_capacity"],
                          victory_seen=list(live.get("victory_seen", [])),
                          unlocked_units=sorted(genetics.unlocked_unit_ids(self.rules, self.ctx)))

    def change(self, cmd):
        self.sync_inventory()
        op, unit = cmd.get("op"), cmd.get("unit")
        if op == "discard":
            self.reset()
            return "已恢复保存的配置。"
        if op == "save":
            ok, message = confirm_draft(self.rules, self.ctx, self.draft, self.baseline)
            if ok:
                self.reset()
            return message
        mid, slot, index = cmd.get("module"), cmd.get("slot"), cmd.get("index")
        if unit not in self.draft["unlocked_units"]:
            return "请先解锁该单位。"

        if op == "organ":
            result = genetics.set_module(self.draft, unit, mid, slot)
        elif op == "swap":
            target = cmd.get("targetSlot")
            loadouts = deepcopy(self.draft["loadouts"])
            equipment = loadouts.get(unit, {})
            if not target or target == slot or equipment.get(slot) != mid:
                return "请选择另一处器官槽位。"
            other = equipment.pop(target, None)
            equipment[target] = equipment.pop(slot)
            if other:
                equipment[slot] = other
            result = genetics.validate_loadout(self.draft, loadouts)
            if result[0]:
                self.draft["loadouts"] = loadouts
        elif op == "append":
            result = genetics.append_gene(self.draft, unit, mid, cmd.get("expression"))
        elif op == "remove":
            result = genetics.remove_gene(self.draft, unit, index)
        elif op == "expression":
            result = genetics.set_gene_expression(self.draft, unit, index, cmd.get("expression"))
        elif op in ("move", "replace"):
            entries = genetics.gene_entries(self.draft, unit)
            if not isinstance(index, int) or not 0 <= index < len(entries):
                return "请选择已装配的基因。"
            if op == "replace":
                entries[index]["module"] = mid
            else:
                target = cmd.get("target")
                if not isinstance(target, int) or not 0 <= target < len(entries):
                    return "该位置不可用。"
                entries.insert(target, entries.pop(index))
            result = genetics.set_genes(self.draft, unit, entries)
        else:
            return "未知改造操作。"
        if not result[0]:
            return result[1]
        try:
            ok, message = confirm_draft(self.rules, self.ctx, self.draft, self.baseline)
        except OSError:
            return "保存失败，请检查存档目录和可用空间。"
        finally:
            # Re-read the committed state even after rollback or a stale baseline.
            self.reset()
        return "改造已自动保存，下次启动关卡时生效。" if ok else message

    def snapshot(self):
        self.sync_inventory()
        data = self.draft
        modules = genetics.display_modules()
        owned, used = genetics.module_counts(data), genetics.equipped_module_counts(data)
        inventory = {mid: dict(name=m["name"], description=m["description"], half=m.get("half_description",m["description"]),
                               details=genetics.module_details(m), kind=m["kind"],
                               categories=[genetics.SLOT_NAMES.get(k,k) for k in m["slot_types"]],
                               dominantCost=genetics.module_cost_delta(m,"dominant"), recessiveCost=genetics.module_cost_delta(m,"recessive"),
                               icon=m.get("icon", ""), quality=m.get("display_quality", 1),
                               count=n, spare=n-used.get(mid, 0), cost=m.get("cost", 0))
                     for mid, n in owned.items() if n and (m := modules.get(mid))}
        units = []
        for unit in genetics.display_units():
            if unit.get("native_index") == 12 or not unit.get("active", True):
                continue
            uid = unit["id"]
            equipped = data.get("loadouts", {}).get(uid, {})
            slots = []
            for slot in unit["slots"]:
                if slot["type"] != "gene":
                    slots.append(dict(id=slot["id"], name=slot["name"], zone=slot["zone"],
                                      anchor=slot.get("anchor", slot["type"]), module=equipped.get(slot["id"], ""),
                                      choices=[mid for mid in inventory if genetics.compatible(unit, modules[mid], slot)]))
            core = unit["core"]
            gene_entries = genetics.gene_entries(data, uid)
            bonus_text = genetics.bonus_description(data, uid) if genetics.effective_bonuses(data, uid) else ""
            special_bonuses = []
            for mid in equipped.values():
                mod = modules.get(mid)
                if mod and not genetics.module_effects(mod, unit):
                    special_bonuses.append(dict(name=mod.get("name", ""), text=mod.get("description", "")))
            recessive_bonuses = []
            for entry in gene_entries:
                mod = modules.get(entry["module"])
                if not mod:
                    continue
                if entry["expression"] == "recessive":
                    recessive_bonuses.append(dict(name=mod.get("name", ""), text=mod.get("description", "")))
                elif not genetics.module_effects(mod, unit):
                    special_bonuses.append(dict(name=mod.get("name", ""), text=mod.get("half_description", mod.get("description", ""))))
            units.append(dict(id=uid, name=unit["name"], icon=unit.get("ui_icon", ""), kind=unit.get("kind",""),
                              unlocked=uid in data["unlocked_units"], core=core, slots=slots,
                              expressions=genetics.gene_expressions(unit), genes=gene_entries,
                              choices=[mid for mid in inventory if genetics.compatible(unit,modules[mid],{"type":"gene"})],
                              used=sum(modules[mid]["cost"] for mid in equipped.values() if mid in modules),
                              cost=genetics.unit_cost_delta(data,uid),
                              bonuses=bonus_text, special_bonuses=special_bonuses, recessive_bonuses=recessive_bonuses))
        return dict(units=units, inventory=inventory, capacity=data["organ_capacity"], used=genetics._used(data)["organ"],
                    limit=genetics._budget(data,"organ"), dirty=self.dirty)


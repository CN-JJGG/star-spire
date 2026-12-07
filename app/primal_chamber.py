"""The WPF facility edits an isolated loadout until the player confirms."""
from copy import deepcopy

import slay_dehaka_genetics as genetics
from slay_dehaka_genetics import make_draft, confirm_draft
from slay_web.assets_url import asset_url   # 帧里的图标统一 /assets/…（snapshot 的两处 icon 字段）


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
        return "改造已暂存，确认后生效。" if result[0] else result[1]

    def snapshot(self):
        self.sync_inventory()
        data = self.draft
        modules = genetics.display_modules()
        owned, used = genetics.module_counts(data), genetics.equipped_module_counts(data)
        inventory = {mid: dict(name=m["name"], description=m["description"], half=m.get("half_description",m["description"]),
                               details=genetics.module_details(m), kind=m["kind"],
                               dominantCost=genetics.module_cost_delta(m,"dominant"), recessiveCost=genetics.module_cost_delta(m,"recessive"),
                               icon=asset_url(m.get("icon", "")), quality=m.get("display_quality", 1),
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
            # 来源：slay_dehaka_genetics.py:302 compatible —— Kivy 背包格用它算 tile.locked
            # （slay_dehaka_ui.py:941-944），tooltip 据此说「当前单位不兼容」（:401）。
            compatible = [mid for mid in inventory
                          if any(genetics.compatible(unit, modules[mid], row)
                                 for row in (*unit["slots"], {"type": "gene"}))]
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
            units.append(dict(id=uid, name=unit["name"], icon=asset_url(unit.get("ui_icon", "")), kind=unit.get("kind",""),
                              unlocked=uid in data["unlocked_units"], core=core, slots=slots,
                              expressions=genetics.gene_expressions(unit), genes=gene_entries,
                              choices=[mid for mid in inventory if genetics.compatible(unit,modules[mid],{"type":"gene"})],
                              used=sum(modules[mid]["cost"] for mid in equipped.values() if mid in modules),
                              cost=genetics.unit_cost_delta(data,uid),
                              bonuses=bonus_text, special_bonuses=special_bonuses, recessive_bonuses=recessive_bonuses,
                              compatible=compatible))
        return dict(units=units, inventory=inventory, capacity=data["organ_capacity"], used=genetics._used(data)["organ"],
                    limit=genetics._budget(data,"organ"), dirty=self.dirty)


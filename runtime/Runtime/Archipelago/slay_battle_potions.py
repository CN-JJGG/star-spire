"""Independent route supplies and fixed six-slot native combat support."""
import random,hashlib,copy

LEGACY_CONVERSIONS={'rich_minerals':'combat_1','odin':'combat_3'}
MENGSK_SUPPORT_ITEMS=tuple('potion::combat_'+str(index) for index in (22,23,24))

def commander_allows_potion(ctx, name):
    if str(name).startswith(('tactical_30','potion::tactical_30','slay_potion::30')) and str(name)[-4:].isdigit():
        from slay_night_supplies import IDS
        if int(str(name)[-4:]) in IDS:
            return bool(ctx.slay_config.get('nightmare'))
    if str(name).startswith(('tactical_29','potion::tactical_29','slay_potion::29')) and str(name)[-4:].isdigit() and int(str(name)[-4:]) in __import__('slay_raynor_bar').DROPS:
        from slay_raynor_bounty import enabled
        return enabled(ctx)
    if name not in ('combat_14','potion::combat_14','slay_potion::14'):
        return True
    config=ctx.slay_config
    return not (config.get('commander_mode') and config.get('commander_id') in ('mengsk','artanis','dehaka'))


def is_combat(effect):
    from slay_adventure_gear import gear_catalog
    return bool(gear_catalog()['potion'].get(effect,{}).get('native_consumable'))

def native_id(effect):
    from slay_adventure_gear import gear_catalog
    return gear_catalog()['potion'].get(effect,{}).get('native_consumable','')

def bank_paths():
    """Use the same redirected Documents directory as the SC2 profile manager."""
    import os
    from pathlib import Path
    from slay_hotkey_profiles import default_userdata, ProfileError
    roots = {Path.home() / "Documents" / "StarCraft II"}
    try:
        roots.add(default_userdata())
    except (OSError, ProfileError):
        pass
    for name in ("USERPROFILE", "OneDrive", "OneDriveConsumer"):
        if os.environ.get(name):
            roots.add(Path(os.environ[name]) / "Documents" / "StarCraft II")
    banks = set()
    for root in roots:
        try:
            banks.update(root.rglob("SlayTheStarCraftPotions.SC2Bank"))
        except OSError:
            continue
    return banks


def begin_attempt(s, ctx, mid, floor):
    from slay_adventure_gear import kind_enabled, POTION, gear
    if not s.enabled(ctx) or not s.state_ready(ctx) or not kind_enabled(ctx, POTION):
        return
    data = gear(s, ctx)
    state = s.state(ctx)
    # Old Bank receipts survive retries and loading an earlier journey save.
    s._POTION_BANK_USE_CACHE.pop(s.test_potion_run_token(ctx), None)
    previous = s._potion_bank_uses(ctx)
    state['potion_serial'] = max([state.get('potion_serial', 0), *previous,
                                  *(slot['serial'] for slot in data.get('combat_slots', []))])
    data['combat_slots'] = []
    data['combat_attempt'] = [int(mid), floor]
    native_slots(s, ctx)
    s._persist_state(ctx)


def settle_attempt(s, ctx, mid, floor):
    from slay_adventure_gear import gear, kind_enabled, POTION
    if not kind_enabled(ctx, POTION):
        return
    data = gear(s, ctx)
    if data.get('combat_attempt') != [int(mid), floor]:
        return
    s._POTION_BANK_USE_CACHE.pop(s.test_potion_run_token(ctx), None)
    used = set(s._potion_bank_uses(ctx))
    pending = s.state(ctx).get('rooms',{}).get('pending_battle_victory',{})
    if pending.get('mid')==mid and (floor is None or pending.get('floor')==floor):
        used.update(pending.get('potion_uses',()))
    # A saved charge still counts as a use. Ignore serials from older runs.
    used_support = any(slot['serial'] in used for slot in data.get('combat_slots', ()))
    del data['combat_attempt']
    native_slots(s, ctx, used)
    return used_support


def native_slots(s,ctx,consumed=()):
    """Only victory reconciliation supplies the consumed serials."""
    if not s.enabled(ctx) or not s.state_ready(ctx):return []
    from slay_adventure_gear import gear, gear_race_allowed, kind_enabled, POTION
    if not kind_enabled(ctx,POTION):return []
    data=gear(s,ctx);st=s.state(ctx);changed=False
    saved=data.setdefault('combat_slots',[])
    kept=[]
    available_bottles=list(data['support'])
    for slot in saved:
        if slot['serial'] in consumed:
            spoon_saved = False
            if __import__('slay_relic_expansion').owned(s, ctx, 'strange_spoon'):
                exp_d = __import__('slay_relic_expansion').data(s, ctx)
                b_key = str(s.victory_count(ctx))
                spoon_rec = exp_d.setdefault('spoon_saved', {})
                saved_serials = spoon_rec.setdefault(b_key, [])
                if slot['serial'] in saved_serials:
                    spoon_saved = True
                elif len(saved_serials) < 2:
                    r = random.Random(f"{ctx.slay_config.get('run_seed')}:strange-spoon:{slot['serial']}")
                    if r.randrange(100) < 50:
                        saved_serials.append(slot['serial'])
                        spoon_saved = True
            if not spoon_saved:
                if slot['effect'] in data['support']:data['support'].remove(slot['effect'])
                if slot['effect'] in available_bottles:available_bottles.remove(slot['effect'])
            changed=True
        elif slot['effect'] in available_bottles:
            kept.append(slot);available_bottles.remove(slot['effect'])
        else:changed=True
    # Keep the same serial for each already displayed bottle, including duplicates.
    remaining=list(data['support'])
    for slot in kept:
        if slot['effect'] in remaining:remaining.remove(slot['effect'])
    for effect in remaining:
        if len(kept)>=s.POTION_CAPACITY:break
        if not is_combat(effect) or not gear_race_allowed(ctx, POTION + effect):continue
        st['potion_serial']=max(int(st.get('potion_serial',0)),max([x['serial'] for x in saved]+[0]))+1
        kept.append({'effect':effect,'serial':st['potion_serial']});changed=True
    if kept!=saved:changed=True
    data['combat_slots']=kept
    if changed:s._persist_state(ctx)
    return [{'id': native_id(x['effect']), 'serial': x['serial']} for x in kept
            if gear_race_allowed(ctx, POTION + x['effect'])]

def select_combat(ctx,index):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_adventure_gear import gear, gear_race_allowed, POTION
    from slay_expedition import transaction
    native_slots(s,ctx)
    data=gear(s,ctx)
    if not 0<=index<len(data['support']) or not is_combat(data['support'][index]):return False
    effect=data['support'][index]
    if not gear_race_allowed(ctx, POTION + effect):return False
    def action():
        # Selection arms a bottle; it does not activate or consume it.
        slots=data.get('combat_slots',[])
        existing=next((x for x in slots if x['effect']==effect),None)
        if existing is None:
            s.state(ctx)['potion_serial']=int(s.state(ctx).get('potion_serial',0))+1
            existing={'effect':effect,'serial':s.state(ctx)['potion_serial']}
        data['combat_slots']=[existing]+[x for x in slots if x is not existing][:s.POTION_CAPACITY-1]
        return True
    return transaction(s,ctx,action)

def install(s):
    if getattr(s,'_battle_potions_installed',False):return
    s._battle_potions_installed=True
    from slay_tactical_supplies import register_native
    register_native(s.POTION_CATALOG)
    s.POTION_CAPACITY=6
    old_eligible = s._potion_unlock_eligible
    def eligible(ctx, name):
        from slay_adventure_gear import gear_race_allowed
        return name != 'slay_potion::5' and gear_race_allowed(ctx, name) and old_eligible(ctx,name)
    s._potion_unlock_eligible = eligible
    def combat_slots(ctx):
        slots=s.potion_inventory(ctx)
        result=[]
        for i in range(6):
            row=slots[i] if i<len(slots) else {}
            result.extend((int(s.POTION_CATALOG.get(str(row.get('id','')),{}).get('index',0)),int(row.get('serial',0))))
        return tuple(result)
    s.combat_handshake_slots=combat_slots
    s.potion_handshake_slots=lambda ctx:combat_slots(ctx)[:4]
    import slay_adventure_gear as ag
    s.PROGRESSION_DESCRIPTIONS.update({s.SPEAR_ENERGY_REGEN:'Permanently increases the Spear of Adun energy recharge rate. Can be purchased up to three times.',s.SPEAR_COOLDOWN_REDUCTION:'Permanently reduces Spear of Adun ability cooldowns. Can be purchased up to three times.',s.SPEAR_PRICE_DISCOUNT:'Reduces the base shop prices of Spear of Adun abilities and upgrades by 50%.',s.KERRIGAN_PRICE_DISCOUNT:'Reduces the base shop prices of Kerrigan upgrades by 50%.'})
    old_gear=ag.gear
    def gear(mod,ctx):
        data=old_gear(mod,ctx)
        changed=False
        if data.get('inventory_version')!=2:
            data.setdefault('support',[]);data.setdefault('inventory_overflow',[])
            from slay_gear_rules import mechanics
            data.setdefault('extra_material_slots',max(0,int(data.get('capacity',5))-5-sum(mechanics(e).get('potion_slots',0) for e in data['relics'])))
            materials=[]
            for effect in data['potions']:
                converted=LEGACY_CONVERSIONS.get(effect,effect)
                if is_combat(converted):
                    target=data['support'] if len(data['support'])<6 else data['inventory_overflow']
                    target.append(converted)
                elif len(materials)<10:materials.append(effect)
                else:data['inventory_overflow'].append(effect)
            data['potions']=materials
            data['capacity']=max(min(10,len(materials)),min(10,int(data.get('capacity',5))))
            data['inventory_version']=2;changed=True
        # Retain retired supplies outside the playable inventory when upgrading a save.
        for location in ('potions','pending','support','inventory_overflow'):
            values=data.get(location,[])
            retired=[effect for effect in values if not is_combat(effect)]
            if retired:
                data.setdefault('retired_route_consumables',{}).setdefault(location,[]).extend(retired)
                data[location]=[effect for effect in values if is_combat(effect)]
                changed=True
        # Old oversized inventories remain recoverable, without increasing slots.
        for effect in list(data.get('inventory_overflow',[])):
            key,capacity=ag.consumable_storage(data,effect)
            if len(data[key])<capacity:
                data[key].append(effect);data['inventory_overflow'].remove(effect);changed=True
        if changed:
            mod._persist_state(ctx);data=old_gear(mod,ctx)
        return data
    ag.gear=gear
    old_available=ag.available_catalog
    def available(ctx,kind,*args,**kwargs):
        result=old_available(ctx,kind,*args,**kwargs)
        if kind=='potion':
            result={e:r for e,r in result.items() if e not in LEGACY_CONVERSIONS and
                r.get('native_consumable') and s._potion_unlock_eligible(ctx,r['native_consumable']) and
                ('potion::'+e not in MENGSK_SUPPORT_ITEMS or
                 __import__('slay_commanders').track_allowed(s,ctx,'potion::'+e))}
        return result
    ag.available_catalog=available
    old_description=ag.description
    def description(mod,name):
        prefix,effect=ag.split(name)
        if prefix==ag.POTION and is_combat(effect):
            from slay_item_quality import quality_line
            return quality_line(mod,name)+'\n\n'+ag.effect_description(mod,name)
        return old_description(mod,name)
    ag.description=description
    old_use=ag.use_potion
    def use(ctx,index):
        return old_use(ctx,index)
    ag.use_potion=use
    s.potion_inventory=lambda ctx:native_slots(s,ctx)
    # Upstream direct consumable stock joins our common potion pool, never a second inventory.
    old_stock=s.shop_stock
    s.shop_stock=lambda ctx:[name for name in old_stock(ctx) if name not in s.POTION_CATALOG]
    old_inventory=s.inventory_rows
    # Upstream bank rows use display names, while POTION_CATALOG is keyed by
    # IDs. Drop that duplicate category; the real holdings are listed below
    # under Supplies/Support with their potion:: identifiers and exact counts.
    def inventory(ctx):return [row for row in old_inventory(ctx) if row.get('section')!='Consumables' and row.get('name') not in s.POTION_CATALOG]
    s.inventory_rows=inventory
    old_init=s.initialize_context
    def initialize(ctx):
        old_init(ctx)
        if s.state_ready(ctx):gear(s,ctx);native_slots(s,ctx)
    s.initialize_context=initialize
    # One-time post-battle boon grants a native potion into the same capacity.
    def grant_single_use(ctx):
        if not s.state_ready(ctx):return
        st=s.state(ctx)
        if 'boon_single_use_tools' not in s._permanent_boon_effects(ctx):return
        count=s.victory_count(ctx);last=int(st.get('single_use_tools_last_victory',count))
        if count<=last:return
        data=gear(s,ctx)
        pool=[e for e in available(ctx,'potion') if is_combat(e)]
        for victory in range(last+1,count+1):
            data=gear(s,ctx)
            if len(data['support'])>=6 or not pool:continue
            rng=random.Random(f"{ctx.slay_config.get('run_seed')}:single-use-tools:{victory}")
            ag.add_gear(s,ctx,ag.POTION+rng.choice(pool))
        s.state(ctx)['single_use_tools_last_victory']=count;s._persist_state(ctx)
        return True
    original_slots=s.potion_inventory
    def inventory_slots(ctx):
        slots = original_slots(ctx)
        return original_slots(ctx) if grant_single_use(ctx) else slots
    s.potion_inventory=inventory_slots

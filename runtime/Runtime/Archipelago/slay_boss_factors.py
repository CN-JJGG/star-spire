"""Boss-only factor selection and native lifecycle protocol.

Ordinary registries never enumerate these Boss-only factors. Selected campaign finales reserve a unit and environment pair.
Other maps retain the single-factor roll. The source installer installs the same
hook for command-line generation, dynamically imported rerolls and old runs.
"""
from __future__ import annotations

import functools
import hashlib
import random
import inspect
from pathlib import Path

MAD = 'AP_BM_MADZERG'
TARRASQUE = 'AP_BM_Tarrasque'
LAST_BASTION = 'AP_BM_LastBastion'
_RETIRED_OMEN = 'AP_BM_OmenLeviathan'  # Migrate existing journey rows.
OMEN_REBUILD = 'AP_BM_OmenLeviathanV2'
DEHAKAS_PACK = 'dehakas_pack'
HOST = 'AP_BM_TwilightHost'
TRINITY = 'AP_BM_BroodQueens'
COURT = 'AP_BM_SonsOfKorhal'
LEGACY_POOL = (MAD, TARRASQUE, LAST_BASTION, DEHAKAS_PACK, OMEN_REBUILD)
UNIT_FACTORS = (MAD, TARRASQUE, DEHAKAS_PACK, OMEN_REBUILD)
ENVIRONMENT_FACTORS = (COURT, TRINITY, HOST)
FACTORS = LEGACY_POOL + ENVIRONMENT_FACTORS
NATIVE_MODES = {MAD: 1, TARRASQUE: 2, LAST_BASTION: 3, OMEN_REBUILD: 5}
SEVERITY = {factor: 10 for factor in LEGACY_POOL}
SEVERITY[COURT] = SEVERITY[TRINITY] = SEVERITY[HOST] = 5
FACTOR_DEFINITIONS = {
    HOST: dict(name='Twilight Host', zh_name='末日联军', severity=5,
        icon_asset='slay_assets/icons/btn-unit-collection-taldarim-carrier.png',
        description='Brood War strains, Royal Guard, elite hybrids and fleets of all three races reinforce the enemy.',
        zh_description='母巢之战变种、皇家卫队、精锐混合体与三族舰队支援敌军。'),
    TRINITY: dict(name='Blade Trinity', zh_name='刀锋三位一体', severity=5,
        icon_asset='slay_assets/icons/btn-ability-kerrigan-fury.png',
        description='The Swarm attacks faster as the artifact charges. Three Kerrigans with Hardened Shields attack together.',
        zh_description='神器充能越高，虫群进攻越频繁。三名身披刚毅护盾的凯瑞甘将同时来袭。'),
    COURT: dict(name='Sons of Korhal', zh_name='皇城之子', severity=5,
        icon_asset='slay_assets/icons/btn-unit-terran-maraudermengsk.png',
        description='Mercenaries replace some Dominion forces. Royal Guards attack and fortify the palace, guarded by Royal Odin and White Star.',
        zh_description='佣兵替换部分帝国军，皇家卫队定期进攻并设防。皇家奥丁和白星号镇守宫门。'),
    OMEN_REBUILD: dict(name='Omen Leviathan', zh_name='噩兆利维坦', severity=10,
        icon_asset='slay_assets/icons/AP_BM_OmenLeviathan.png',
        description='At 6 minutes a Leviathan arrives with interceptors and a Void Rift. It restores shields by dealing damage and can sacrifice allies to survive once.',
        zh_description='6分钟后，噩兆利维坦携拦截机和虚空裂隙来袭。它攻击时恢复护盾，还能献祭友军续命一次。'),
    DEHAKAS_PACK: dict(name="Dehaka's Pack", zh_name='德哈卡的族群', severity=10, icon_asset='slay_assets/icons/btn-hero-dehaka.png',
        description='Dehaka attacks with fully enhanced primal zerg. Primal Combat victors activate two extra recessive genes.',
        zh_description='德哈卡率领满配器官和基因的原始异虫进攻，决斗胜者额外激活两条隐性基因。'),
    MAD: dict(name='M.A.D.Z.E.R.G', zh_name='M.A.D.Z.E.R.G', severity=10, icon_asset='slay_assets/icons/AP_BM_MADZERG.png',
        description='After 10 minutes the 20,000-life beast advances on your starting base. Near the base or at 10,000 life or less it starts a 30-second detonation. It returns 10 minutes after death.',
        zh_description='10分钟后，拥有20000点生命的巨兽向主基地推进。接近基地或生命降至10000点及以下时，开始30秒自爆倒计时。死亡10分钟后重生。'),
    TARRASQUE: dict(name='Prehistoric Behemoth', zh_name='史前巨兽', severity=10, icon_asset='slay_assets/icons/AP_BM_Tarrasque.png',
        description='After 10 minutes the Torrasque attacks your starting base. It devours units at low life and returns 10 minutes after death.',
        zh_description='10分钟后，塔拉斯克进攻主基地，生命低于40%时蓄力4秒吞噬周围8格的单位，冷却90秒。留意地面警示。死亡10分钟后重生。'),
    LAST_BASTION: dict(name='Last Bastion', zh_name='最后堡垒', severity=10, icon_asset='slay_assets/icons/AP_BM_LastBastion.png',
        description='Every 2 minutes a crew builds frontline defenses. Destroy its core to stop construction.',
        zh_description='敌军每2分钟派出施工队，在前线快速建造防御工事。摧毁施工核心可阻止扩建。'),
}
LEGACY_DESCRIPTIONS = {
    MAD: 'After 10 minutes, a 10,000-life M.A.D.Z.E.R.G emerges at the enemy main base and moves toward your starting headquarters. Within 15.6 range of its starting position, or below 1,000 life, it begins a 30-second detonation countdown. It returns 10 minutes after death.',
    TARRASQUE: 'After 10 minutes, a 20,000-life Tarrasque emerges at the enemy main base and attacks your starting headquarters. It retains its native headbutt, low-life devour and symbiote abilities. It returns 10 minutes after death.',
}


def localized_effect_text(effect_id, field='description', fallback=''):
    """Canonical visible Boss text also supersedes stale serialized metadata."""
    definition = FACTOR_DEFINITIONS.get(effect_id)
    if definition is None or field not in ('name', 'description'):
        return fallback
    import slay_zhcn
    return definition[('zh_' if slay_zhcn.LANGUAGE == 'zhCN' else '') + field]


class BossSeverityView(dict):
    """Display lookups know Boss severity; ordinary reward/shop pools do not.

    Iteration, membership and items() deliberately retain the ordinary catalog.
    This keeps old generic permanent-mutation rewards and event samplers safe.
    """
    def __getitem__(self, key):
        return SEVERITY[key] if key in SEVERITY else super().__getitem__(key)

    def get(self, key, default=None):
        return SEVERITY[key] if key in SEVERITY else super().get(key, default)


def is_expedition_finale(row, run):
    return (run or {}).get('game_mode') == 'expedition' and row.get('act') == 4 and row.get('room_type', '') in ('', 'boss')


def is_boss(row, run=None):
    return is_expedition_finale(row, run) or (bool(row.get('boss')) and row.get('room_type', '') in ('', 'boss'))

_HOST_MAPS = ('ap_salvation', 'ap_into_the_void', 'ap_the_essence_of_eternity', 'ap_amon_s_fall')


def last_bastion_allowed(row):
    from worlds.sc2.mission_tables import lookup_id_to_mission

    mid = row.get('launch_mission_id') or row.get('mission_id') or row.get('id') or 0
    mission = lookup_id_to_mission.get(int(mid))
    return mission is None or mission.map_file not in _HOST_MAPS


def environment_for(row):
    from worlds.sc2.mission_tables import lookup_id_to_mission
    mid = row.get('launch_mission_id') or row.get('mission_id') or row.get('id') or 0
    name = getattr(lookup_id_to_mission.get(int(mid)), 'map_file', '')
    if name in _HOST_MAPS:
        return HOST
    return {'ap_the_reckoning': COURT, 'ap_all_in': TRINITY}.get(name, '')


def court_map(row):
    return environment_for(row) == COURT


def boss_pool(row, run):
    if environment_for(row):
        return UNIT_FACTORS if is_expedition_finale(row, run) else UNIT_FACTORS[:3]
    factors = LEGACY_POOL if last_bastion_allowed(row) else tuple(e for e in LEGACY_POOL if e != LAST_BASTION)
    if is_expedition_finale(row, run):
        return factors
    early_expedition = run.get('game_mode') == 'expedition' and row.get('act') not in (3, 4)
    return tuple(effect for effect in factors if effect != OMEN_REBUILD
                 and (not early_expedition or effect != TARRASQUE))


def node_seed(run, row, nonce=0):
    return f"{run.get('run_seed', 0)}:APBM:v1:{row.get('mission_id', row.get('id', 0))}:{row.get('layer', 0)}:{row.get('lane', 0)}:{nonce}"


def nightmare_act(row,run):
    if run.get('standard_commander_route'):
        return 1+min(3,int(row.get('layer',0))*4//max(1,int(run.get('choice_layers',29))+1))
    return int(row.get('act',1))


def nightmare_risk(row,run):
    return bool(run.get('nightmare') and row.get('high_risk') and
                nightmare_act(row,run)>=2 and not row.get('room_type') and not is_boss(row,run))


def nightmare_factors(row,run,nonce):
    rng=random.Random(node_seed(run,row,nonce)+':nightmare')
    if not is_boss(row,run):
        return [rng.choice(boss_pool(row,run))] if nightmare_risk(row,run) and rng.random()<0.30 else []
    pool=boss_pool(row,run)
    # One native encounter channel, one independent pack and one map-specific environment.
    env=environment_for(row)
    primary=rng.choice([e for e in pool if e in NATIVE_MODES])
    if not env:
        return [primary,DEHAKAS_PACK]
    if is_expedition_finale(row,run):
        return [primary,DEHAKAS_PACK,env]
    return [rng.choice([primary,DEHAKAS_PACK]),env]


def apply_node(row, catalog, run=None, nonce=0, reroll=False):
    """Replace one ordinary slot, reserving a slot for each Expedition finale even at zero ordinary mutations."""
    run = run or {}
    result = dict(row)
    original = list(row.get('mutators', ()))
    current = list(original)
    pair = is_boss(row, run) and environment_for(row)
    if any(e in current for e in ENVIRONMENT_FACTORS):
        current = [e for e in current if e not in ENVIRONMENT_FACTORS]
    old_factors = [i for i, effect in enumerate(current) if effect in FACTORS or effect == _RETIRED_OMEN]
    if run.get('nightmare'):
        current=[e for e in current if e not in FACTORS and e != _RETIRED_OMEN]
        current.extend(nightmare_factors(row,run,nonce))
    elif not is_boss(row, run):
        current = [e for e in current if e not in FACTORS and e != _RETIRED_OMEN]
    elif pair or current or is_expedition_finale(row, run):
        rng = random.Random(node_seed(run, row, nonce))
        eligible = boss_pool(row, run)
        factor = rng.choice(eligible)
        if len(old_factors) == 1 and not reroll and current[old_factors[0]] in eligible:
            factor = current[old_factors[0]]
        if not current:
            current.append(factor)
        slot = old_factors[0] if old_factors else rng.randrange(len(current))
        # Malformed legacy rows containing multiple Boss factors keep their slot count.
        fallback = sorted(e for e in catalog if e not in FACTORS and e not in current)
        for index in old_factors[1:]:
            if fallback:
                current[index] = fallback.pop(0)
            else:
                current[index] = 'siege_mode'
        current[slot] = factor
        if pair:
            # Reserve a second slot only on this map. Reapplying a saved pair
            # must not consume another ordinary factor.
            if not any(e in original for e in ENVIRONMENT_FACTORS) and len(current) > 1:
                current.pop(next(i for i, effect in enumerate(current) if effect != factor))
            current.append(pair)
    if current != original or (old_factors and not run.get('nightmare')):
        result['mutators'] = current
        result['mutation_value'] = sum(SEVERITY.get(e, catalog.get(e, 0)) for e in current)
        # Existing credit_reward is exactly this formula. Keep the mission's
        # pool and multiplier, and let nodes() add its ordinary danger bonus.
        pool = max(0, min(4, int(row.get('mission_pool', row.get('pool', 0)))))
        base = (300, 300, 400, 500, 500)[pool]
        multiplier = max(0.0, float(run.get('victory_credit_reward_multiplier', 1.0)))
        result['credit_reward'] = max(0, round((base + 25 * result['mutation_value']) * multiplier))
        result['boss_factor_version'] = 2 if pair else int(is_boss(row, run) and bool(current))
    return result



def standard_high_risk_nodes(rows, seed):
    """Deal hazards evenly between the lanes, using the seed to break ties."""
    from slay_standard_route import supply_nodes
    rows = list(rows)
    supplies = supply_nodes(rows, seed)
    rng = random.Random(f"{seed}:standard-risk:v3")
    floors = {}
    for row in rows:
        floors.setdefault(int(row["layer"]), []).append(row)
    counts = {}
    selected = set()
    for floor in sorted(floors):
        choices = sorted(floors[floor], key=lambda row: row["lane"])
        choices = [row for row in choices if row["mission_id"] not in supplies]
        if len(choices) < 2:
            continue
        if floor == 0:
            choices = choices[1:]  # Keep the guaranteed easy opening.
        least = min(counts.get(row["lane"], 0) for row in choices)
        row = rng.choice([r for r in choices if counts.get(r["lane"], 0) == least])
        counts[row["lane"]] = least + 1
        selected.add(int(row["mission_id"]))
    return selected


def migrate_standard_risk(s, ctx, rows):
    config, state = ctx.slay_config, s.state(ctx)
    if not config.get("standard_commander_route") or config.get("standard_risk_version") == 3:
        return False
    marker = state.setdefault("rooms", {})
    if marker.get("standard_risk_version") == 3:
        return False
    gen = s._generator_module()
    if gen is None:
        return False
    selected = standard_high_risk_nodes(rows.values(), config["run_seed"])
    chosen = {int(mid) for mid in state.get("chosen", ())}
    overrides = state.setdefault("node_effect_overrides", {})
    for mid, row in rows.items():
        if row.get("boss") or mid in chosen or ctx.is_mission_completed(mid):
            continue
        risk = mid in selected
        if risk != bool(row.get("high_risk")):
            corrected = standard_factors(gen, dict(row, high_risk=risk), config,
                                         int(state.get("boon_purchases", {}).get("reroll", 0)))
            override = overrides.setdefault(str(mid), {})
            override.update(high_risk=risk, **{k: corrected[k] for k in ("mutators", "mutation_value", "credit_reward")})
    marker["standard_risk_version"] = 3
    return True


def standard_factors(g, row, config, nonce):
    """Keep the Standard roll's slot count and blessings."""
    return encounter_factors(g, row, config, nonce, len(row.get('mutators', ())))


def encounter_factors(g, row, config, nonce, count):
    """Select factors from the encounter pool for the requested number of slots."""
    from slay_expedition import draw_route_mutators
    from worlds.sc2.mission_tables import MissionFlag, lookup_id_to_mission

    rng = random.Random(node_seed(config, row, nonce))
    floor = int(row['layer'])
    floors = int(config.get('choice_layers', 29)) + 1
    act = min(3, floor * 4 // max(1, floors)) if config.get('standard_commander_route') else max(0, min(3, int(row.get('act', 1)) - 1))
    name = row.get('mission_name', '')
    native = lookup_id_to_mission.get(row.get('mission_id'))
    mission = dict(row, name=name, short_name=name.split(' (')[0], game_mode='expedition',
                   act=act + 1, timed_defense=bool(native and MissionFlag.TimedDefense in native.flags))
    forbidden, _ = g._effect_exclusions_for_mission(mission)
    blessings = row.get('blessings', ())
    kind = 'boss' if row.get('boss') else 'battle'
    mutations = draw_route_mutators(g, rng, count, act, kind, row.get('high_risk'),
                                    forbidden, blessings, config)
    value = sum(g.MUTATORS[e] for e in mutations)
    reward = g.credit_reward(row['mission_pool'], floor, value, row.get('blessing_value', 0),
                             bool(blessings), rng, name, config.get('victory_credit_reward_multiplier', 1))
    result = dict(row, mutators=mutations, mutation_value=value, credit_reward=reward)
    return apply_node(result, g.MUTATORS, config, nonce, reroll=bool(nonce))


def install_generator(namespace):
    """Accept module or globals dict, including importlib's unregistered modules."""
    g = namespace if isinstance(namespace, dict) else vars(namespace)
    if g.get('_apbm_generator_installed'):
        # The CLI calls this before the late Endless definitions exist.
        _wrap_endless(g)
        return
    g['_apbm_generator_installed'] = True
    from slay_stukov_factor_policy import TRADEOFF_MUTATIONS, REMOVED_BLESSINGS
    for effect in sorted(TRADEOFF_MUTATIONS | REMOVED_BLESSINGS):
        g['BLESSINGS'].pop(effect, None)
    g['MUTATORS'].update(dict.fromkeys(sorted(TRADEOFF_MUTATIONS), 5))
    g['MUTATORS'].update(SEVERITY)
    g['DEFERRED_EFFECTS'] = set(g.get('DEFERRED_EFFECTS', ())) | set(FACTORS)
    old_exclusions = g['_effect_exclusions_for_mission']
    @functools.wraps(old_exclusions)
    def exclusions(*args, **kwargs):
        mutations, blessings = old_exclusions(*args, **kwargs)
        return set(mutations) | set(FACTORS), blessings
    g['_effect_exclusions_for_mission'] = exclusions
    old_roll = g['roll_effects']
    @functools.wraps(old_roll)
    def roll(*args, **kwargs):
        kwargs['forbidden_mutators'] = set(kwargs.get('forbidden_mutators', ())) | set(FACTORS) | TRADEOFF_MUTATIONS
        return old_roll(*args, **kwargs)
    g['roll_effects'] = roll
    old_assign = g['assign_missions']
    @functools.wraps(old_assign)
    def assign(*args, **kwargs):
        rows = old_assign(*args, **kwargs)
        if not any(is_boss(row) for row in rows.values()):
            return rows
        values = inspect.signature(old_assign).bind_partial(*args, **kwargs).arguments
        rng = values.get('rng')
        seed = hashlib.sha256(repr(rng.getstate()).encode()).hexdigest() if rng else 0
        run = dict(run_seed=seed, victory_credit_reward_multiplier=values.get('victory_credit_reward_multiplier', 1))
        return {key: apply_node(row, g['MUTATORS'], run) for key, row in rows.items()}
    g['assign_missions'] = assign
    # Expedition selects exact counts without calling roll_effects.
    import slay_expedition
    if not getattr(slay_expedition.generate, '_apbm_wrapped', False):
        old_generate = slay_expedition.generate
        @functools.wraps(old_generate)
        def generate(module, candidates, args, seed):
            install_generator(module)
            rows = old_generate(module, candidates, args, seed)
            run = dict(game_mode='expedition', run_seed=seed, nightmare=getattr(args,'content_settings',{}).get('nightmare',False), victory_credit_reward_multiplier=getattr(args, 'victory_credit_reward_multiplier', 1))
            return {key: apply_node(row, module.MUTATORS, run) for key, row in rows.items()}
        generate._apbm_wrapped = True
        slay_expedition.generate = generate
    _wrap_endless(g)


def _wrap_endless(g):
    previous = g.get('generate_endless_layer')
    if previous is None or getattr(previous, '_apbm_wrapped', False):
        return
    @functools.wraps(previous)
    def endless(run, progress):
        return [apply_node(row, g['MUTATORS'], run) for row in previous(run, progress)]
    endless._apbm_wrapped = True
    g['generate_endless_layer'] = endless


def patch_generator_source(text):
    marker = '# APBM_GENERATOR_SOURCE_HOOK'
    if marker in text:
        return text
    hook = "\n" + marker + "\n__import__('slay_boss_factors').install_generator(globals())\n"
    anchor = 'if __name__ == "__main__":'
    if anchor not in text:
        raise RuntimeError('Missing generator main guard for Boss factor source hook')
    return text.replace(anchor, hook + '\n' + anchor, 1) + hook


def developer_override(s, ctx, mid=None):
    if not getattr(ctx, 'slay_config', {}).get('developer_mode', False):
        return ''
    if not s.state_ready(ctx):
        return ''
    effect = s.state(ctx).get('developer_boss_factor', '')
    if effect in ENVIRONMENT_FACTORS:
        if mid is None:
            return ''
        row = s.node(ctx, mid) or {}
        return effect if environment_for(row) == effect and is_boss(row, ctx.slay_config) else ''
    if effect == LAST_BASTION and mid is not None:
        row = s.node(ctx, mid) or {'mission_id': mid}
        if not last_bastion_allowed(row):
            return ''
    return effect if effect in FACTORS else ''


def native_command(s, ctx, mid):
    row = s.node(ctx, mid) or {}
    mode = 0
    court = False
    forced = developer_override(s, ctx, mid)
    if s.enabled(ctx) and (is_boss(row, ctx.slay_config) or nightmare_risk(row,ctx.slay_config) or forced):
        effects = s._effective_mutations(ctx, mid) if hasattr(s, '_effective_mutations') else row.get('mutators', ())
        court = environment_for(row) if is_boss(row, ctx.slay_config) else ''
        if court not in effects:
            court = ''
        active = next((factor for factor in NATIVE_MODES if factor in effects), '')
        if forced and forced not in ENVIRONMENT_FACTORS:
            active = forced
        if active != LAST_BASTION or last_bastion_allowed(row or {'mission_id': mid}):
            mode = NATIVE_MODES.get(active, 0)
    if ctx.slay_config.get('nightmare'):
        env={COURT:1,TRINITY:2,HOST:3}.get(court,0)
        # Use the route sector, not the higher Void Curse tier of Frontier bosses and high-risk nodes.
        tier = min(3, max(1, nightmare_act(row, ctx.slay_config)))
        return f'?SlayBossFactors 1 {mode} {env} {tier}'
    return f'?SlayBossFactors 1 {mode}' + (' 1' if court == COURT else ' 2' if court == TRINITY else ' 3' if court == HOST else '')


async def sync_end(bot):
    if (getattr(bot, 'mission_completed', False) and getattr(bot, 'slay_engine_ready', False)
            and not getattr(bot, '_apbm_end_sent', False)):
        await bot.chat_send('?SlayBossFactors 1 0')
        bot._apbm_end_sent = True


def install(s):
    if getattr(s, '_apbm_installed', False):
        return
    s._apbm_installed = True
    s.GOLDEN_GOOSE_MUTATIONS = BossSeverityView({e: v for e, v in s.GOLDEN_GOOSE_MUTATIONS.items() if e not in FACTORS})
    # Existing native factors retain their original bank bits.
    s.EFFECT_BANK_BITS.update({e: (5, 0) for e in (*NATIVE_MODES, *ENVIRONMENT_FACTORS)})
    s.EFFECT_DISPLAY_NAMES.update({e: row['name'] for e, row in FACTOR_DEFINITIONS.items()})
    s.EFFECT_DESCRIPTIONS.update({e: row['description'] for e, row in FACTOR_DEFINITIONS.items()})
    # Register both languages with the same translator used by all factor UI.
    import slay_zhcn
    translations = {}
    for definition in FACTOR_DEFINITIONS.values():
        translations[definition['name']] = definition['zh_name']
        translations[definition['description']] = definition['zh_description']
    translations.update({description: FACTOR_DEFINITIONS[key]['zh_description']
                         for key, description in LEGACY_DESCRIPTIONS.items()})
    slay_zhcn.register_translations(translations)
    previous_text = getattr(s, 'localized_effect_text', lambda effect_id, field='description', fallback='': fallback)
    def effect_text(effect_id, field='description', fallback=''):
        return localized_effect_text(effect_id, field, previous_text(effect_id, field, fallback))
    s.localized_effect_text = effect_text
    for attr, field in (('_mission_effect_name', 'name'), ('_mission_effect_description', 'description')):
        previous = getattr(s, attr)
        @functools.wraps(previous)
        def visible_text(ctx, mid, effect_id, _previous=previous, _field=field):
            return s.localized_effect_text(effect_id, _field, _previous(ctx, mid, effect_id))
        setattr(s, attr, visible_text)
    import slay_assets_resolver
    if not getattr(slay_assets_resolver.effect_icon, '_apbm_wrapped', False):
        previous_icon = slay_assets_resolver.effect_icon
        def effect_icon(effect):
            if effect in FACTOR_DEFINITIONS:
                return str(Path(__file__).parent / FACTOR_DEFINITIONS[effect]['icon_asset'])
            return previous_icon(effect)
        effect_icon._apbm_wrapped = True
        slay_assets_resolver.effect_icon = effect_icon
    previous_shop_icon = getattr(s, 'shop_entry_icon', None)
    if previous_shop_icon is not None:
        @functools.wraps(previous_shop_icon)
        def shop_icon(name):
            effect = str(name).removeprefix('developer::')
            if effect in FACTOR_DEFINITIONS:
                return slay_assets_resolver.effect_icon(effect)
            return previous_shop_icon(name)
        s.shop_entry_icon = shop_icon
    old_merged = s._merged_nodes
    def legacy_completed(ctx, mid, row):
        if not is_expedition_finale(row, getattr(ctx, 'slay_config', {})) and any(e in FACTORS for e in row.get('mutators', ())):
            return False
        check = getattr(ctx, 'is_mission_completed', None)
        return row.get('_display_status') == 'completed' or bool(check and check(mid))
    @functools.wraps(old_merged)
    def merged(ctx):
        rows = old_merged(ctx)
        if not s.enabled(ctx):
            return rows
        run = getattr(ctx, 'slay_config', {})
        nonce = int(s.state(ctx).get('boon_purchases', {}).get('reroll', 0)) if s.state_ready(ctx) else 0
        return {mid: row if legacy_completed(ctx, mid, row) else apply_node(row, s.GOLDEN_GOOSE_MUTATIONS, run, nonce)
                for mid, row in rows.items()}
    s._merged_nodes = merged
    if hasattr(s, 'initialize_context'):
        old_initialize = s.initialize_context
        @functools.wraps(old_initialize)
        def initialize(ctx):
            result = old_initialize(ctx)
            if not (s.enabled(ctx) and s.state_ready(ctx)):
                return result
            state = s.state(ctx)
            changed = migrate_standard_risk(s, ctx, old_merged(ctx))
            keys = ('mutators', 'mutation_value', 'credit_reward', 'boss_factor_version')
            if getattr(ctx, 'slay_config', {}).get('game_mode') == 'endless':
                for row in state.get('endless', {}).get('choices', ()):
                    if is_boss(row) and (environment_for(row) or any(e in row.get('mutators', ()) for e in ENVIRONMENT_FACTORS) or not any(e in boss_pool(row, ctx.slay_config) for e in row.get('mutators', ()))):
                        updated = apply_node(row, s.GOLDEN_GOOSE_MUTATIONS, ctx.slay_config)
                        if updated != row:
                            row.update(updated)
                            changed = True
            else:
                for mid, row in old_merged(ctx).items():
                    if not is_boss(row, ctx.slay_config) or legacy_completed(ctx, mid, row):
                        continue
                    existing = [e for e in row.get('mutators', ()) if e in FACTORS]
                    eligible = boss_pool(row, ctx.slay_config)
                    if not environment_for(row) and not any(e in existing for e in ENVIRONMENT_FACTORS) and _RETIRED_OMEN not in row.get('mutators', ()) and any(e in eligible for e in existing) and (len(existing) == 1 or not is_expedition_finale(row, ctx.slay_config)):
                        continue
                    updated = apply_node(row, s.GOLDEN_GOOSE_MUTATIONS, ctx.slay_config)
                    if updated != row:
                        override = state.setdefault('node_effect_overrides', {}).setdefault(str(mid), {})
                        override.update({key: updated[key] for key in keys if key in updated})
                        changed = True
            if changed:
                s._persist_state(ctx)
            return result
        s.initialize_context = initialize
    old_allowed = s._mutation_allowed_for_mission
    @functools.wraps(old_allowed)
    def allowed(ctx, mid, effect):
        if effect == _RETIRED_OMEN:
            return False
        if effect in FACTORS:
            if developer_override(s, ctx, mid) == effect:
                return True
            row = s.node(ctx, mid) or {}
            if effect in ENVIRONMENT_FACTORS:
                return is_boss(row, ctx.slay_config) and environment_for(row) == effect and effect in row.get('mutators', ())
            return (is_boss(row, ctx.slay_config) or nightmare_risk(row,ctx.slay_config)) and effect in boss_pool(row, ctx.slay_config) and effect in row.get('mutators', ())
        return old_allowed(ctx, mid, effect)
    s._mutation_allowed_for_mission = allowed
    old_effective = s._effective_mutations
    @functools.wraps(old_effective)
    def effective(ctx, mid):
        effects = [e for e in old_effective(ctx, mid) if e != _RETIRED_OMEN]
        forced = developer_override(s, ctx, mid)
        if not forced:
            return effects
        if forced in ENVIRONMENT_FACTORS:
            return [e for e in effects if e not in ENVIRONMENT_FACTORS] + [forced]
        return [e for e in effects if e not in LEGACY_POOL] + [forced]
    s._effective_mutations = effective
    old_generator = s._generator_module
    def generator():
        result = old_generator()
        if result is not None:
            install_generator(result)
        return result
    s._generator_module = generator
    old_reroll = s._reroll_future_nodes
    @functools.wraps(old_reroll)
    def reroll(ctx, purchase_index):
        if ctx.slay_config.get('standard_commander_route') or ctx.slay_config.get('game_mode') == 'expedition':
            return old_reroll(ctx, purchase_index)
        before = old_merged(ctx)
        result = old_reroll(ctx, purchase_index)
        state = s.state(ctx)
        rows = old_merged(ctx)
        overrides = state.get('node_effect_overrides', {})
        for mid, override in overrides.items():
            original = before.get(int(mid), rows.get(int(mid), {}))
            combined = dict(original, **override)
            if is_boss(original):
                # The generic reroller can produce zero or fewer mutations.
                # A Boss preserves its original slot count, including its one
                # mandatory factor slot; no extra slot is appended for it.
                target = len(original.get('mutators', ()))
                mutations = list(combined.get('mutators', ()))[:target]
                gen = s._generator_module()
                if gen is not None:
                    forbidden, _ = gen._effect_exclusions_for_mission(combined)
                    legal = sorted(e for e in gen.MUTATORS if e not in FACTORS and e not in gen.DEFERRED_EFFECTS
                                   and e not in forbidden and e not in mutations)
                    rng = random.Random(node_seed(ctx.slay_config, combined, purchase_index))
                    while len(mutations) < target and legal:
                        legal = [e for e in legal if gen.mutation_compatible(e, mutations)]
                        if not legal:
                            break
                        effect = rng.choice(legal)
                        mutations.append(effect)
                        legal.remove(effect)
                combined['mutators'] = mutations
            updated = apply_node(combined, s.GOLDEN_GOOSE_MUTATIONS, ctx.slay_config, purchase_index, reroll=True)
            override.update({k: updated[k] for k in ('mutators', 'mutation_value', 'credit_reward', 'boss_factor_version') if k in updated})
        return result
    s._reroll_future_nodes = reroll
    # Ordinary shops exclude Boss factors. Free developer shops deliberately
    # allow selecting one through their isolated forced-test state.
    def boss_item(name):
        return any(e in str(name) for e in FACTORS)
    old_can = s.can_buy_shop_item
    s.can_buy_shop_item = lambda ctx, name, *a, **kw: False if boss_item(name) and not getattr(ctx, 'slay_config', {}).get('developer_mode', False) else old_can(ctx, name, *a, **kw)
    for attr in ('shop_candidates', 'shop_stock'):
        previous = getattr(s, attr)
        def filtered(*args, _previous=previous, **kwargs):
            ctx = args[0] if args else kwargs.get('ctx')
            if getattr(ctx, 'slay_config', {}).get('developer_mode', False):
                return _previous(*args, **kwargs)
            return [name for name in _previous(*args, **kwargs) if not boss_item(name)]
        setattr(s, attr, filtered)
    import slay_gear_rules
    previous_commands = slay_gear_rules.mission_native_commands
    def commands(module, ctx, mid):
        return previous_commands(module, ctx, mid) + [native_command(module, ctx, mid)]
    slay_gear_rules.mission_native_commands = commands

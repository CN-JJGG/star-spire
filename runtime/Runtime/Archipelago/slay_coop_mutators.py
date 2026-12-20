"""Independent adaptations of the supplied co-op trigger database; no co-op dependency."""
# id, source UserData id, English name, Chinese name, severity, English/Chinese effect.
MUTATORS = (
 ('coop_barrier','Barrier','Barrier','减伤屏障',2,'Enemy combat units gain a one-time barrier after their first hit, absorbing 200 damage for up to 10 seconds.','敌方作战单位首次受伤后获得一次屏障，吸收200点伤害，最多持续10秒。'),
 ('coop_concussive','ConcussiveAttacks','Concussive Attacks','震荡打击',2,'Enemy attacks slow your mobile units by 50% for 5 seconds.','敌方攻击使你的移动单位减速50%，持续5秒。'),
 ('coop_side_step','SideStep','Evasive Maneuvers','闪避机动',3,'Damaged enemy ground combat units blink to a nearby reachable position, at most once every 5 seconds. Heroes are excluded.','敌方地面作战单位受伤后闪现至附近可达位置，每5秒最多触发一次；英雄除外。'),
 ('coop_fear','Fear','Fear','无边恐惧',3,'Enemy attacks have a 20% chance to make your mobile units flee and stop attacking for 3 seconds. Each unit can be affected once every 8 seconds.','敌方攻击有20%概率使你的移动单位逃跑并停止攻击3秒，每个单位每8秒最多触发一次。'),
 ('coop_life_leech','LifeLeech','Life Leech','生命吸取',3,'Enemy combat units recover life equal to 50% of the damage they deal to your units, then shields if life is full.','敌方作战单位对你的单位造成伤害时，恢复相当于伤害量50%的生命值；生命值已满时恢复护盾。'),
 ('coop_diffusion','DamageBounce','Diffusion','伤害散射',3,'Living enemy combat units redirect 50% of incoming damage equally to nearby mobile units within 5 range, including yours.','存活的敌方作战单位将受到伤害的50%平均散射给5范围内的其他移动单位，包括你的单位。'),
 ('coop_avenger','Avenger','Avenger','复仇战士',4,'Enemy combat units gain a stack when another enemy combat unit dies within 3.5 range: +10% damage and attack speed, +1 armor; up to 10 stacks.','敌方作战单位附近3.5范围内的同伴死亡时，获得一层强化：伤害和攻击速度提高10%，护甲提高1，最多10层。'),
 ('coop_fatal_attraction','DeathPull','Fatal Attraction','致命勾引',3,'Dying enemy combat units briefly pull and disable your nearby ground and air units.','敌方作战单位死亡时，短暂牵引并瘫痪附近的己方地面和空中单位。'),
 ('coop_plague','Plague','Black Death','黑死病',4,'Enemy combat units have a 25% chance to infect your mobile units within 3 range on death. Infection deals 1% maximum life damage per second. Infected units spread it to your mobile units within 3 range when they die.','敌方作战单位死亡时有25%概率感染你3范围内的移动单位。感染使单位每秒损失最大生命值1%，并在死亡时感染你3范围内的其他移动单位。'),
 ('coop_silence','MomentOfSilence','Moment of Silence','默哀',2,'Dying enemy heroes disable attacks and abilities of your units within 8 range for 3 seconds.','敌方英雄死亡时，使你8范围内的单位无法攻击和使用技能，持续3秒。'),
 ('coop_black_fog','BlackFog','Black Fog','暗无天日',3,'Areas outside your current vision turn black again, including previously explored terrain. Unit sight range is unchanged.','当前视野之外的区域重新变黑，包括已经探索过的地形；不改变单位视野距离。'),
)
FLAG_BITS = {row[0]: 1 << (17+i) for i,row in enumerate(MUTATORS)}
EXTRA_MUTATORS = (('coop_propagators', 'Propagate', 'Propagators', '异形同化', 5, 'Propagators turn non-hero units and structures they touch into more propagators.', '同化体将接触到的非英雄单位和建筑变为更多同化体。'), ('coop_structure_steal', 'StructureSteal', 'Eminent Domain', '强行征用', 3, 'Enemy kills capture your destroyed structures at full life. Mission objective structures are excluded.', '敌人击毁你的建筑后，将其变为满生命值的敌方建筑；任务目标建筑除外。'), ('coop_cautious', 'AfraidOfTheDark', 'Afraid of the Dark', '极度谨慎', 2, 'Your units refuse orders targeting areas outside your current vision.', '你的单位拒绝执行指向当前视野之外区域的命令。'), ('coop_trick_or_treat', 'TrickOrTreat', 'Trick or Treat', '不给糖果就捣乱', 3, 'Civilians visit your candy bowl every 15 seconds. Refill 5 candies for 25 minerals. Visitors turn hostile when no candy remains.', '平民每15秒前来糖果碗索取糖果。花费25晶体矿可补充5份糖果；糖果耗尽时，来访者变为敌方单位。'), ('coop_evolution', 'Evolve', 'Transmutation', '力量蜕变', 4, 'Enemy combat units dealing damage can evolve into tougher units of the same race. Each unit checks a 10% chance at most once every 5 seconds.', '敌方作战单位造成伤害时，可能进化为同种族更强的单位；每个单位每5秒最多判定一次，概率10%。'), ('coop_tornadoes', 'Tornadoes', 'Twister', '龙卷风暴', 3, 'Four wandering tornadoes damage and push back your nearby mobile units.', '四股游荡的龙卷风伤害并击退附近的玩家移动单位。'), ('coop_lazy_workers', 'LazyWorkers', 'Lazy Workers', '上班偷睡', 2, 'Every 45 seconds your workers fall asleep and stop harvesting. Use the Wake Workers button to resume work.', '每45秒，你的工人陷入沉睡并停止采集；点击“唤醒工人”按钮恢复工作。'), ('coop_gift_exchange', 'GiftFight', 'Gift Exchange', '礼尚往来', 3, 'Gifts appear periodically. The first side to approach claims random resources, reinforcements or healing; enemies can claim them too.', '地图上周期性出现礼物；先靠近的一方获得随机资源、援军或恢复效果，敌人也能抢走礼物。'))
EXTRA_MUTATORS += (('era_unchanged', 'CustomEraUnchanged', "The Times Haven't Changed", '时代没变', 3, 'Nonstructure units on both sides become melee units with weapon range fixed at 0.5. Structures and laser drills are unaffected.', '敌我双方的非建筑单位变成近战单位，武器射程固定为0.5。建筑和激光钻机不受影响。'),)
EXTRA_MUTATORS += (('reverse_propagators', 'CustomReversePropagators', 'Reverse Propagators', '逆向同化体', 4, 'Reverse propagators randomly transform non-hero units on both sides once, keeping ownership. Structures are unaffected.', '逆向同化体将敌我双方单位随机变形一次，所属不变；英雄和建筑除外。'),)
EXTRA_MUTATORS += (('era_changed', 'CustomEraChanged', 'The Times Have Changed', '时代变了', 3, 'All melee weapon ranges on both sides are set to 5.', '敌我双方所有近战单位的武器射程改为5。'),)
EXTRA_BITS = {row[0]: 1 << i for i, row in enumerate(EXTRA_MUTATORS)}
from slay_coop_four import MUTATORS as _ADAPTED_COOP_MUTATORS, EXTRA_BITS as _ADAPTED_COOP_BITS
EXTRA_MUTATORS += _ADAPTED_COOP_MUTATORS
EXTRA_BITS.update(_ADAPTED_COOP_BITS)
SEVERITY_OVERRIDES = {'limited_bank': 4, 'nuclear_structures': 4, 'drakken_laser_drill_enemy': 6, 'dark_templar': 4, 'decay': 4, 'arms_race': 4, 'forced_variety': 4, 'tower_defense': 4, 'shrinkage': 6, 'active_enemies': 1, 'enemy_regeneration': 4, 'torrasque': 4, 'raynors_raiders': 7, 'odin_delayed_assault': 4, 'tosh_and_his_boys': 4, 'coop_barrier': 4, 'coop_side_step': 1, 'coop_fear': 2, 'coop_diffusion': 4, 'coop_lazy_workers': 3, 'coop_propagators': 6, 'reverse_propagators': 3}
MUTATORS=tuple((*r[:4],SEVERITY_OVERRIDES.get(r[0],r[4]),*r[5:]) for r in MUTATORS)
EXTRA_MUTATORS=tuple((*r[:4],SEVERITY_OVERRIDES.get(r[0],r[4]),*r[5:]) for r in EXTRA_MUTATORS)
ALL_MUTATORS = MUTATORS + EXTRA_MUTATORS

def install(s):
    import slay_zhcn
    # Whole paragraphs must precede generic word replacements, including when
    # embedded in a mission HUD tooltip with its title/source/markup.
    translations = {}
    for key, source, en, zh, severity, desc, zhdesc in ALL_MUTATORS:
        if key in {'era_unchanged', 'coop_plague'}:
            translations[en] = zh
            translations[desc] = zhdesc
    slay_zhcn.register_translations(translations)
    for key,source,en,zh,severity,desc,zhdesc in ALL_MUTATORS:
        s.EFFECT_BANK_BITS[key]=(5,0)
        s.EFFECT_DISPLAY_NAMES[key]=en
        s.EFFECT_DESCRIPTIONS[key]=desc
        s.GOLDEN_GOOSE_MUTATIONS[key]=severity


# Quota, contract, tutorial and gas collection achievement. Resource crates
# counted as objects do not depend on the player's bank.
_RESOURCE_GOALS = {
    "devil's playground", "cutthroat", "lab rat", "ghosts in the fog",
    "恶魔游乐场", "博弈", "神勇小白鼠", "雾中幽灵",
}

def has_resource_goal(mission, mission_id=None):
    if str(mission_id) in {"13","108","109","18","118","119","30","142","143","51","184","185"}:
        return True
    for key in ("mission_name", "short_name", "name", "map_file", "map_name"):
        value = str(mission.get(key) or "").lower().replace("’", "'").replace("（","(")
        value = value.replace(chr(92),"/").rsplit("/",1)[-1].split("(",1)[0].strip()
        if value in _RESOURCE_GOALS or value.removesuffix(".sc2map") in {
            "ap_devils_playground", "ap_cutthroat", "ap_lab_rat", "ap_ghosts_in_the_fog"
        }:
            return True
    return False

def propagator_allowed(mode, layer=None, act=None):
    """Layers are zero-based; acts are one-based. Missing generation context adds no gate."""
    if mode == 'expedition':
        return act is None or int(act) >= 2
    return layer is None or int(layer) >= 5

PROPAGATOR_CONFLICT_BLESSINGS = frozenset({"warfields_reinforcements", "zombies_blessing"})


ERA_MUTATIONS = frozenset({'era_unchanged', 'era_changed'})

def mutation_compatible(effect, existing):
    return effect not in ERA_MUTATIONS or not any(e in ERA_MUTATIONS and e != effect for e in existing)

def resolve_era_conflict(mutators, blessings, catalog, rng):
    """Keep the earlier range rule and replace the other with a legal peer."""
    if not ERA_MUTATIONS.issubset(mutators):return mutators
    result=list(mutators)
    keep=next(e for e in result if e in ERA_MUTATIONS)
    remove=next(e for e in ERA_MUTATIONS if e!=keep);index=result.index(remove)
    pool=[e for e in catalog if e not in result and mutation_compatible(e,result)
          and not (e=='squishy' and {'juggernaut','elite_soldiers','fortifications'}.intersection(blessings))
          and not (e=='coop_propagators' and PROPAGATOR_CONFLICT_BLESSINGS.intersection(blessings))]
    same=[e for e in pool if catalog[e]==catalog.get(remove,3)]
    if same or pool:result[index]=rng.choice(same or pool)
    else:result.pop(index)
    return result

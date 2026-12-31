"""Ordinary factor metadata for four standalone co-op adaptations.

These factors share the existing APRogue coop_extra_flags handshake.  They
have no campaign, mission, race, unit-unlock or Boss-only selection gate.
"""
from pathlib import Path

FUSION = 'COOP_FUSION_CARRIERS'
INSPIRATION = 'COOP_INSPIRATION_LEADERS'
GUARDED = 'COOP_GUARDED_ELITES'
KILLBOTS = 'COOP_BREAKABLE_KILLBOTS'

# id, source UserData id, English/Chinese name, severity, English/Chinese effect.
MUTATORS = (
    (FUSION, 'MutuallyAssuredDestruction', 'Mutually Assured Destruction', '相互摧毁', 4,
     'Some existing enemy combat units become fusion carriers. On death, they warn for 4 seconds, then deal 400 damage within radius 8.',
     '部分敌军携带聚变装置，阵亡4秒后爆炸，对8范围内的单位造成400点伤害。'),
    (INSPIRATION, 'Inspiration', 'Inspiration', '鼓舞人心', 3,
     'Some existing enemy combat units become giant leaders and inspire allies within radius 8, granting 25% attack speed and 2 armor.',
     '敌军中的巨型领袖使8范围内的友军攻速提高25%，护甲提高2。'),
    (GUARDED, 'HardenedWill', 'Hardened Will', '坚强意志', 4,
     'Some existing enemy combat units become giant elites with Voidcoat guards. Until all linked guards die, each hit on the elite deals at most 10 damage.',
     '部分敌方精英由虚空覆层守卫保护。消灭全部守卫前，精英每次最多受到10点伤害。'),
    (KILLBOTS, 'KillBots', 'Kill Bots', '杀戮机器人', 6,
     'Kill bots arrive every 180 seconds. On expanding maps the countdown starts in phase two, except on Rendezvous. They have 5,000 shields and 1,500 life. Broken shields never return. Each player combat unit they kill drains 500 shields; sacrificing combat units also works.',
     '杀戮机器人每180秒来袭一次。扩图关卡从第二阶段开始计时，《集合点》除外。每台机器人拥有5000护盾和1500生命。每击杀一名己方作战单位损失500护盾，破盾后无法恢复。'),
)
FACTORS = tuple(row[0] for row in MUTATORS)
SEVERITY = {row[0]: row[4] for row in MUTATORS}
EXTRA_BITS = {FUSION: 2048, INSPIRATION: 4096, GUARDED: 8192, KILLBOTS: 16384}
ICONS = dict(zip(FACTORS, (
    'mutuallyassureddestruction_coop.png', 'inspiration_coop.png',
    'hardenedwill_coop.png', 'killbots_coop.png',
)))


def flags(effects):
    """Pure, repeatable bit packing; unknown and repeated effects add no bits."""
    result = 0
    for effect in effects:
        result |= EXTRA_BITS.get(effect, 0)
    return result


def install(s):
    """Install presentation after the normal client registry is initialized."""
    if getattr(s, '_apcm4_installed', False):
        return
    s._apcm4_installed = True
    import slay_zhcn
    translations = {}
    for key, source, en, zh, severity, description, zh_description in MUTATORS:
        s.EFFECT_BANK_BITS[key] = (5, 0)
        s.EFFECT_DISPLAY_NAMES[key] = en
        s.EFFECT_DESCRIPTIONS[key] = description
        s.GOLDEN_GOOSE_MUTATIONS[key] = severity
        translations[en] = zh
        translations[description] = zh_description
    slay_zhcn.register_translations(translations)
    import slay_assets_resolver
    previous = slay_assets_resolver.effect_icon
    if not getattr(previous, '_apcm4_wrapped', False):
        def effect_icon(effect):
            if effect in ICONS:
                return str(Path(__file__).parent / 'slay_assets/effects' / ICONS[effect])
            return previous(effect)
        effect_icon._apcm4_wrapped = True
        slay_assets_resolver.effect_icon = effect_icon

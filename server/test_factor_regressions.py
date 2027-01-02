"""Checks for contract telemetry and the runtime factor overlays."""
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, call, patch
from xml.etree import ElementTree as ET

import test_save_durability  # Portable Archipelago runtime path.
import slay_boss_factors as factors
import slay_game_init as init
import slay_mapcache as cache


AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
GAME = (AP / "APRogue.galaxy").read_text("utf-8-sig")
CONTRACTS = (AP / "APRogueRelicExpansion.galaxy").read_text("utf-8-sig")
BOSS = (AP / "slay_boss_mutations/integration/Base.SC2Data/Scripts/APBossMutations.galaxy").read_text("utf-8-sig")


def body(source, name):
    header = re.search(r"^(?:bool|void|int|fixed) " + name + r"\([^()]*\) *\{", source, re.M)
    return source[header.end():].split("\n}", 1)[0]


class GasDisplay(unittest.IsolatedAsyncioTestCase):
    async def test_score_changes_only_for_active_contract_and_before_victory(self):
        score = SimpleNamespace(spent_vespene=735)
        bot = SimpleNamespace(slay_extensions_ready=True, chat_send=AsyncMock(), state=SimpleNamespace(score=score))
        await init.sync_bounty_gas(bot)
        bot.chat_send.assert_not_awaited()
        bot.slay_gas_contract = True
        await init.sync_bounty_gas(bot)
        await init.sync_bounty_gas(bot)
        score.spent_vespene = 751
        await init.sync_bounty_gas(bot)
        bot.mission_completed = True
        score.spent_vespene = 800
        await init.sync_bounty_gas(bot)
        self.assertEqual(bot.chat_send.await_args_list, [call("?SlayBounty gas 735"), call("?SlayBounty gas 751")])
        self.assertIn("g_aprgBountyKind[slot] == 16", body(CONTRACTS,"APRG_BountyConfig_Func"))
        self.assertIn("kind == 16) { cur = param;", body(CONTRACTS,"APRG_BountyUpdateObj"))

    async def test_failed_notification_retries_latest_score(self):
        bot = SimpleNamespace(slay_gas_contract=True, slay_extensions_ready=True,
                              chat_send=AsyncMock(side_effect=[OSError(), None]),
                              state=SimpleNamespace(score=SimpleNamespace(spent_vespene=500)))
        with patch("logging.Logger.exception"):
            await init.sync_bounty_gas(bot)
        self.assertFalse(hasattr(bot, "slay_gas_display"))
        bot.state.score.spent_vespene = 550
        bot.slay_gas_retry_after = 0
        await init.sync_bounty_gas(bot)
        self.assertEqual(bot.slay_gas_display, 550)


class FactorCatalog(unittest.TestCase):
    def test_quillgor_objectives_survive_global_modifiers(self):
        for unit_type in ("SpaceCowMedium", "SpaceCowSmall", "SpaceCowCorpse", "MediumTastyCorpse"):
            self.assertIn('"' + unit_type + '"', body(GAME, "APRG_IsQuillgorObjectiveType"))
        for file, functions in (
            ("APRogueCoop", ("APRG_CoopMobile", "APRG_CoopBlink")),
            ("APRogueCoopExtra", ("APRG_ExtraObjective",)),
            ("APRogueRelicExpansion", ("APRG_RelicDamageTarget",)),
            ("SpireVoidCurse", ("SpireVoidConvertUnit", "SpireVoidBirth")),
        ):
            source = (AP / (file + ".galaxy")).read_text("utf-8-sig")
            for fn in functions:
                self.assertIn("APRG_IsQuillgorObjective", body(source, fn), fn)
        self.assertIn("APRG_IsQuillgorObjective", body(BOSS, "APBM_NightmareEquip"))
        coop = (AP / "APRogueCoop.galaxy").read_text("utf-8-sig")
        extra = (AP / "APRogueCoopExtra.galaxy").read_text("utf-8-sig")
        self.assertIn("DroneCarcassHarvest", body(coop, "APRG_CoopHarvestingQuillgor"))
        sleep = body(extra, "APRG_ExtraTick").split("units = APRG_PlayerWorkers(player);", 1)[1]
        self.assertLess(sleep.index("APRG_CoopHarvestingQuillgor"), sleep.index('UnitBehaviorAdd(u, "SlayCoopSleeping"'))
        imperial = (AP.parents[1] / "BattleUI/Imperial/APRogueImperial.galaxy").read_text("utf-8-sig")
        self.assertIn("!APRG_IsQuillgorObjective(targetUnit)", imperial.split("UnitSetOwner(targetUnit", 1)[0])

    def test_mad_hq_health_and_half_life_countdown(self):
        key = next(k for k,v in cache._GROUND_BOSSES.items() if v == factors.MAD)
        data = b'<Catalog><CUnit id="AP_BM_MADZERG"><Mover value="Fly"/><LifeStart value="10000"/><LifeMax value="10000"/></CUnit></Catalog>'
        boss = ET.fromstring(cache._ground_boss(key, data)).find("CUnit")
        self.assertEqual([boss.find(f).get("value") for f in ("LifeStart", "LifeMax")], ["20000"] * 2)
        self.assertIn('unitType == "PrimalTownHall"', body(BOSS,"APBM_IsHQType"))
        self.assertIn("APBM_MAD_LOW_LIFE = 10000.0", BOSS)
        self.assertIn("<= APBM_MAD_LOW_LIFE", body(BOSS,"APBM_Tick"))
        self.assertIn("10000", factors.FACTOR_DEFINITIONS[factors.MAD]["zh_description"])
        catalog = ET.parse(AP / "SpireVoidCurse.xml")
        for sector in ("Empire", "Frontier"):
            key = "SpireNightmareMad" + sector
            buff = catalog.find(f'CBehaviorBuff[@id="{key}"]')
            self.assertEqual(buff.get("parent"), "SpireNightmare" + sector)
            self.assertEqual(buff.find('Modification/VitalMaxFractionArray[@index="Life"]').get("value"), "0")
            self.assertIn(key, body(BOSS, "APBM_NightmareEquip"))

    def test_fenrir_duration_and_mccree_research(self):
        royal = ET.parse(AP / "slay_royal_guard/units_b/Base.SC2Data/GameData/SlayRoyalUnitsB.xml")
        fear = royal.find('CBehaviorBuff[@id="AP_RG_ArtilleryMengskFear"]')
        self.assertEqual(fear.find("Duration").get("value"), "5")
        self.assertIsNone(fear.find("DurationOverride"))
        self.assertNotIn("AP_RG_MengskHERCDreadnoughtSuit", body(CONTRACTS,"APRG_BountyApplyResearch"))
        self.assertIn("AP_RG_HERCMengskGrappleCooldown", body(CONTRACTS,"APRG_BountyApplyResearch"))

    def test_research_lock_preserves_tier_grants(self):
        research = body(BOSS,"APBM_NightmareResearch")
        self.assertLess(research.index("TechTreeUpgradeAddLevel"), research.index("APBM_LockResearch"))
        lock = body(BOSS, "APBM_LockResearch")
        self.assertEqual(lock.count("TechTreeUpgradeAllow(p,key,false)"), 2)
        self.assertIn("i <= 5;", lock)
        equip = body(BOSS,"APBM_NightmareEquip")
        for key in ("UltraCapacitors","VanadiumPlating","TerranVehicleAndShip","SH_Stukov"):
            self.assertIn(key, equip)
        self.assertIn("if (apbmNightmare >= 2) { APBM_NormalizeCampaignResearch(p); }", equip)
        self.assertIn("libNtve_gf_PlayerIsEnemy", equip)

    def test_real_deaths_and_headquarters(self):
        proxy = body(GAME,"APRG_DeathProxy")
        for key in ("Missile", "Dummy", "Placeholder", "Placement", "AP_Nuke", "AP_AdeptPhaseShift", "APRoguePotionTargetCaster"):
            self.assertIn(key, proxy)
        self.assertNotIn('StringContains(kind,"Nuke"', proxy)
        self.assertIn("APRG_DeathProxy", body(GAME,"APRG_GameplayDeathAllowed"))
        for name, fn in (("SevenShell","NMDeath"),("APRogueRelicExpansion","APRG_RelicDeath_Func"),("APRogueMengskStatecraft","APRG_MS_Died_Func")):
            self.assertIn("APRG_GameplayDeathAllowed",body((AP / (name+".galaxy")).read_text("utf-8-sig"),fn))
        self.assertIn("APRG_IsTownHallType(link)", body(CONTRACTS,"APRG_RelicIsMainBase"))
        self.assertIn("HiveMindEmulator", body(GAME,"APRG_IsTownHallType"))

    def test_boss_identity_and_pack_budget(self):
        self.assertIn("APRG_RespawnBossExcluded", body(GAME,"APRG_QueueEnemyRespawn"))
        for key in ("Heroic", "MapBoss", "AP_BM_", "APRG_NoBossRespawn_"):
            self.assertIn(key, body(GAME,"APRG_RespawnBossExcluded"))
        for file in ("SpireCourt","SpireHost","SpireBrood","APRogueRelicExpansion","SevenShell"):
            self.assertIn("APRG_BlockBossRespawn", (AP/(file+".galaxy")).read_text("utf-8-sig"))
        wave = body(GAME,"APRG_SpawnDehakaPackWave")
        self.assertIn("elapsed < 360.0", wave)
        self.assertIn("elapsed >= 540.0 && !promoted", wave)
        self.assertIn("APRG_DehakaPackRoom()", wave)
        intervals = re.findall(r'return ([0-9.]+);',body(GAME,"APRG_DehakaPackInterval"))
        self.assertEqual(list(map(float,intervals)),[15,20,30,45,60])

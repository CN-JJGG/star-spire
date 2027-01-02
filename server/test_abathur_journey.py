"""Abathur deployments use the active journey, never the launcher preview file."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import test_save_durability
import slay_abathur as ab
import slay_commanders as commanders
import slay_console_security as security
from slay_run_options import validate_new_commander

# 测试自带的口令与公钥（patch 进去）；仓库里没有真实口令。
TEST_PASSWORD = "spire-test-passphrase"
TEST_PUBLIC_KEY = security.derive_public_key(TEST_PASSWORD)


class AbathurJourney(unittest.TestCase):
    def test_other_journeys_cannot_use_specimens_or_component_stock(self):
        from copy import deepcopy
        from facility import Facility
        from shop import Shop
        from slay_adventure_shop import offer_names
        import slay_abathur_parts as lab

        rules = SimpleNamespace(state=lambda c: c.slay_state)
        for mode, cid, active in product(("adventure","expedition","endless"), commanders.COMMANDERS, (True,False)):
            if mode != "endless" and cid == "abathur" and active:
                continue
            with self.subTest(mode=mode, commander=cid, active=active):
                ctx = SimpleNamespace(slay_state={"shop_stock":["ordinary"],"rooms":{"expedition":{}}},
                    slay_config=dict(game_mode=mode, commander_id=cid, commander_mode=active))
                before = deepcopy(ctx.slay_state)
                self.assertNotEqual(Facility(rules,ctx).commander,"abathur")
                self.assertIsNone(ab.deployment(rules,ctx))
                self.assertEqual(offer_names(rules,ctx),["ordinary"])
                self.assertEqual(lab.shelf(rules,ctx,5,{}),[])
                shop = Shop(rules,ctx)
                for key,kind in (("ab_part::horn","component"),("ab_boost::legs","catalyst")):
                    shop.quotes["stale"] = (key,100,kind)
                    self.assertFalse(shop.lock("stale")[0])
                    self.assertFalse(lab.purchase(rules,ctx,key,100,{})[0])
                with self.assertRaises(ValueError):
                    ab.save_plan(rules,ctx,ab.DEFAULTS["0"])
                self.assertEqual(ctx.slay_state,before)

    def test_unlock_is_separate_from_build(self):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", SLAY_PORTABLE_ROOT=tmp):
            self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
            security.reset_throttle()
            self.addCleanup(security.reset_throttle)
            with self.assertRaises(ValueError):
                validate_new_commander("abathur")
            folder = Path(tmp)/"Config"
            folder.mkdir()
            (folder/"abathur_lab.json").write_text(json.dumps(dict(version=1, name="old", parts={"back":"brood"})))
            # 旧版只写 version 的 abathur_lab.json 不再是解锁凭据，必须有签名授权
            with self.assertRaises(ValueError):
                validate_new_commander("abathur")
            security.write_grant(folder, "experiment:abathur",
                                 security.issue_grant(TEST_PASSWORD, "experiment:abathur"))
            validate_new_commander("abathur")
            rules = SimpleNamespace(state=lambda ctx: ctx.slay_state)
            def session(cid="abathur"):
                return SimpleNamespace(slay_state={}, slay_config=dict(commander_mode=True, commander_id=cid, game_mode="adventure"))
            a, b = session(), session()
            plan = {"name":"test", "parts":{"back":"wings"}}
            with patch("slay_expedition.transaction", side_effect=lambda s,c,f: f()):
                ab.save_plan(rules,a,plan)
                self.assertEqual(ab.deployment(rules,a)["2"],plan)
                self.assertEqual(ab.deployment(rules,b),ab.DEFAULTS)
                with self.assertRaises(ValueError):
                    ab.save_plan(rules,session("kerrigan"),plan)
                with self.assertRaises(ValueError):
                    ab.save_plan(rules,a,dict(name="invalid",parts={"arms":"wings"}))
                self.assertEqual(ab.deployment(rules,a)["2"],plan)
            self.assertIn("Roach",commanders.starting_units(commanders.COMMANDERS["abathur"]))

    def test_commander_access_needs_chain_or_signed_grant(self):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", SLAY_PORTABLE_ROOT=tmp):
            self.enterContext(patch.object(security, "PUBLIC_KEY_HEX", TEST_PUBLIC_KEY))
            security.reset_throttle()
            self.addCleanup(security.reset_throttle)
            config = Path(tmp)/"Config"
            config.mkdir()
            # 主线前三位初始可用；标准模式没有指挥官
            for commander in ("raynor", "kerrigan", "artanis", None):
                with self.subTest(commander=commander):
                    validate_new_commander(commander)
            for commander in ("mengsk", "abathur", "dehaka", "stukov"):
                with self.subTest(commander=commander), self.assertRaises(ValueError):
                    validate_new_commander(commander)
            # 旧版无签名的解锁文件一律无效
            for name in ("abathur_lab.json", "dehaka_lab_unlock.json", "stukov_lab_unlock.json",
                         "mengsk_code_unlock.json"):
                (config/name).write_text(json.dumps({"version": 1}), encoding="utf-8")
            for commander in ("mengsk", "abathur", "dehaka", "stukov"):
                with self.subTest(commander=commander), self.assertRaises(ValueError):
                    validate_new_commander(commander)
            # 蒙斯克：任意一位初始指挥官通关一周目都解锁。
            for cleared in ("raynor", "kerrigan", "artanis"):
                with self.subTest(cleared=cleared):
                    (config/"commander_progression.json").write_text(
                        json.dumps({"version": 1, "clears": {cleared: 1}}), encoding="utf-8")
                    validate_new_commander("mengsk")
            (config/"commander_progression.json").write_text(
                json.dumps({"version": 1, "clears": {"mengsk": 1, "nobody": 1}}), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                validate_new_commander("mengsk")
            self.assertIn("任意一位", str(caught.exception))
            # 损坏的通关记录不算数
            (config/"commander_progression.json").write_text("{oops", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_new_commander("mengsk")
            # 签名授权放行主线与实验版
            for scope, commander in (("commander:mengsk", "mengsk"), ("experiment:abathur", "abathur"),
                                     ("experiment:dehaka", "dehaka"), ("experiment:stukov", "stukov")):
                with self.subTest(scope=scope):
                    security.write_grant(config, scope, security.issue_grant(TEST_PASSWORD, scope))
                    validate_new_commander(commander)

    def test_all_deployable_models(self):
        models = set()
        checked = set()
        for values in product(*[(None,*ids) for ids in ab.NODES.values()]):
            parts = {key:v for key,v in zip(ab.NODES,values) if v}
            plan = ab.validated({"name":"wing","parts":parts})
            for body in ab.BODIES:
                spec = {**plan, "body":body}
                groups, air = ab.anatomy(spec)
                self.assertEqual(air, ("wings" in values or body in ab.AERIAL) and "legs" not in values)
                models.add((body, air, frozenset(groups)))
                if (body, air) not in checked:
                    self.assertEqual(ab.model_bytes(spec)[:4], b"43DM")
                    checked.add((body, air))
        self.assertEqual(len(checked),28)
        self.assertEqual(len(models),43008)

    def test_body_compatibility(self):
        for old, new in [("scout", "roach"), ("bulwark", "ravager")]:
            self.assertEqual(ab.chassis({"body":old}),new)
        for body in ab.BODIES:
            plan = ab.validated(dict(name="specimen",body=body,parts=dict(arms="claws",back="optic",spine="optic")))
            files = ab.catalog_changes(lambda _:None, {"2":plan})
            unit = ET.fromstring(files["Base.SC2Data/GameData/UnitData.xml"]).find("CUnit[@id='SpireAbathurSpecimen3']")
            self.assertEqual(unit.find("Sight").get("value"),"12")
            self.assertEqual(unit.find("Mover") is not None,body in ab.AERIAL)
            self.assertEqual(int(unit.find("LifeArmor").get("value")),1+ab.lab.FRAMES[body][9])

    def test_independent_production(self):
        old = dict(name="wing",body="roach",parts=dict(crown="crest",back="wings"))
        plans = ab.roster({"abathur_plan":old})
        self.assertEqual(plans["2"],old)
        plans["11"] = dict(name="tank",body="roach",parts=dict(legs="legs",arms="hooks",extra="tusks"))
        files = ab.catalog_changes(lambda key: b'<Catalog><CUnit id="Marine"/></Catalog>' if key.endswith("UnitData.xml") else None,plans)
        def tree(kind):
            return ET.fromstring(files["Base.SC2Data/GameData/"+kind+"Data.xml"])
        units = tree("Unit")
        self.assertIsNotNone(units.find("CUnit[@id='Marine']"))
        for base in ("AP_Larva","AP_Roach","AP_Drone","AP_Overlord"):
            self.assertIsNone(units.find(f"CUnit[@id='{base}']"))
        for base in ("AP_Hatchery","AP_Lair","AP_Hive"):
            card = units.find(f"CUnit[@id='{base}']/CardLayouts[@CardId='AbSp']")
            self.assertEqual(len(card),6)
            self.assertEqual(len({(b.get('Row'),b.get('Column')) for b in card}),6)
        for i in (1,2,3,12):
            key=ab.KEY+str(i)
            self.assertEqual(tree("Abil").find(f"CAbilTrain/InfoArray[@index='Train{i}']/Unit").get("value"),key)
            model=tree("Model").find(f"CModel[@id='{key}']/Model").get('value')
            self.assertTrue(files[model].startswith(b"43DM"))
        for i,plane in [(3,"Air"),(12,"Ground")]:
            first=units.find(f"CUnit[@id='{ab.KEY}{i}']/WeaponArray[@index='0']")
            weapon=tree("Weapon").find("CWeaponLegacy[@id='%s']"%first.get("Link"))
            self.assertTrue(weapon.find("TargetFilters").get("value").startswith(plane+","))
            self.assertEqual(weapon.find("Options[@index='Hidden']").get("value"),"0")
        self.assertEqual(units.find("CUnit[@id='SpireAbathurSpecimen2']/Food").get("value"),"8")

    def test_full_roster_cards_and_air_armor(self):
        plans = ab.roster({})
        self.assertEqual(list(plans), ["0", "1"])
        for i,body in enumerate(("roach","roach","guardian","devourer","brutalisk","swarmhost",
                                 "mutalisk","leviathan","broodlord","ravager"),2):
            parts = {"back":"wings","head":"jaws"}
            if i % 2:
                parts["legs"]="legs"
            plans[str(i)] = dict(name="测试"+str(i),body=body,parts=parts)
        files = ab.catalog_changes(lambda key: None,plans)
        def tree(kind):
            return ET.fromstring(files["Base.SC2Data/GameData/"+kind+"Data.xml"])
        units, actors, buttons = map(tree, ("Unit","Actor","Button"))
        for base in ("AP_Hatchery","AP_Lair","AP_Hive"):
            card = units.find(f"CUnit[@id='{base}']/CardLayouts[@CardId='AbSp']")
            self.assertEqual(len(card),14)
            self.assertEqual(len({(b.get("Row"), b.get("Column")) for b in card}),14)
            for i in range(12):
                key = ab.KEY + str(i+1)
                cmd = card.find(f"LayoutButtons[@Face='{key}']")
                self.assertEqual(cmd.get("AbilCmd"), ab.TRAIN+",Train"+str(i+1))
                actor = actors.find(f"CActorUnit[@id='{key}']")
                self.assertEqual(actor.find("UnitIcon").get("value"), buttons.find(f"CButton[@id='{key}']/Icon").get("value"))
                flying = ab.anatomy(plans[str(i)])[1]
                self.assertEqual(actor.find("LifeArmorIcon") is not None, flying)
                self.assertEqual(units.find(f"CUnit[@id='{key}']/LifeArmorName").get("value").endswith("AirArmor"),flying)

    def test_old_slots_and_duplicates(self):
        old = ab.validated(dict(name="old",parts=dict(head="crest",arms="blades",back="brood")))
        self.assertEqual(old["parts"],dict(crown="crest",extra="blades",back="brood"))
        for body in ("", "../test", None):
            with self.assertRaises(ValueError):
                ab.validated(dict(name="old",parts={},body=body))
        for duplicate in ("wings","brood"):
            plan = dict(name="pair",parts=dict(back=duplicate,spine=duplicate))
            changes = ab.catalog_changes(lambda key: None,{"2":plan})
            unit = ET.fromstring(changes["Base.SC2Data/GameData/UnitData.xml"]).find("CUnit[@id='SpireAbathurSpecimen3']")
            self.assertAlmostEqual(float(unit.find("LifeRegenRate").get("value")),0.2734+(3+2)*int(duplicate=="brood"))
            self.assertAlmostEqual(float(unit.find("Speed").get("value")),3.263 if duplicate=="wings" else 2.25)


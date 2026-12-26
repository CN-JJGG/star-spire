import test_initial_shop
from test_victory_reward_optional import JourneyCase

LEGENDARY_RANGE = """Graduating Range (Siege Tank)
Advanced Ballistics (Liberator)
UED Missile Technology (Liberator)
Enhanced Targeting (Earthsplitter Ordnance)
Artillery Ducts (Bile Launcher)
Eye of Wrath (Wrathwalker)
Stabilized Electrodes (Stalwart)
Seismic Spines (Lurker)
Seismic Sonar (Infested Siege Tank)
Prolonged Dispersion (Guardian)
Progressive Tri-Lithium Power Cell (Diamondback)
Ares-Class Targeting System (Goliath)
Combat Sensor Array (Scout/Oppressor/Caladrius/Mist Wing)
Gravity Sling (Tempest)
Interplanetary Range (Tempest)
PROGRESSION::mercenary_upgrade::sniper_mercenaries
PROGRESSION::mercenary_upgrade::support_crew
PROGRESSION::royal_firebat_mengsk_bearclaw_nozzles_upgrade
PROGRESSION::protoss_tech_reaverscarabperegrination
stukov_heart::upgrade::AresClassTargetingSystem
Whimsical Spines
Legendary Research: Spine Rifling
Legendary Research: Stretchy Spines
Legendary Research: Interplanetary Fortress
Legendary Research: Defender""".splitlines()


class RangeBalance(JourneyCase):
    async def test_range_technology(self):
        from slay_item_quality import grade
        s,c,_ = self.open_journey([1],[])
        for name in LEGENDARY_RANGE:
            with self.subTest(name=name):
                self.assertEqual(grade(s,name),5)
                for index,price in [(2,400),(4,600)]:
                    c.slay_config.update(difficulty_preset=index)
                    self.assertEqual(s.price_for_item(name,c),price)
        self.assertNotEqual(grade(s,"PROGRESSION::iron_nest_range"),5)

    def test_weapon_deltas(self):
        import slay_mapcache as cache
        from pathlib import Path
        from xml.etree import ElementTree as ET
        catalog = Path(cache.__file__).with_name("SlayBugfixes.xml")
        tuned = ET.fromstring(cache._range_tech_catalog(catalog.read_bytes()))
        for upgrade, weapon, amount in (
            ("AP_LaserTargetingSystemSiegeTank", "AP_CrucioShockCannon", 2),
            ("AP_LiberatorImprovedAARange", "AP_LiberatorMissileLaunchers", 3),
            ("AP_TempestGravitySling", "AP_TempestPurifier", 6),
            ("AP_TempestInterplanetaryRange", "AP_TempestPurifierGround", 6),
            ("AP_LurkerRange", "AP_Lurker", 5),
            ("AP_BileLauncherArtilleryDucts", "AP_BileLauncherBombardment", 6),
        ):
            with self.subTest(upgrade=upgrade):
                node = tuned.find(f"CUpgrade[@id='{upgrade}']/EffectArray[@Reference='Weapon,{weapon},Range']")
                self.assertEqual(float(node.attrib["Value"]), amount)


    def test_range_exemptions(self):
        import slay_mapcache as cache
        data = b"""<Catalog>
        <CUpgrade id="AP_TempestGravitySling">
          <EffectArray Reference="Abil,Cast,Range" Value="8"/>
          <EffectArray Reference="Weapon,Test,MinimumRange" Value="1"/>
        </CUpgrade>
        <CUpgrade id="APRogueIM_EarthRangeUnlocked">
          <EffectArray Reference="Weapon,APRogueIM_ArtilleryMengskBombardment,Range" Value="25"/>
        </CUpgrade></Catalog>"""
        self.assertEqual(cache._range_tech_catalog(data), data)

    def test_small_deltas_keep_original_value(self):
        import slay_mapcache as cache
        for name in ("AP_TempestGravitySling", "AP_HotSGroovedSpines", "AP_DragoonRange", "AP_AresClassWeaponsSystem"):
            for amount in (0.5, 1, 2, 3, 3.75):
                data = (f'<CUpgrade id="{name}"><EffectArray Reference="Weapon,Test,Range" '
                        f'Value="{amount}"/></CUpgrade>').encode()
                self.assertEqual(cache._range_tech_catalog(data), data)

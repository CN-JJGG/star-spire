"""Regression boundaries for map previews and the generated SC2 dependency."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET
import os

import test_save_durability
import route_view
import slay_mapcache as cache
from worlds.sc2.mission_tables import MissionFlag


class TacticalBriefing(TestCase):
    def test_terrain_origin_scale_and_hostile_hqs(self):
        import struct
        info = b'IpaM' + bytes(32) + b'Black\0Korhal\0' + struct.pack('<4i', 10, 5, 110, 55)
        objects = b"""<PlacedObjects>
            <ObjectUnit Player="0" UnitType="Hatchery" Position="41,29,0"/>
            <ObjectUnit Player="1" UnitType="AP_CommandCenter" Position="30,45,0"/>
            <ObjectUnit Player="3" UnitType="Hatchery" Position="100,10,0"/>
            <ObjectUnit Player="4" UnitType="Nexus" Position="90,20,0"/>
            <ObjectUnit UnitType="MineralField" Position="20,30,0"/>
            <ObjectUnit UnitType="MineralField" Position="22,30,0"/>
            <ObjectUnit UnitType="RichVespeneGeyser" Position="111,0,0"/>
            </PlacedObjects>"""
        data = route_view._terrain_intel(info, objects, (200,100), ('zerg',))
        self.assertEqual(data, dict(width=100, height=50, sites=[
            dict(kind='base',x=20,y=20), dict(kind='danger',x=90,y=90),
            dict(kind='minerals',x=11,y=50)]))
        self.assertIsNone(route_view._terrain_intel(info, objects, (200,200), ('zerg',)))
        self.assertIsNone(route_view._terrain_intel(info[:42], objects, (200,100), ()))
        self.assertEqual(route_view._terrain_intel(info, b'bad', (200,100), ())['sites'], [])

    def test_escort_uses_complete_descending_waypoints_only(self):
        import struct
        info = b'IpaM' + bytes(32) + b'Black\0Meinhoff\0' + struct.pack('<4i', 0, 0, 100, 100)
        def route(count):
            points = ''.join(f'<ObjectPoint Name="Colonist Route {i:03}" Position="20,{i},0"/>' for i in range(count))
            return route_view._terrain_intel(info, f'<Objects>{points}</Objects>', (100,100), ())
        self.assertNotIn('escortRoute', route(21))
        self.assertEqual(route(22)['escortRoute'][0], [20,79])
        self.assertEqual(route(22)['escortRoute'][-1], [20,100])

    def test_relief_uses_camera_bounds_and_flips_south_to_north(self):
        import base64
        import struct
        raw = struct.pack('<4sIII48x', b'SMAP', 102, 3, 2) + b''.join(
            struct.pack('<hH', h, 3) for h in (500, -1, 0, 500, 1, 2))
        self.assertEqual(base64.b64decode(route_view._relief(raw,1,0,2,1)), bytes([170,255,0,85]))
        self.assertIsNone(route_view._relief(raw[:-1],1,0,2,1))
        self.assertIsNone(route_view._relief(raw,1,0,3,1))

    def test_missing_map_does_not_block_briefing(self):
        with patch.dict(os.environ, {"SC2PATH": str(Path(__file__).parent)}):
            for link in ("ap_missing", "../ap_outside"):
                mission = SimpleNamespace(map_file=link, flags=MissionFlag.VsTerran)
                self.assertEqual(route_view.battlefield_preview(mission), {})

    def test_telegraph_does_not_halve_native_cooldowns(self):
        path = next(p for p in cache._TARRASQUE_STATS if p.endswith("AbilData.xml"))
        src = b"""<Catalog><CAbilEffectInstant id="AP_BM_Tarrasque_DevoursChildrenConsume">
            <Cost><Cooldown TimeUse="90"/></Cost><CastIntroTime value="1.5"/>
            <AutoCastRange value="16"/></CAbilEffectInstant></Catalog>"""
        ability = ET.fromstring(cache._ground_boss(path,src))[0]
        self.assertEqual(ability.find("Cost/Cooldown").get("TimeUse"), "90")
        self.assertEqual(ability.find("CastIntroTime").get("value"), "4")
        self.assertEqual(ability.find("AutoCastRange").get("value"), "8")
        self.assertEqual(ability.find("UninterruptibleArray[@index='Cast']").get("value"), "1")
        src = b"""<Catalog>
          <CEffectEnumArea id="AP_BM_Tarrasque_DevoursChildrenConsumeSearch"><AreaArray Radius="12"/></CEffectEnumArea>
          <CEffectCreatePersistent id="AP_BM_Tarrasque_DevoursChildrenConsumeCreatePersistent"><PeriodCount value="5"/></CEffectCreatePersistent>
          </Catalog>"""
        effects = ET.fromstring(cache._ground_boss(path.replace("AbilData","EffectData"),src))
        self.assertEqual(effects[0][0].get("Radius"), "8")
        self.assertEqual(effects[1][0].get("value"), "3")

    def test_mad_life_is_not_relative_to_local_base_values(self):
        path = next(k for k,v in cache._GROUND_BOSSES.items() if v=="AP_BM_MADZERG")
        src = b'<Catalog><CUnit id="AP_BM_MADZERG"><Mover value="Fly"/><LifeMax value="10000"/></CUnit></Catalog>'
        unit = ET.fromstring(cache._ground_boss(path,src))[0]
        for key in ("LifeStart", "LifeMax"):
            self.assertEqual(unit.find(key).get("value"), "20000")

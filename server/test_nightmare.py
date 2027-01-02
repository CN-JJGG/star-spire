import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from unittest.mock import patch
from test_victory_reward_optional import JourneyCase


class Nightmare(JourneyCase):
    async def test_lock(self):
        from generate import generation_options
        request=dict(version=1,mode="expedition",preset=0,commander="raynor",races=["terran"],
                     name="test",player="test",custom=dict(difficulty="easy",developer_mode=True))
        opts=generation_options(dict(request,nightmare=True))
        self.assertEqual((opts["difficulty_preset"],opts["starting_credits"],opts["victory_credit_reward_multiplier"]),(5,400,0.8))
        flags=opts["content_options"]
        self.assertEqual((flags["tech_price_5"],flags["tech_draw_limit"],flags["nightmare"]),(600,2,True))
        self.assertFalse(flags.get("developer_mode"))
        self.assertEqual(generation_options(request)["difficulty"],"easy")

    async def test_factors(self):
        import slay_boss_factors as b
        from slay_void_curse import void_curse_command
        from worlds.sc2.mission_tables import lookup_id_to_mission
        s,c,_=self.open_journey([1],[])
        cfg=c.slay_config
        cfg.update(game_mode="expedition",nightmare=True,victory_credit_reward_multiplier=0.8)
        for file in b._HOST_MAPS:
            mid=next(i for i,m in lookup_id_to_mission.items() if m.map_file==file)
            act=3 if file=="ap_salvation" else 4
            row=dict(mission_id=mid,act=act,boss=True,mutators=[])
            row=b.apply_node(row,{},cfg)
            self.assertEqual(len(set(row["mutators"])),act-1)
            self.assertIn(b.HOST,row["mutators"])
            self.assertEqual(row,b.apply_node(row,{},cfg))
            with patch.object(s,"node",return_value=row):
                self.assertEqual(set(s._effective_mutations(c,mid)),set(row["mutators"]))
                cmd=b.native_command(s,c,mid).split()
                self.assertEqual(cmd[3:],["3","3"])
                if act==4:
                    self.assertIn(b.DEHAKAS_PACK,row["mutators"])
                    self.assertIn(cmd[2],["1","2","5"])
        for act in (1,2,3):
            row=dict(mission_id=1,act=act,boss=True,mutators=[])
            self.assertEqual(len(set(b.apply_node(row,{},cfg)["mutators"])),2)
            row.update(high_risk=True,boss=False)
            count=sum(bool(b.apply_node(row,{},dict(cfg,run_seed=i))["mutators"]) for i in range(1000))
            self.assertTrue(255<count<345 if act>=2 else count==0,count)
            with patch.object(s,"node",return_value=row):
                cmd=void_curse_command(s,c,1)
                if act==1:self.assertIsNone(cmd)
                else:self.assertEqual(cmd.split()[3],"3")
        row=dict(mission_id=1,act=2,boss=False,high_risk=False)
        with patch.object(s,"node",return_value=row):
            self.assertEqual(void_curse_command(s,c,1).split()[3],"2")

    async def test_all_in_generated_route_sends_third_curse_and_second_sector_research(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from generate import generation_options
        import SlayTheStarCraft as generator
        import slay_expedition as expedition
        from slay_game_init import apply_extensions, mission_start_packet, prepare_barrier
        from slay_void_curse import void_curse_command
        from worlds.sc2.mission_tables import SC2Mission

        candidates, *_ = generator.load_archipelago_catalog(
            Path(generator.__file__).parent, {'terran', 'protoss', 'zerg'}, True)
        for race, mission in [('terran', SC2Mission.ALL_IN), ('zerg', SC2Mission.ALL_IN_Z),
                              ('protoss', SC2Mission.ALL_IN_P)]:
            with self.subTest(race=race):
                opts = generation_options(dict(version=1, mode='expedition', preset=0, races=[race],
                    commander='raynor', nightmare=True, player='QC', name='QC', seed='20261229'))
                args = SimpleNamespace(**opts, races=list(opts['selected_races']), race_swap=True,
                    content_settings=opts['content_options'], mutation_frequency_multiplier=opts['mutation_frequency'],
                    blessing_frequency_multiplier=opts['blessing_frequency'])
                plan = expedition.generate(generator, candidates, args, args.seed)
                config = generator.build_run_json('QC', args.seed, max(k[0] for k in plan), args.difficulty,
                    plan, [], [], args.races, True, args.starting_credits,
                    victory_credit_reward_multiplier=args.victory_credit_reward_multiplier)
                config.update(args.content_settings)
                expedition.finish_config(config, plan)
                mid = mission.id
                s, c, _ = self.open_journey([mid], [])
                c.slay_config = json.loads(json.dumps(config))
                row = s.node(c, mid)
                self.assertEqual((row['act'], row['boss'], row['high_risk']), (2, True, True))
                self.assertEqual(args.difficulty, 'brutal')
                bot = SimpleNamespace(ctx=c, mission_id=mid, chat_send=AsyncMock(), slay_init_retry_after=0)
                await prepare_barrier(bot)
                expected = '?SlayHelp voidcurse AAAAAAAAAAAAAAA 3 0'
                bot.chat_send.assert_awaited_once_with(expected)
                _, flags = mission_start_packet(s, c, mid, mission.race.value)
                bot.slay_pending_native = (flags, mission.race.value)
                await apply_extensions(bot)
                self.assertTrue(bot.slay_extensions_ready)
                packets = [call.args[0] for call in bot.chat_send.await_args_list[1:]]
                self.assertEqual(packets.count(expected), 1)
                boss, = [packet for packet in packets if packet.startswith('?SlayBossFactors ')]
                self.assertEqual(boss.split()[3:], ['2', '2'])
                self.assertIn('?NMShell ' + '0' * 66 + ' 2 1', packets)
                c.slay_config['nightmare'] = False
                self.assertEqual(void_curse_command(s, c, mid), '?SlayHelp voidcurse AAAAAAAAAAAAAAA 2 0')

    async def test_research_uses_saved_route_sector_not_void_curse(self):
        import slay_boss_factors as b
        from slay_void_curse import void_curse_command

        s, c, _ = self.open_journey([1], [])
        cfg = c.slay_config
        cfg.update(game_mode="expedition", nightmare=True, victory_credit_reward_multiplier=0.8)
        for act, tier in ((1, "1"), (2, "2"), (3, "3"), (4, "3")):
            for high_risk, boss in ((False, False), (True, False), (False, True)):
                cfg["nodes"]["1"].update(act=act, high_risk=high_risk, boss=boss, mutators=[])
                # Existing runs store the sector but not a derived research level.
                c.slay_config = json.loads(json.dumps(cfg))
                with self.subTest(act=act, high_risk=high_risk, boss=boss):
                    self.assertEqual(b.native_command(s, c, 1).split()[4], tier)
                    if act == 2:
                        curse = void_curse_command(s, c, 1)
                        self.assertEqual(curse.split()[3], "3" if high_risk or boss else "2")
        cfg.update(standard_commander_route=True, choice_layers=31)
        c.slay_config = cfg
        for layer, tier in ((7, "1"), (8, "2"), (15, "2"), (16, "3"), (31, "3")):
            cfg["nodes"]["1"].update(layer=layer, boss=False, high_risk=False)
            self.assertEqual(b.native_command(s, c, 1).split()[4], tier)
        cfg.pop("nightmare")
        cfg["nodes"]["1"].update(layer=0, act=1, mutators=[])
        self.assertEqual(b.native_command(s, c, 1), "?SlayBossFactors 1 0")

    def test_native_research_and_campaign_duplicates(self):
        ap = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
        script = (ap / "slay_boss_mutations/integration/Base.SC2Data/Scripts/APBossMutations.galaxy").read_text("utf8")
        section = script.split("int apbmNightmare = 0;", 1)[1].split("bool APBM_Config", 1)[0]
        levels = dict(re.findall(r"if \(level == (\d)\) \{ apbmNightmareResearchLevel = (\d);", section))
        self.assertEqual(levels, {"2": "3", "3": "5"})
        self.assertIn("i <= apbmNightmareResearchLevel", section)
        self.assertIn('key = "AP_" + key;', section)
        self.assertIn('TechTreeUpgradeAddLevel(p,"SpireNightmare"+family,missing)', section)
        self.assertIn("int excess = 6 - apbmNightmareResearchLevel;", section)
        self.assertIn("if (!apbmNightmareUpgraded[p])", section)
        self.assertIn('if (p == player && apbmNightmare >= 2)', section)
        self.assertIn('if (apbmNightmare >= 2)', section)
        catalog = ET.parse(ap / "SpireVoidCurse.xml")
        families = set(re.findall(r'APBM_NightmareResearch\(p,"(\w+)"\);', section))
        self.assertEqual(len(families), 16)
        for family in families:
            fallback = catalog.find(f'CUpgrade[@id="SpireNightmare{family}"]')
            self.assertEqual(fallback.get("parent"), family)
            self.assertEqual(fallback.find("MaxLevel").get("value"), "5")
        fixes = [u for u in catalog.findall("CUpgrade") if u.get("id", "").startswith("SpireNightmareNormalize")]
        self.assertEqual(len(fixes), 12)
        deltas = {}
        for fix in fixes:
            self.assertIn(f'TechTreeUpgradeAddLevel(p,"{fix.get("id")}",excess)', section)
            self.assertEqual(fix.find("MaxLevel").get("value"), "3")
            for effect in fix.findall("EffectArray"):
                ref = effect.get("Reference")
                delta = int(effect.get("Value"))
                if ref.endswith("Level"):
                    # Unsigned level fields ignore negative additions in SC2.
                    self.assertEqual((effect.get("Operation"), delta), ("Subtract", 1))
                    delta = -delta
                else:
                    self.assertEqual(effect.get("Operation", "Add"), "Add")
                    self.assertLess(delta, 0)
                deltas[ref] = delta
        # Both campaigns grant a Devil Dog one armor and campaign tanks
        # ten blast damage per level. Check the displayed level independently.
        for target in (3, 5):
            copies = 6 - target
            self.assertEqual(6 + copies * deltas["Unit,DevilDog,LifeArmor"], target)
            self.assertEqual(6 + copies * deltas["Unit,DevilDog,LifeArmorLevel"], target)
            self.assertEqual(60 + copies * deltas["Effect,ArcliteShockCannonBlast,Amount"], target * 10)

    async def test_limits(self):
        import slay_checkpoint_cards as cards
        import slay_adventure_gear as gear
        import slay_battle_supplies as supplies
        import slay_meta_tech as meta
        from slay_expedition import records
        from slay_shop_stock import owned_technology_pool
        s,c,_=self.open_journey([1],[])
        c.slay_config.update(game_mode="expedition",commander_mode=True,commander_id="raynor",
                             nightmare=True,enable_potions=True,races=["terran"])
        with patch.object(s,"_persist_state",return_value=True):
            self.assertFalse(s.can_buy_shop_item(c,meta.EXTRA_OPTION))
            self.assertNotIn(meta.EXTRA_OPTION,owned_technology_pool(s,c,list(meta.TECH),s._item_table(),set()))
            row=dict(loc=1,mid=1)
            with patch.object(meta,"active_level",return_value=1):
                cards.draw(s,c,row,list(meta.TECH))
                self.assertEqual(len(row["cards"]),2)
            data=gear.gear(s,c)
            data["support"]=["tactical_2801"]*6
            records(s,c)["battle_supplies"]=dict(claimed=[],offers={})
            receipt=supplies.receive_drops(s,c,1,dict(potion="tactical_2801"))
            self.assertTrue(receipt["potion_received"])
            self.assertEqual(len(data["support"]),6)
            self.assertEqual(supplies.stored(s,c),{})

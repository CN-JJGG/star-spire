"""Regression checks for the campaign-only Kerrigan combat overlay."""
from collections import deque
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree

AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
sys.path.insert(0, str(AP))
import slay_kerrigan_swarm as swarm


class SwarmChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = (AP / "SpireKerriganSwarm.galaxy").read_text("utf8")
        cls.raw = (AP / "SpireKerriganSwarm.xml").read_text("utf8")
        cls.xml = ElementTree.fromstring(cls.raw)
        cls.starts = {int(k): int(t) for k, t in re.findall(r"KhDue\[(\d+)\]=(\d+);", cls.script)}
        cls.periods = {int(k): int(t) for k, t in re.findall(
            r"Kh(?:Interval|WaveReady)\((\d+),(\d+)[,)]", cls.script)}
        cls.lifetime = int(cls.xml.find("CBehaviorBuff[@id='KhBrood']/Duration").get("value"))

    def test_localization_and_catalog(self):
        self.assertEqual(self.raw, swarm.catalog())
        strings = swarm.strings()
        for token in re.findall(r'KhNotice\("(\w+)"\)', self.script):
            self.assertTrue(strings["Slay/Kh/" + token])
        self.assertTrue(all(strings["Slay/Kh/Will"+str(i)] for i in range(1,7)))
        for buff in self.xml.findall("CBehaviorBuff"):
            if buff.find("InfoFlags[@index='Hidden']") is None:
                self.assertTrue(strings[buff.find("Name").get("value")])
                self.assertTrue(strings[buff.find("Tooltip").get("value")])
                self.assertTrue(buff.find("InfoIcon").get("value").endswith(".dds"))
        for token in re.findall(r'(?:KhBenefit|UnitBehaviorAdd)\(\w+,"(Kh\w+)"[,)]', self.script):
            self.assertIsNotNone(self.xml.find(f"CBehaviorBuff[@id='{token}']"),token)

    def test_council_first_wave_and_fifteen_minute_budgets(self):
        from slay_kerrigan_catalog import FIRST_SUPPORT, QUEENS
        self.assertEqual(len(FIRST_SUPPORT),len(QUEENS))
        starts, periods = self.starts, self.periods.copy()
        def count(slot, delay=0):
            return len(range(starts.get(slot,periods[slot])+delay,901,periods[slot]))
        for index,slot in ((0,1),(2,7),(3,5),(5,9),(6,10),(7,13)):
            self.assertIn(str(starts[slot])+' 秒',FIRST_SUPPORT[index])
        self.assertEqual(len(set(starts.values())),len(starts))
        self.assertIn('else { KhHatch("AP_Baneling",2,home,false); }',self.script)
        self.assertEqual((count(1)*2,count(5)*3,count(9,4),count(13)*3),(44,36,7,24))
        self.assertEqual((count(4),count(6),count(7)),(5,3,10))
        self.assertIn("KhInterval(10,delay)",self.script)
        for interval,m,v,total in [(90,125,60,(1250,600)),(90,175,85,(1750,850)),(75,175,85,(2100,1020))]:
            periods[10]=interval
            self.assertEqual((count(10)*m,count(10)*v),total)
        self.assertIn('amount=MinI(amount,18-APRG_CountNearbyLarva',self.script)
        injection = self.script.split('void KhSpawnLarva(int amount) {', 1)[1].split('void KhSwarmPulse', 1)[0]
        self.assertIn('UnitBehaviorAdd(KhHome,"AP_QueenSpawnLarva",KhHome,amount)', injection)
        self.assertNotIn('UnitBehaviorSpawn(', injection)
        self.assertIn('remainder="KhRemainder_"+link;',self.script)
        self.assertNotIn(11,periods)  # independent, finite legion schedule

    def test_leader_loss_does_not_stop_guard_replacements(self):
        defense = self.script.split("void KhDefense(")[1].split("\n}")[0]
        self.assertEqual(self.periods[12], 90)
        delay = defense.index("KhSeconds<KhRespawn")
        self.assertIn("KhReinforceGuard(home,1,false)", defense[:delay])
        self.assertIn("KhHeavyNext=KhSeconds+KhPeriodForQueen(180)", defense[:delay])
        self.assertIn("KhRespawn=KhSeconds+120", defense)
        self.assertIn("APRG_TryAttackDeploymentPosture", defense)
        self.assertNotRegex(defense, r"KhHatch\([^\n]+,false\)")

    def test_reinforcements_use_combat_units_and_their_own_arrival(self):
        # AP_Aberration exists for card overlays only and turns into a 1-HP fallback.
        self.assertNotIn('"AP_Aberration"', self.script)
        self.assertIn('link=="AP_InfestedAbomination"', self.script)
        self.assertEqual(re.findall(r'KhHatch\("AP_InfestedAbomination",(\d+),', self.script), ["1", "2"])
        self.assertNotIn("APRG_BeginSummonArrival(KhLevi", self.script)
        self.assertIsNotNone(self.xml.find("CModel[@id='AP_LeviathanBirth']/Model"))
        for arm in 'ABCD':
            host=self.xml.find(f"CActorSite[@id='AP_HotSLeviathanTentacle{arm}LaunchSite']/Host")
            self.assertEqual(host.get("Subject"), "::scope.AP_HotSLeviathanTentacle"+arm)
        self.assertNotIn('SoundLink("NydusWorm_Birth"', self.script)
        self.assertIn('AnimBracketStart KhUnload', self.script)
        self.assertIn('AnimBracketStop KhUnload', self.script)

    def test_council_orders_and_free_supply(self):
        shared = (AP / "APRogue.galaxy").read_text("utf8")
        spawn = self.script.split("unit KhHatchGroup(", 1)[1].split("\n}", 1)[0]
        self.assertLess(spawn.index("APRG_MakeGroupUncommandable(g)"), spawn.index("if (reserve)"))
        lock = shared.split("void APRG_MakeGroupUncommandable(unitgroup group) {", 1)[1].split("\n}", 1)[0]
        self.assertIn("APRG_ExemptReinforcement(u)", lock)
        morph = shared.split("bool APRG_SupplyMorph_Func(", 1)[1].split("\n}", 1)[0]
        self.assertLess(morph.index("c_unitStateUsingSupply, false"), morph.index("APRG_Uncommandable_"))
        self.assertLess(morph.index("APRG_Uncommandable_"), morph.index("c_unitStateSelectable, false"))
        self.assertIn("KhReleaseGuard(guard)", self.script)
        flagship = self.script.split("bool KhHatchLeviathan(bool test,bool run) {", 1)[1].split("\n}", 1)[0]
        self.assertIn('UnitCreate(1,"AP_HotSLeviathan"', flagship)
        self.assertNotIn("Uncommandable", flagship)
        self.assertIn("KhLeviathan()!=null || KhRebirth>0", flagship)

    def test_lost_tunnel_keeps_one_pending_wave(self):
        tunnel = self.script.split("void KhTunnel(")[1].split("\n}")[0]
        self.assertIn("KhNydusCount==0 && KhInterval(9,120)", tunnel)
        self.assertLess(tunnel.index("KhNydusCount=KhSeconds+4"), tunnel.index("UnitCreate("))
        release = tunnel.split("if (KhNydusCount>0 && KhNydusCount<=KhSeconds)")[1]
        self.assertLess(release.index("KhCanMuster("), release.index("at=home"))
        self.assertLess(release.index("at=home"), release.index("KhServing(KhWorm)"))
        self.assertLess(release.index("KhHatchGroup("), release.index("KhNydusCount=0"))
        self.assertIn("KhDue[9]=KhSeconds+KhPeriodForQueen(120)-4", release)

    def test_legion_rotation_and_expansion(self):
        script=self.script
        self.assertIn("KhArmySize<=0 || KhSeconds<KhArmyNext",script)
        self.assertIn("squads=MinI(2+KhArmySize/5,KhArmySize)",script)
        self.assertIn("KhArmySize<2*squads && KhArmySent==squads",script)
        self.assertIn("if (KhArmySent>=KhArmySize) { KhArmySent=0; }",script)
        self.assertIn("KhArmyNext=KhSeconds+60",script)
        self.assertIn("KhArmySize<=2) { KhArmyNext=KhSeconds+90",script)
        self.assertIn("KhArmySize==20) { KhArmyNext=KhSeconds+45",script)
        self.assertIn("slot=112;slot<c_khTrackedLimit",script)
        self.assertIn("c_khTrackedLimit=172",script)
        self.assertIn("KhExit[slot]=KhSeconds+90",script)
        self.assertLess(script.index("    KhSweep();"),script.index("    KhSwarmPulse(home);"))
        for size in range(1,21):
            with self.subTest(size=size):
                wave=min(size,2+size//5)
                interval=45 if size==20 else 90 if size<=2 else 60
                cursor=0
                last=[-100]*size
                picks=[]
                for second in range(45 if size==20 else 90,1801,interval):
                    n=size-wave if size<2*wave and cursor==wave else wave
                    self.assertEqual(n, min(wave,sum(second-x>=90 for x in last)))
                    for _ in range(n):
                        self.assertGreaterEqual(second-last[cursor],90)
                        last[cursor]=second
                        picks.append(cursor)
                        cursor=(cursor+1)%size
                    self.assertLessEqual(sum(second-x<90 for x in last)*5,60)
                self.assertEqual(picks[:2*size],list(range(size))*2)
                self.assertEqual(wave*5,min(5*size,(10,15,20,25,30)[size//5]))

    def test_thirty_minutes_of_saturated_reinforcement_timers(self):
        # Stress the actual admission sizes, taking the maximum empress bonus
        # every time, even for waves whose partial bonuses normally alternate.
        sizes = {int(slot): int(size) + int(bonus) for slot, size, bonus in
                 re.findall(r"KhWaveReady\((\d+),\d+,(\d+),(\d+)\)", self.script)}
        tunnel = re.search(r"KhCanMuster\(9,(\d+),(\d+)\)", self.script)
        self.assertIsNotNone(tunnel)
        sizes[9] = sum(map(int, tunnel.groups()))
        self.assertIn("if (council && KhForm==3 && !reserve)",self.script)
        order = (1, 2, 3, 4, 7, 5, 6, 9, 13)  # KhSwarmPulse order
        self.assertEqual(set(sizes), set(order))
        self.assertEqual(sizes[9], 20)
        self.assertIn("KhTicket[i]<KhTicket[slot]", self.script)
        self.assertIn("KhDue[slot]=KhSeconds+1", self.script)
        self.assertIn("KhDue[slot]=KhSeconds+delay", self.script)
        self.assertIn("broodling && KhWaiting>0", self.script)
        self.assertIn("16-UnitGroupCount(KhBroodlings", self.script)
        self.assertIn("UnitGroupRemove(KhBroodlings,u)", self.script)

        for rank in (0, 1, 2):
            with self.subTest(calling_rank=rank):
                periods = {k: (self.periods[k] * (100 - rank * 8) + 99) // 100 for k in order}
                due = {k: self.starts.get(k, periods[k]) for k in order}
                due[9] += 4
                sent = {k: [] for k in order}
                waiting = {}  # one ticket per timer, oldest first
                active = deque()
                alive = broodlings = longest_wait = 0
                end = 30 * 60
                # At most two lifetimes of troops ahead, plus a tick per timer.
                grace = 2 * self.lifetime + len(order)
                for now in range(1, end + grace + 1):
                    while active and active[0][0] <= now:
                        _, count, parasites = active.popleft()
                        alive -= count
                        broodlings -= parasites
                    budget = 56 if now < 240 else 72
                    for k in order:
                        if due[k] > now or due[k] > end:
                            continue
                        waiting.setdefault(k, due[k])
                        if k != next(iter(waiting)) or alive + sizes[k] > budget:
                            continue
                        longest_wait = max(longest_wait, now - waiting.pop(k))
                        sent[k].append(now)
                        due[k] = now + periods[k]
                        alive += sizes[k]
                        active.append((now + self.lifetime, sizes[k], 0))
                    # Three kills can hatch up to four broodlings with the empress.
                    if not waiting and now <= end:
                        n = min(4, 16 - broodlings, budget - alive)
                        if n:
                            active.append((now + self.lifetime, n, n))
                            broodlings += n
                            alive += n
                    self.assertLessEqual(alive, budget)
                    self.assertLessEqual(broodlings, 16)
                self.assertFalse(waiting)
                self.assertGreater(longest_wait, 0)  # exercise actual contention
                self.assertLessEqual(longest_wait, grace)
                for k, times in sent.items():
                    self.assertGreater(len(times), 1, k)
                    self.assertGreater(due[k], end, k)
                    self.assertTrue(all(b-a >= periods[k] for a, b in zip(times, times[1:])), k)

    def test_leviathan_price_and_mutually_exclusive_stages(self):
        tip=swarm.strings()["Slay/Kh/Help"]
        self.assertEqual(swarm.strings()["Slay/Kh/Leviathan"], "孵化利维坦")
        for key,cost,short in (("Minerals",400,"矿"),("Vespene",250,"气")):
            self.assertIn(str(cost)+short,tip)
            self.assertIn(f'c_playerProp{key})<{cost}',self.script)
            self.assertIn(f'c_playerProp{key},c_playerPropOperAdd,-{cost}',self.script)
        for suffix,life in (('Base',0.2),('',0.4)):
            node=self.xml.find(f"CBehaviorBuff[@id='KhLeviathan{suffix}']/Modification/VitalMaxFractionArray")
            self.assertAlmostEqual(float(node.get('value')),life)
        self.assertIn('else { KhBenefit(KhLevi,"KhLeviathanBase",1); }',self.script)

    def test_world_resistance_and_validators(self):
        validators = {n.get("id") for n in self.xml if n.tag.startswith("CValidator")}
        for edge in self.xml.findall(".//ValidatorArray")+self.xml.findall(".//CombineArray"):
            self.assertIn(edge.get("value"),validators)
        for gene in (0, 3):
            for worlds in range(1, 5):
                rank = worlds + gene
                reduction = self.xml.find(f"CBehaviorBuff[@id='KhVoid{rank}']/DamageResponse")
                self.assertAlmostEqual(float(reduction.get("ModifyFraction")), 1 - rank*.05)
                self.assertEqual(reduction.find("ValidatorArray").get("value"),"KhHybrid")

    def test_army_watch_covers_exactly_the_equipped_army_effects(self):
        talents = (AP / "SpireKerriganTalents.galaxy").read_text("utf8")
        army = talents.split("void KhArmy(")[1].split("\n}")[0]
        empower = self.script.split("void KhEmpower(")[1].split("\n}")[0]
        gate = self.script.split("bool KhNeedsArmyRefresh(")[1].split("\n}")[0]
        pattern = r"Kh(?:Rank|World|Queen|Gene)\[\d+\]"
        self.assertEqual(set(re.findall(pattern, army + empower)), set(re.findall(pattern, gate)))
        self.assertIn("KhForm==3", gate)
        self.assertIn("KhPower>=20", gate)
        self.assertIn("KhWatchArmy=KhNeedsArmyRefresh();", self.script)
        self.assertIn("if (KhWatchArmy) { KhRefreshArmy(); }", self.script)
        self.assertIn("if (KhWatchArmy || KhGene[4])", self.script)
        self.assertLess(empower.index("if (APRG_IsEpilogueStoryUnit(u)) { return; }"), empower.index("KhArmy(u);"))

    def test_reclaim_dead_summons_before_reuse_or_when_handle_disappears(self):
        release = self.script.split("void KhReleaseSlot(")[1].split("\n}")[0]
        self.assertLess(release.index('DataTableValueRemove(true,"APRG_Uncommandable_"'), release.index('if (u==null)'))
        for group in ("KhGuards", "KhOfficers", "KhInvaders", "KhLandingForce", "KhHuntingForce",
                      "KhTroops", "KhBroodlings", "KhPendingTroops", "g_aprgAlliedSupport",
                      "g_aprgSupplyExempt", "g_aprgHostileRaiders", "g_aprgSlaySpawnedEnemies"):
            self.assertIn(f"UnitGroupRemove({group},u)", release)
        track = self.script.split("void KhTrack(")[1].split("\n}")[0]
        self.assertLess(track.index("KhReleaseSlot(i);"), track.index("KhTag[i]=UnitGetTag(u)"))
        sweep = self.script.split("void KhSweep(")[1].split("\n}")[0]
        self.assertIn("if (u==null && KhTag[i]==0) { continue; }", sweep)
        self.assertLess(sweep.index("KhReleaseSlot(i);"), sweep.index("UnitRemove(u);"))

    def test_dispatch_does_not_query_map_while_all_summons_are_landing(self):
        dispatch = self.script.split("void KhDispatch(")[1].split("\n}")[0]
        self.assertLess(dispatch.index("SpireTerranArrival"), dispatch.index("APRG_EnemyTargetableStructures"))
        self.assertIn("if (!airReady && !groundReady)", dispatch)
        self.assertEqual(dispatch.count("APRG_EnemyTargetableStructures"), 1)

    def test_profile_binding(self):
        for field, size in (("KhQueen",8),("KhGene",12)):
            ids = {int(v) for v in re.findall(field+r'\[(\d+)\]',self.script)}
            self.assertEqual(ids,set(range(1,size+1)))
        self.assertIn("if (KhOwner!=0 || p<=0)",self.script)
        self.assertIn("SpireNightPaused || GameIsMissionTimePaused()",self.script)
        self.assertIn("!APRG_IsEpilogueStoryUnit(u)",self.script)
        self.assertIn('"APRG_KerriganSupport_"',self.script)
        self.assertIn("!APRG_GameplayDeathAllowed(u)",self.script)

    def test_lifetime_and_scheduling_guards(self):
        self.assertIn(f"int duration={self.lifetime};",self.script)
        self.assertIn("int budget=72;",self.script)
        self.assertIn("KhSeconds<240) { budget=56;",self.script)
        self.assertIn("unit[c_khTrackedLimit] KhHandles;",self.script)
        self.assertIn("n=MinI(n,40-UnitGroupCount(KhInvaders",self.script)
        self.assertIn("KhNextThreat=KhSeconds+60;",self.script)
        self.assertIn("KhMarch=MaxI(KhMarch,KhNextThreat);",self.script)
        for timer in ("KhMarch", "KhHunt", "KhNuke", "KhFleet"):
            self.assertRegex(self.script,rf"if \([^\n]*KhSeconds>={timer}\b[^\n]*KhSeconds>=KhNextThreat")
        self.assertIn('KhNextThreat=KhImpact+45;',self.script)
        self.assertIn('KhNextThreat=KhLandTime+45;',self.script)
        self.assertIn('KhSweep();',self.script)


if __name__ == "__main__":
    unittest.main()

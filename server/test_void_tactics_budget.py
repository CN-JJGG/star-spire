"""Void-curse caster scheduling, including the shipped Night Terrors clock adapter."""
from pathlib import Path
import re
import runpy
import unittest


AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
SOURCE = (AP / "SpireVoidCurse.galaxy").read_text("utf-8-sig")
SLICES = int(re.search(r"const int c_spireVoidTacticSlices = (\d+);", SOURCE)[1])
BUDGET = int(re.search(r"const int c_spireVoidTacticBudget = (\d+);", SOURCE)[1])


def body(name, source=SOURCE):
    signature = re.search(rf"^(?:bool|void|int) {name}\([^()]*\) \{{", source, re.M)
    return source[signature.end():].split("\n}", 1)[0]


def rotation(group, ticks, dead=()):
    """Model the one-based Galaxy group, including compaction after removal."""
    credit = cursor = 0
    for _ in range(ticks):
        if not group:
            credit = cursor = 0
        quota, credit = divmod(credit + len(group), SLICES)
        visited = []
        for _ in range(min(quota, BUDGET)):
            cursor %= len(group)
            if group[cursor] in dead:
                group.pop(cursor)
            else:
                visited.append(group[cursor])
                cursor += 1
        yield visited


class VoidTacticsBudgetTest(unittest.TestCase):
    def test_in_flight_escorts_survive_void_conversion(self):
        convert = body("SpireVoidConvertUnit")
        gate = convert.index("if (SpireVoidOwnsMagazine(u))")
        self.assertLess(gate, convert.index('UnitCreateEffectUnit(u,"SpireVoidTo"'))
        self.assertIn('UnitBehaviorAdd(u,"SpireVoidVeteran"', convert[gate:].split("}", 1)[0])
        self.assertNotIn('UnitAbilityRemove(u,"BroodLord', SOURCE)
        owners = body("SpireVoidOwnsMagazine")
        self.assertIn('CatalogEntryClass(c_gameCatalogAbil,ability)', owners)
        self.assertNotIn("UnitMagazineCount(", owners)
        self.assertIn('SpirePrepareBroodLord(u,"AP_")', body("SpireVoidFinalize"))
        self.assertIn('return "AP_BroodLord"', SOURCE)

    def test_dynamic_abilities_reuse_before_budget_and_verify_after_add(self):
        room = body("SpireVoidAbilityRoom")
        self.assertIn("const int c_spireVoidAbilityBudget = 23;", SOURCE)
        self.assertIn("UnitAbilityCount(u) <= c_spireVoidAbilityBudget-needed", room)
        self.assertIn('CatalogFieldValueCount(c_gameCatalogUnit,UnitGetType(u),"AbilArray",UnitGetOwner(u)) < c_spireVoidAbilityBudget', room)
        ensure = body("SpireVoidEnsureAbility")
        self.assertEqual(SOURCE.count("UnitAbilityAdd("), 1)
        guards = ["!UnitIsValid(u)", "UnitAbilityExists(u,link)", "!CatalogEntryIsValid(c_gameCatalogAbil,link)",
                  "!SpireVoidAbilityRoom(u,1)", "UnitAbilityAdd(u,link)", "return UnitAbilityExists(u,link);"]
        self.assertEqual([ensure.index(g) for g in guards], sorted(ensure.index(g) for g in guards))
        self.assertNotIn("UnitAbilityGet(", ensure)
        self.assertNotIn("UnitAbilityRemove(", ensure)
        self.assertIn("SpireVoidEnsureAbility(u,a)", body("SpireVoidPrepare"))
        restore = body("SpireVoidRestoreKit")
        self.assertIn('"AP_Hallucination"', restore)
        self.assertIn("SpireVoidEnsureAbility(u,link)", restore)

    def test_failed_attachment_stops_dependent_orders(self):
        brood = body("SpirePrepareBroodLord")
        for guard in ("!SpireVoidAbilityRoom(u,2)", "!SpireVoidEnsureAbility(u,queue)", "!SpireVoidEnsureAbility(u,hangar)"):
            self.assertLess(brood.index(guard), brood.index("UnitAbilityEnable(u,queue"))
        prepare = body("SpireVoidPrepareCaster")
        self.assertIn('k=="AP_SentryAiur"', prepare)
        self.assertLess(prepare.index("SpireVoidEnsureAbility(u,automatic)"), prepare.index("OrderSetAutoCast"))
        self.assertLess(prepare.index("UnitOrderIsValid(u,toggle)"), prepare.index("UnitIssueOrder(u,toggle"))
        self.assertIn("UnitAbilityExists(u,AbilityCommandGetAbility(OrderGetAbilityCommand(o)))", body("SpireVoidIssue"))
        self.assertIn("if (!SpireVoidEnsureAbility(u,abil)) { return null; }", SOURCE)
        calls = re.findall(r"(?m)^ +([a-z]+) *=[ ]*SpireVoidBurrowOrder\([^;]+;\s*if \(([^\n]+)", SOURCE)
        self.assertEqual(len(calls), 3)
        for local, condition in calls:
            self.assertTrue(condition.startswith(f"{local}!=null && UnitOrderIsValid(u,{local})"), condition)

    def test_dense_sentry_uses_surviving_orders_without_adding_native_abilities(self):
        helper = SOURCE.split("string SpireVoidSentryAbility(", 1)[1].split("\n}", 1)[0]
        convert = body("SpireVoidConvertUnit")
        branch = convert[convert.index('if (form=="AP_SentryAiur"'):convert.index("if (SpireVoidOwnsMagazine(u))")]
        self.assertIn('CatalogFieldValueCount(c_gameCatalogUnit,form,"AbilArray",p)>=c_spireVoidAbilityBudget', branch)
        self.assertIn('UnitBehaviorAdd(u,"SpireVoidVeteran",u,1);', branch)
        self.assertIn('UnitGroupAdd(spireVoidCasters,u);', branch)
        self.assertIn('SpireVoidCast(u,"AP_SentryAiur");', body("SpireVoidTactics"))
        checks = ['kind=="AP_SentryAiur"', 'UnitAbilityExists(u,preferred)',
                  'kind!="Sentry" && kind!="SentryAiur"', '!UnitHasBehavior(u,"SpireVoidVeteran")',
                  'UnitAbilityExists(u,nativeLink)', 'UnitAbilityExists(u,variant)']
        self.assertEqual([helper.index(item) for item in checks], sorted(helper.index(item) for item in checks))
        self.assertNotIn("UnitAbilityAdd", helper)
        self.assertNotIn("SpireVoidEnsureAbility", helper)
        cast = body("SpireVoidCast")
        self.assertIn('SpireVoidSentryAbility(u,"AP_GuardianShieldVoid","GuardianShield","GuardianShieldVoid")', cast)
        self.assertIn('SpireVoidSentryAbility(u,"AP_ForceFieldSentry","ForceField","ForceFieldSentry")', cast)
        self.assertIn('a!="" && SpireVoidIssue(u,Order(AbilityCommand(a,0)))', cast)
        self.assertIn('if (a!="") { SpireVoidArea(u,a,SpireVoidSeen(u,"Ground",9)', cast)

    def test_cadence_and_limit(self):
        tick = body("SpireVoidPulseTactics")
        self.assertIn("spireVoidTacticCredit += count;", tick)
        self.assertIn("MinI(c_spireVoidTacticBudget,spireVoidTacticCredit / c_spireVoidTacticSlices)", tick)
        self.assertIn("spireVoidTacticCredit % c_spireVoidTacticSlices", tick)
        self.assertIn("spireVoidTacticCursor % count", tick)
        self.assertIn("UnitGroupUnit(spireVoidCasters,spireVoidTacticCursor + 1)", tick)
        self.assertIn("while (remaining > 0 && count > 0)", tick)
        self.assertIn("remaining -= 1;", tick)
        self.assertEqual((SLICES, BUDGET), (8, 24))
        for size in range(SLICES * BUDGET + 1):
            group = list(range(size))
            batches = list(rotation(group, SLICES * 2))
            self.assertEqual(sum(batches, []), group * 2)
            self.assertLessEqual(max(map(len, batches)), BUDGET)

    def test_overload_has_no_starvation_or_catch_up_spike(self):
        group = list(range(1003))
        batches = rotation(group, 42 + SLICES)
        first = sum((next(batches) for _ in range(42)), [])
        self.assertEqual(first[:len(group)], group)
        group[:] = [10]
        self.assertEqual(sum(batches, []), [10])

    def test_dead_units_do_not_skip_their_immediate_successor(self):
        tick = body("SpireVoidPulseTactics")
        for group in ("spireVoidGarrison", "spireVoidAttackers", "spireVoidCasters"):
            self.assertIn(f"UnitGroupRemove({group},u)", tick.split("else {")[0])
        self.assertIn("spireVoidTacticCursor += 1;", tick.split("else {")[1])
        death = body("SpireVoidForgetSpawnType")
        self.assertLess(death.index("!EventUnitDamageDeathCheck(c_deathTypeMorph)"),
                        death.index('DataTableValueRemove(true,"SpireVoidAdvance"'))
        group = list(range(24))
        dead = {0, 1, 4, 7, 8, 23}
        live = [n for n in group if n not in dead]
        visits = sum(rotation(group, SLICES * 2, dead), [])
        self.assertEqual(group, live)
        self.assertEqual(visits[:len(live)], live)

    def test_assault_and_rift_non_casters_leave_groups_only_on_final_death(self):
        self.assertIn("UnitGroupAdd(spireVoidAttackers,u)", body("SpireVoidWatchAttacker"))
        self.assertIn("UnitGroupAdd(spireVoidGarrison,member)", SOURCE)
        death = body("SpireVoidForgetSpawnType")
        final = death.index("!EventUnitDamageDeathCheck(c_deathTypeMorph)")
        for group in ("spireVoidGarrison", "spireVoidAttackers"):
            remove = death.index(f"UnitGroupRemove({group},EventUnit())")
            self.assertLess(final, remove)
            self.assertLess(remove, death.index("if (spireVoidCasters"))
        self.assertNotIn("UnitGroupRemove(spireVoidCasters", death)

    def test_removed_void_units_cleanup_after_automatic_group_removal(self):
        start = body("SpireVoidStart")
        hook = 'TriggerAddEventUnitRemoved(TriggerCreate("SpireVoidRemoved"), null);'
        self.assertEqual(SOURCE.count(hook), 1)
        self.assertLess(start.index("if (spireVoidActive)"), start.index(hook))
        self.assertLess(start.index("spireVoidActive=true;"), start.index(hook))
        removed = body("SpireVoidRemoved")
        self.assertIn('SpireVoidAssaultKey(u)+"Retry"', removed)
        self.assertIn('SpireVoidClearAssaultWatch(u)', removed)
        self.assertNotIn("UnitGroupHasUnit", removed)
        self.assertNotIn("EventUnitDamageDeathCheck", removed)
        self.assertIn("SpireVoidForgetSpawnKeys(u)", removed)
        self.assertIn("SpireVoidForgetSpawnKeys(EventUnit())", body("SpireVoidForgetSpawnType"))
        for kind in ("Expected_", "SpawnTypeKey", "NydusStock_", "RiftStock_", "BirthDeadline_"):
            self.assertIn("SpireVoid" + kind, body("SpireVoidForgetSpawnKeys"))

    def test_death_tags_survive_all_same_event_readers_and_morph(self):
        source = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        death = body("APRG_Death_Func", source)
        for guard in ("APRogueAiurScatterDummy", "!APRG_GameplayDeathAllowed(dead)", "!APRG_PlayerMacroBaseReady(player)"):
            self.assertLess(death.index("APRG_RetireDeathTag(dead)"), death.index(guard))
        self.assertIn("!EventUnitDamageDeathCheck(c_deathTypeMorph)", body("APRG_RetireDeathTag", source))
        self.assertIn("APRG_RetireDeathTag(EventUnit())", body("APRG_TimedLifeCleanup_Func", source))
        self.assertIn("g_aprgDeathTrigger == null", body("APRG_MarkTimedLife", source))
        self.assertEqual(source.count("APRG_RegisterRemovedCleanup();"), 2)
        self.assertIn("TriggerAddEventUnitRemoved(g_aprgRemovedCleanup, null)", body("APRG_RegisterRemovedCleanup", source))
        removed = body("APRG_RemovedCleanup_Func", source)
        self.assertIn("APRG_QueueDeathTag(UnitGetTag(EventUnit()))", removed)
        self.assertNotIn("EventUnitDamage", removed)
        self.assertNotIn("Death_Func", removed)
        self.assertIn("APRG_FlushDeathTags()", body("APRG_FastBoonTick_Func", source))
        self.assertIn("UnitGroupRemove(g_aprgApocalypseUnits, EventUnit())", removed)
        for key in ("LastAttacker", "WorkerExpiry", "HadTimedLife", "BasicZombie", "ZombieApocalypse"):
            self.assertIn(f'DataTableValueExists(true, "APRG_{key}_"', body("APRG_QueueDeathTag", source))
            fragment = f'DataTableValueRemove(true, "APRG_{key}_"'
            self.assertNotIn(fragment, death)
            self.assertIn(fragment, body("APRG_FlushDeathTags", source))
        self.assertIn('DataTableGetUnit(true, "APRG_LastAttacker_"', death)

    def test_deferred_death_tag_budget_wrap_and_burst(self):
        source = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        capacity = int(re.search(r"const int c_aprgDeathBatch = (\d+);", source)[1])
        flush = body("APRG_FlushDeathTags", source)
        quota = int(re.search(r"MinI\(g_aprgDeathReady, g_aprgDeathRead \+ (\d+)\)", flush)[1])
        self.assertLess(flush.index("g_aprgDeathRead += 1"), flush.index("g_aprgDeathReady = g_aprgDeathWrite"))
        self.assertIn("g_aprgDeathWrite - g_aprgDeathRead < c_aprgDeathBatch", body("APRG_QueueDeathTag", source))
        self.assertIn('DataTableValueRemove(true, key)', flush)
        ring, spill, released = [0] * capacity, {}, []
        read = ready = write = 0
        for count in [1, 230, 1307, 18] + [22] * 80 + [0] * 10:
            for _ in range(count):
                if write - read < capacity:
                    self.assertFalse(ring[write % capacity])
                    ring[write % capacity] = write + 1
                else:
                    spill[write] = write + 1
                write += 1
            before = read
            while read < min(ready, before + quota):
                released.append(ring[read % capacity] or spill.pop(read))
                ring[read % capacity] = 0
                read += 1
            self.assertLessEqual(read - before, quota)
            self.assertLessEqual(read, ready)
            ready = write
        self.assertFalse(spill)
        self.assertFalse(any(ring))
        self.assertEqual(released, list(range(1, write + 1)))

    def test_apocalypse_only_counts_its_own_clipped_spawns(self):
        source = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        self.assertEqual(source.count("UnitGroupAdd(g_aprgApocalypseUnits, u)"), 1)
        self.assertIn("UnitGroupAdd(g_aprgApocalypseUnits, u)", body("APRG_TagZombieApocalypseGroup", source))
        self.assertIn("UnitGroupRemove(g_aprgApocalypseUnits, dead)", body("APRG_RetireDeathTag", source))
        self.assertNotIn("g_aprgApocalypseUnits", body("APRG_SpawnZombie", source))
        spawn = body("APRG_SpawnZombieApocalypse", source)
        self.assertLess(spawn.index("room <= 0"), spawn.index("APRG_FindAnyHostileOwner"))
        self.assertIn("MinI(room, RandomInt(1, 3))", spawn)
        self.assertLess(spawn.index("APRG_TagZombieApocalypseGroup(created)"),
                        spawn.index("APRG_ApocalypseRoom() <= 0"))
        self.assertLess(spawn.index("APRG_ApocalypseRoom() <= 0"), spawn.index("rangedCreated = UnitCreate"))
        enqueue = body("APRG_QueueZombieSpawnJob", source)
        self.assertIn("g_aprgApocalypsePending - g_aprgApocalypseDiscard >= APRG_ApocalypseRoom()) { return true; }", enqueue)
        self.assertIn("g_aprgApocalypseDiscard = g_aprgApocalypsePending;", body("APRG_ProcessZombieSpawnQueue", source))

    def test_saturation_discards_only_pending_apocalypse_requests(self):
        source = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        limit = int(re.search(r"const int APRG_APOCALYPSE_LIMIT = (\d+);", source)[1])
        alive, pending, discard = limit - 3, 0, 0
        queue, spawned = [], []
        def submit(kind):
            nonlocal pending
            if kind == "outbreak":
                if pending - discard >= limit - alive:
                    return
                pending += 1
            queue.append(kind)

        def step():
            nonlocal alive, pending, discard
            kind = queue.pop(0)
            if kind == "outbreak":
                pending -= 1
                if discard:
                    discard -= 1
                    return
                alive += min(3, limit - alive)
                if alive == limit:
                    discard = pending
            spawned.append(kind)

        for kind in ["outbreak", "allied", "outbreak", "outbreak", "hostile", "outbreak"]:
            submit(kind)
        step()
        self.assertEqual((alive, pending, discard), (limit, 2, 2))
        submit("outbreak")
        alive -= 1
        submit("outbreak")
        while queue:
            step()
        self.assertEqual((alive, pending, discard), (limit, 0, 0))
        self.assertEqual(spawned, ["outbreak", "allied", "hostile", "outbreak"])

    def test_pack_uses_live_members_only_and_no_deferred_waves(self):
        source = (AP / "APRogue.galaxy").read_text("utf-8-sig")
        budget = body("APRG_DehakaPackRoom", source)
        self.assertIn("UnitGroupCount(g_aprgDehakaPackUnits, c_unitCountAlive)", budget)
        self.assertIn("UnitGroupHasUnit(g_aprgDehakaPackUnits, g_aprgDehakaPackHero)", budget)
        self.assertIn("alive -= 1;", budget)
        wave = body("APRG_SpawnDehakaPackWave", source)
        self.assertLess(wave.index("room == 0"), wave.index("for (groupId"))
        self.assertIn("room -= 1;", wave)
        self.assertNotIn("UnitRemove(", wave)
        tick = body("APRG_TickDehakasPack", source)
        self.assertLess(tick.index("APRG_SpawnDehakaPackWave(player);"),
                        tick.index("g_aprgNextDehakaPackTime = now + interval;"))
        self.assertNotIn("APRG_DehakaPackRoom", body("APRG_SpawnDehakaPackHero", source))

    def test_initialized_once_and_paused_with_the_field(self):
        adapt = runpy.run_path(str(AP / "slay_nova_clocks.py"))["adapt"]
        shipped = adapt("Base.SC2Data/Scripts/SpireVoidCurse.galaxy", SOURCE.encode()).decode()
        start = body("SpireVoidStart", shipped)
        for init in ("spireVoidCasters=UnitGroupEmpty()", "spireVoidTacticCredit=0", "spireVoidTacticCursor=0"):
            self.assertLess(start.index("if (spireVoidActive)"), start.index(init))
            self.assertLess(start.index(init), start.index("spireVoidActive=true"))
        self.assertIn('TriggerCreate("SpireVoidPulse"),0.25,SpireFieldClock()', start)
        self.assertIn("if (SpireNightPaused) { return false; }", body("SpireVoidPulse", shipped))
        self.assertIn("\n    SpireVoidPulseTactics();", body("SpireField_SpireVoidPulse", shipped))
        self.assertIn("SpireVoidTactics(u);", body("SpireVoidWaveSent"))
        self.assertNotIn("spireVoidCasters", body("SpireVoidPulse"))

    def test_avoid_redundant_target_searches(self):
        cast = body("SpireVoidLegionCast")
        self.assertLess(cast.index("!strikeReady && !blastReady && !guardReady"), cast.index("SpireVoidSeen("))
        self.assertLess(cast.index("if (guardReady &&"), cast.index("SpireVoidNearby("))
        tactics = body("SpireVoidTactics")
        self.assertLess(tactics.index('k != "AP_ImpalerBurrowed"'), tactics.index("RegionCircle("))
        self.assertIn('Ground;Dead,Hidden,Missile,Invulnerable"),1),c_unitCountAlive) > 0', tactics)

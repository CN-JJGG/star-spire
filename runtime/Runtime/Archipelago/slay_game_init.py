"""AP startup completion and optional-extension isolation.

The existing controller's INIT bit is the acknowledgement, not completion of
the Python send calls. This helper never changes maps or generated libraries.
"""
import re
import time

# Transport-only helpers inserted into Payload/slay_game_init.py.
BARRIER_TIMEOUT = 45.0
BARRIER_CONTROLLER = 'AP_DH_InitController'
BARRIER_READY = 3
BARRIER_STARTED = 4
BARRIER_FAILED = 9
BARRIER_MISSING = {
    1: ('original map initialization', '原地图初始化'),
    2: ('commander configuration', '指挥官配置包'),
    4: ('starting headquarters', '起始主基地'),
    8: ('headquarters transformation and training abilities', '主基地变形与训练能力'),
    16: ('starting Dehaka', '初始德哈卡'),
    32: ('starting primal workers', '初始原始工蜂'),
    64: ('organ and gene effects', '器官与基因效果'),
    128: ('commander bar and its four abilities', '指挥官顶栏与四个技能'),
    256: ('commander bar visual resources', '指挥官顶栏视觉资源'),
    512: ('native initialization requirements', '原生初始化条件'),
}



def _barrier_trace(bot, event, deduplicate=False, **fields):
    """Small transaction log independent of the launcher's optional logging setup."""
    try:
        import datetime, json, os
        from pathlib import Path
        if not getattr(bot, 'slay_barrier_required', False) and event != 'original_step_exception':
            return
        if deduplicate:
            key = json.dumps(fields, sort_keys=True, ensure_ascii=False)
            prior = getattr(bot, 'slay_barrier_trace_keys', None)
            if prior is None:
                prior = bot.slay_barrier_trace_keys = {}
            if prior.get(event) == key:
                return
            prior[event] = key
        target = getattr(bot, 'slay_barrier_trace_path', None)
        if target is None:
            portable = os.environ.get('SLAY_DATA_DIR', '').strip() or os.environ.get('SLAY_PORTABLE_ROOT', '').strip()
            base = Path(portable).resolve() if portable else next(
                (p for p in Path(__file__).resolve().parents
                 if (p / 'Payload').is_dir() and (p / 'Runtime').is_dir()), None)
            if base is None:
                return
            target = base / 'Runtime' / 'Logs' / 'MissionInitialization.jsonl'
            bot.slay_barrier_trace_path = target
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        record = dict(time=datetime.datetime.now().astimezone().isoformat(timespec='milliseconds'),
                      monotonic=round(time.monotonic(), 3), event=event,
                      token=getattr(bot, 'slay_barrier_token', 0), **fields)
        with target.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
    except Exception:
        # Diagnostics are never a prerequisite for starting or leaving a mission.
        pass


def barrier_watchdog_trace(bot):
    if not getattr(bot, 'slay_barrier_required', False) or getattr(bot, 'slay_barrier_running', False):
        return
    now = time.monotonic()
    if now < getattr(bot, 'slay_barrier_trace_next_watch', 0.0):
        return
    bot.slay_barrier_trace_next_watch = now + 5.0
    remaining = getattr(bot, 'slay_barrier_deadline', float('inf')) - now
    _barrier_trace(bot, 'watchdog', phase=getattr(bot, 'slay_barrier_phase', 0),
                   missing=getattr(bot, 'slay_barrier_missing', 0),
                   setup=bool(getattr(bot, 'setup_done', False)),
                   core_ready=bool(getattr(bot, 'slay_engine_ready', False)),
                   extensions=bool(getattr(bot, 'slay_extensions_ready', False)),
                   committed=bool(getattr(bot, 'slay_barrier_committed', False)),
                   ack_observed=bool(getattr(bot, 'slay_barrier_ack_observed', False)),
                   ack_channel=getattr(bot, 'slay_barrier_ack_channel', None),
                   failed=bool(getattr(bot, 'slay_barrier_failed', False)),
                   waiting=getattr(bot, 'slay_barrier_waiting', ''),
                   seconds_remaining=round(remaining, 2) if remaining != float('inf') else None)


async def _barrier_send(bot, command):
    """Trace completion of API sends; completion alone is never a native receipt."""
    traced = bool(getattr(bot, 'slay_barrier_required', False))
    previous_waiting = getattr(bot, 'slay_barrier_waiting', '')
    if traced:
        bot.slay_barrier_waiting = command.split(' ', 1)[0]
        _barrier_trace(bot, 'command_begin', command=command)
    try:
        await bot.chat_send(command)
    except Exception as error:
        if traced:
            _barrier_trace(bot, 'command_exception', command=command,
                           error=type(error).__name__ + ': ' + str(error))
        raise
    else:
        if traced:
            _barrier_trace(bot, 'command_complete', command=command)
    finally:
        if traced:
            bot.slay_barrier_waiting = previous_waiting


def _barrier_text(english, chinese):
    from slay_expedition import lang
    return lang(english, chinese)


def _barrier_stage(bot, text):
    if getattr(bot.ctx, 'slay_launch_stage', None) == text:
        return
    from slay_launch import stage
    stage(bot.ctx, text)


def barrier_missing_text(mask):
    labels = [_barrier_text(*words) for bit, words in BARRIER_MISSING.items() if mask & bit]
    if mask & ~2047:
        labels.append(_barrier_text('unrecognized native requirement', '未识别的原生初始化条件'))
    if mask & 1024:
        labels.append(_barrier_text('This opening has no base; base evolution is deferred until the story provides one.',
                                   '本关开局没有基地，基地改造将在剧情提供基地后进行。'))
    return '、'.join(labels)


def _barrier_status(bot, phase, missing=0):
    bot.slay_barrier_phase = phase
    bot.slay_barrier_missing = missing
    bot.ctx.slay_init_barrier = dict(token=bot.slay_barrier_token, phase=phase, missing=missing,
                                   failed=bot.slay_barrier_failed, running=bot.slay_barrier_running)
    _barrier_trace(bot, 'native_status', deduplicate=True, phase=phase, missing=missing,
                   failed=bot.slay_barrier_failed, running=bot.slay_barrier_running)


def request_barrier_retry(bot):
    if getattr(bot, 'slay_barrier_failed', False) and not getattr(bot, 'slay_barrier_running', False):
        bot.slay_barrier_retry_requested = True


def request_barrier_exit(bot):
    bot.want_close = True


def _barrier_failure_popup(bot, message):
    """Use the existing launcher prompt; callbacks only enqueue loop-owned work."""
    ctx = bot.ctx
    ctx.slay_retry_initialization = lambda: request_barrier_retry(bot)
    ctx.slay_exit_initialization = lambda: request_barrier_exit(bot)
    if getattr(ctx, 'ui', None) is None:
        ctx.gui_error(_barrier_text('Mission initialization failed', '关卡初始化失败'), message)
        return
    from kivy.clock import Clock
    def show(_):
        from kvui import ButtonsPrompt
        retry = _barrier_text('Retry initialization', '重试初始化')
        leave = _barrier_text('Exit mission', '退出关卡')
        def response(choice):
            prompt.dismiss()
            if choice == retry:
                request_barrier_retry(bot)
            elif choice == leave:
                request_barrier_exit(bot)
        prompt = ButtonsPrompt(_barrier_text('Mission initialization failed', '关卡初始化失败'),
                               message, response, retry, leave, auto_dismiss=False)
        bot.slay_barrier_prompt = prompt
        prompt.open()
    Clock.schedule_once(show, 0)


def fail_barrier(bot, reason):
    if getattr(bot, 'slay_barrier_failed', False) or getattr(bot, 'slay_barrier_running', False):
        return
    bot.slay_barrier_failed = True
    bot.slay_barrier_error = reason
    _barrier_trace(bot, 'failure', reason=reason, waiting=getattr(bot, 'slay_barrier_waiting', ''))
    _barrier_status(bot, BARRIER_FAILED, getattr(bot, 'slay_barrier_missing', 0))
    _barrier_stage(bot, _barrier_text('Initialization failed', '初始化失败'))
    __import__('logging').getLogger('Starcraft2').error('Dehaka initialization barrier failed: %s', reason)
    _barrier_failure_popup(bot, reason + '\n' + _barrier_text(
        'Mission startup has not been fully confirmed. Retry initialization or exit the mission.',
        '尚未收到完整的关卡启动确认。可重试初始化或退出关卡。'))


def check_barrier_deadline(bot, now=None):
    """A wall-clock watchdog, also called by launch.monitor when a send stalls."""
    if not getattr(bot, 'slay_barrier_required', False):
        return
    if getattr(bot, 'slay_barrier_running', False) or getattr(bot, 'slay_barrier_failed', False):
        return
    now = time.monotonic() if now is None else now
    if now < bot.slay_barrier_deadline:
        return
    if not getattr(bot, 'slay_barrier_ack_observed', False):
        details = _barrier_text('The native initialization confirmation is not visible in game observations.',
                                '游戏状态中未收到原生初始化控制器的确认。')
        if getattr(bot, 'slay_engine_ready', False):
            details += _barrier_text(' Original map initialization is complete.', '原地图初始化已完成。')
        if getattr(bot, 'slay_barrier_committed', False):
            details += _barrier_text(' Commander configuration has been sent.', '指挥官配置已发送。')
    else:
        details = barrier_missing_text(getattr(bot, 'slay_barrier_missing', 0))
    if not details:
        details = _barrier_text('The native initialization controller has not confirmed readiness.',
                                '原生初始化控制器尚未确认就绪。')
    fail_barrier(bot, _barrier_text('Initialization timed out: ', '初始化超时：') + details)


def read_barrier_ack(bot):
    expected = getattr(bot, 'slay_barrier_token', 0)
    if not expected:
        return None
    candidates = []
    sample = []
    headquarters = []
    acknowledgement = None
    ack_channel = None
    own = bot.all_own_units()
    for unit in own:
        # Vitals are read from observation protobufs. Unit.name instead consults
        # cached startup GameData and can fail for a custom type absent there.
        try:
            signature = (round(unit.health_max), round(unit.energy_max), round(unit.shield_max))
        except (AttributeError, LookupError, TypeError, ValueError):
            continue
        try:
            name = str(getattr(unit, 'name', ''))
        except (AttributeError, LookupError, TypeError, ValueError):
            name = '<uncached type>'
        raw = getattr(unit, '_proto', None)
        if len(sample) < 16:
            sample.append(dict(name=name, type_id=getattr(raw, 'unit_type', None)))
        if raw is not None and len(headquarters) < 8 and any(
                word in name for word in ('Hatchery', 'Lair', 'Hive', 'InitController')):
            headquarters.append(dict(name=name, type_id=getattr(raw, 'unit_type', None),
                build_progress=round(getattr(raw, 'build_progress', 0.0), 3),
                orders=[dict(ability_id=getattr(order, 'ability_id', 0),
                             progress=round(getattr(order, 'progress', 0.0), 3))
                        for order in list(getattr(raw, 'orders', ()))[:4]],
                buffs=list(getattr(raw, 'buff_ids', ()))[:32]))
        legacy = name == BARRIER_CONTROLLER or signature == (65536, 10, 32767)
        core = name == 'AP_Core_Controller' and signature == (38281, 65536, 32767)
        # Also report the existing controller before its extra channels are
        # provisioned. Its original health bitfield is never an ACK token.
        if not legacy and not core and name != 'AP_Core_Controller' and signature[0] != 38281:
            continue
        try:
            health, energy, shields = round(unit.health), round(unit.energy), round(unit.shield)
            if core:
                token, phase, missing = energy, shields & 15, shields >> 4
                channel = 'core_vitals'
            elif legacy:
                token, phase, missing = health, energy, shields
                channel = 'legacy_controller'
            else:
                token, phase, missing = None, None, None
                channel = 'core_unprovisioned'
            candidates.append(dict(name=name, type_id=getattr(raw, 'unit_type', None),
                                   maxima=signature, health=health, energy=energy, shield=shields,
                                   channel=channel, decoded_token=token, phase=phase, missing=missing,
                                   core_init_bit=bool((38281 - health) & 1) if signature[0] == 38281 else None))
            if token != expected:
                continue
            if phase not in (1, 2, BARRIER_READY, BARRIER_STARTED, BARRIER_FAILED) or not 0 <= missing <= (2047 if core else 32767):
                continue
            # The original controller is the reliable transport. Keep the old
            # dedicated controller as a compatibility path for older packages.
            if acknowledgement is None or core:
                acknowledgement = (phase, missing)
                ack_channel = channel
        except (AttributeError, LookupError, TypeError, ValueError):
            continue
    if acknowledgement is not None:
        bot.slay_barrier_ack_observed = True
        bot.slay_barrier_ack_channel = ack_channel
    _barrier_trace(bot, 'ack_observation', deduplicate=True, own_count=len(own),
                   candidates=candidates, own_sample=sample if not candidates else [],
                   headquarters=headquarters, acknowledgement=acknowledgement, channel=ack_channel)
    return acknowledgement


def _barrier_deferred_metadata(bot, slay):
    from worlds.sc2.mission_tables import MissionFlag
    physical = getattr(bot, 'slay_physical_mission', None)
    if physical is None:
        from slay_gear_rules import launch_mission
        physical = launch_mission(bot.ctx, bot.mission_id)
        bot.slay_physical_mission = physical
    sources = []
    if physical.flags & MissionFlag.NoBuild:
        sources.append('SC2Mission.NoBuild')
    name = physical.get_short_name().casefold()
    if name in getattr(slay, 'MISSION_SPAWN_OPENING_REGIONS', {}):
        sources.append('MISSION_SPAWN_OPENING_REGIONS:' + name)
    return int(bool(sources)), sources


def prime_barrier(bot, physical=None):
    """Cache immutable commander packets; mission startup uses the normal AP flow."""
    if physical is not None:
        bot.slay_physical_mission = physical
    # The optional forced-start barrier was withdrawn. Existing client helper
    # guards retain compatibility, but no new launch opts into the handshake.
    bot.slay_barrier_required = False
    bot.slay_barrier_failed = False
    if hasattr(bot, 'slay_barrier_commands'):
        return
    from slay_dehaka_genetics import enabled
    if not enabled(bot.ctx):
        return
    from worlds.sc2 import slay_the_starcraft as slay
    from slay_gear_rules import mission_native_commands
    from slay_performance import read_scope
    with read_scope(bot.ctx):
        commands = tuple(mission_native_commands(slay, bot.ctx, bot.mission_id))
    if '?SlayDehaka 1' in commands:
        bot.slay_barrier_commands = commands


async def prepare_barrier(bot):
    """Submit spawn policy and prepare any required barrier before LoadFinished."""
    prime_barrier(bot)
    if not getattr(bot, 'slay_void_curse_sent', False):
        try:
            from slay_void_curse import void_curse_command
            from worlds.sc2 import slay_the_starcraft as slay
            command = void_curse_command(slay, bot.ctx, bot.mission_id)
            if command:
                await _barrier_send(bot, command)
            bot.slay_void_curse_sent = True
        except Exception:
            __import__('logging').getLogger('Starcraft2').exception(
                'Early Void Curse setup failed; the mission extension will retry it')
    if not getattr(bot, 'slay_barrier_required', False):
        return
    if not bot.slay_barrier_prepare_sent:
        bot.slay_barrier_deadline = time.monotonic() + BARRIER_TIMEOUT
        await _barrier_send(bot, f'?SlayPrepare {bot.slay_barrier_token}')
        bot.slay_barrier_prepare_sent = True
        _barrier_status(bot, 1, bot.slay_barrier_missing)
        _barrier_stage(bot, _barrier_text('Preparing the mission', '正在初始化关卡'))


async def retry_barrier(bot):
    """Reuse the same token and immutable packets. Never replay map initialization."""
    _barrier_trace(bot, 'retry_requested', phase=getattr(bot, 'slay_barrier_phase', 0), missing=getattr(bot, 'slay_barrier_missing', 0))
    bot.slay_barrier_retry_requested = False
    bot.slay_barrier_failed = False
    bot.slay_barrier_running = False
    bot.slay_barrier_committed = False
    bot.slay_barrier_prepare_sent = False
    bot.slay_barrier_start_sent = 0.0
    bot.slay_barrier_deadline = time.monotonic() + BARRIER_TIMEOUT
    bot.slay_extensions_ready = False
    bot.slay_init_retry_after = 0.0
    bot.slay_init_retries = 0
    bot.slay_init_wait_started = time.monotonic()
    bot.slay_barrier_ignore_failed_until_progress = True
    bot.slay_barrier_ack_observed = False
    bot.slay_barrier_ack_channel = None
    await prepare_barrier(bot)


async def barrier_tick(bot):
    if not getattr(bot, 'slay_barrier_required', False):
        return
    ack = read_barrier_ack(bot)
    if getattr(bot, 'slay_barrier_failed', False):
        if ack is None or ack[0] != BARRIER_STARTED or not getattr(bot, 'slay_barrier_start_requested', False):
            return
        bot.slay_barrier_failed = False
        prompt = getattr(bot, 'slay_barrier_prompt', None)
        if prompt is not None:
            from kivy.clock import Clock
            Clock.schedule_once(lambda _: prompt.dismiss(), 0)
    if ack is not None:
        phase, missing = ack
        if getattr(bot, 'slay_barrier_ignore_failed_until_progress', False):
            if phase == BARRIER_FAILED:
                check_barrier_deadline(bot)
                return
            bot.slay_barrier_ignore_failed_until_progress = False
        _barrier_status(bot, phase, missing)
        if phase == BARRIER_FAILED:
            fail_barrier(bot, _barrier_text('Native initialization failed: ', '原生初始化失败：') +
                         (barrier_missing_text(missing) or _barrier_text('unknown requirement', '未知初始化条件')))
            return
        if phase == BARRIER_STARTED:
            if not getattr(bot, 'slay_barrier_start_requested', False):
                fail_barrier(bot, _barrier_text('The mission started without its readiness confirmation.',
                                               '关卡未经就绪确认便已启动。'))
                return
            bot.slay_barrier_running = True
            _barrier_status(bot, phase, missing)
            _barrier_stage(bot, _barrier_text('Mission ready', '关卡已就绪'))
            return
        if phase == BARRIER_READY:
            if missing & 1024 and not bot.slay_barrier_deferred_policy:
                fail_barrier(bot, _barrier_text('This map does not permit deferring its starting headquarters.',
                                               '当前地图不允许跳过起始主基地的初始化。'))
                return
            if missing & ~1024:
                fail_barrier(bot, _barrier_text('Readiness confirmation still contains missing requirements: ',
                                               '就绪确认仍存在缺项：') + barrier_missing_text(missing))
                return
            if bot.slay_barrier_committed and (not bot.slay_barrier_start_sent or time.monotonic() - bot.slay_barrier_start_sent >= 1.0):
                bot.slay_barrier_start_sent = time.monotonic()
                bot.slay_barrier_start_requested = True
                await _barrier_send(bot, f'?SlayStart {bot.slay_barrier_token}')
                _barrier_stage(bot, _barrier_text('Entering the mission', '正在进入关卡'))
        else:
            details = barrier_missing_text(missing)
            _barrier_stage(bot, _barrier_text('Preparing: ', '正在准备：') +
                           (details or _barrier_text('native mission initialization', '原生关卡初始化')))
    check_barrier_deadline(bot)


def mission_start_packet(slay, ctx, mission_id, race):
    """Compute the native packet against one synchronous view of the run."""
    from slay_performance import read_scope
    with read_scope(ctx):
        masks = slay.effect_masks_for_mission(ctx, mission_id)
        flags = slay.progression_flags(ctx)
        token = slay.test_potion_run_token(ctx)
        values = (
            *masks, slay.auto_repair_stacks(ctx, mission_id), flags,
            slay.spear_energy_regen_stacks(ctx), slay.mercenary_upgrade_packed(ctx),
            slay.spear_cooldown_reduction_stacks(ctx), slay.kerrigan_upgrade_flags(ctx),
            slay.deadly_weapons_stacks(ctx, mission_id), slay.commander_hero_index(ctx, mission_id),
            slay.godmode_for_mission(ctx, mission_id), slay.mission_layer_for_mission(ctx, mission_id),
            slay.mission_flags_for_mission(ctx, mission_id), slay.mercenary_upgrade_packed2(ctx),
            token, *slay.potion_handshake_slots(ctx), slay.potion_mercenary_mask(ctx), token,
            slay.coop_extra_flags_for_mission(ctx, mission_id), race,
            slay.mutation_spawn_opening_region(ctx, mission_id), slay.mutation_spawn_stage_objective(ctx, mission_id),
        )
        if slay.enabled(ctx) and slay.state_ready(ctx):
            from slay_gear_rules import economy_relic_mask
            economy=economy_relic_mask(slay,ctx,mission_id)
            if economy:
                values += (economy,)
        __import__('logging').getLogger('Starcraft2').info(slay.mission_launch_summary(ctx, mission_id))
        slay.announce_mission_effects(ctx, mission_id)
    return '?APRogue ' + ' '.join(map(str, values)), flags


def patch_mission_start_packet(text):
    replacement = """            from slay_game_init import mission_start_packet
            packet, progression_flags = mission_start_packet(slay, self.ctx, self.mission_id, mission_race_code)
            await self.chat_send(packet)"""
    if replacement in text:
        return text
    begin = text.index("            mask_a, mask_b, mask_c, mask_d, mask_e, mask_f = slay.effect_masks_for_mission", text.index("    async def _slay_original_on_step"))
    end = text.index("\n", text.index('            await self.chat_send(f"?APRogue ', begin))
    return text[:begin] + replacement + text[end:]


def _patch_client_barrier(text):
    text = patch_mission_start_packet(text)
    original_sender = '        kerrigan_primal_by_items = kerrigan_primal(self.ctx, kerrigan_level)\n        kerrigan_primal_bot_value = 1 if kerrigan_primal_by_items else 0\n        await self.chat_send(f"?GiveZergTech {kerrigan_level} {kerrigan_primal_bot_value} " + \' \'.join(map(str, zerg_items)))'
    previous_sender = '        kerrigan_primal_by_items = kerrigan_primal(self.ctx, kerrigan_level)\n        kerrigan_primal_bot_value = 1 if kerrigan_primal_by_items else 0\n        from slay_commanders import kerrigan_packet\n        allocation = kerrigan_packet(slay, self.ctx)\n        if allocation:\n            kerrigan_level = 0\n        await self.chat_send(f"?GiveZergTech {kerrigan_level} {kerrigan_primal_bot_value} " + \' \'.join(map(str, zerg_items)))\n        if allocation:\n            await self.chat_send(allocation)'
    build_sender = '        from slay_commanders import kerrigan_packet\n        allocation = kerrigan_packet(slay, self.ctx)\n        if allocation:\n            # Register the build before the native handler can apply story-level bonuses.\n            await self.chat_send(allocation)\n            kerrigan_level = int(allocation.split()[1])\n        kerrigan_primal_bot_value = int(bool(kerrigan_primal(self.ctx, kerrigan_level)))\n        if allocation:\n            kerrigan_level = 0\n        await self.chat_send(f"?GiveZergTech {kerrigan_level} {kerrigan_primal_bot_value} " + \' \'.join(map(str, zerg_items)))'
    if build_sender not in text:
        original = previous_sender if previous_sender in text else original_sender
        if text.count(original) != 1:
            raise ValueError("Missing unique GiveZergTech sender")
        text = text.replace(original, build_sender)
    if '# SLAY_DH_INIT_BARRIER' in text:
        return text
    anchor = '            await self.chat_send("?LoadFinished")\n'
    replacement = '''            # SLAY_DH_INIT_BARRIER: prepare before native LOAD_FINISHED can start gameplay.
            from slay_game_init import prepare_barrier
            await prepare_barrier(self)
            if getattr(self, "slay_barrier_required", False) and getattr(self, "slay_barrier_load_submitted", False):
                await self.chat_send("?SlayEnsureInit")
            else:
                if getattr(self, "slay_barrier_required", False):
                    self.slay_barrier_load_submitted = True
                await self.chat_send("?LoadFinished")
'''
    if text.count(anchor) != 1:
        raise RuntimeError('Missing unique native LoadFinished send for initialization barrier')
    text = text.replace(anchor, replacement, 1)
    text = text.replace('            if self.slay_engine_ready and self.slay_help_commands:\n',
                        '            if self.slay_engine_ready and (not getattr(self, "slay_barrier_required", False) or self.slay_barrier_running) and self.slay_help_commands:\n', 1)
    text = text.replace('            if self.slay_engine_ready and not self.slay_extensions_ready:\n',
                        '            if self.slay_engine_ready and not self.slay_extensions_ready and not getattr(self, "slay_barrier_failed", False):\n', 1)
    text = text.replace('            if game_state & 1:\n',
                        '            if game_state & 1 and (not getattr(self, "slay_barrier_required", False) or self.slay_barrier_running):\n', 1)
    return text



def patch_client_startup(text):
    if '# SLAY_ENGINE_INIT_ACK' in text:return _patch_client_barrier(text)
    contracts='            await self.chat_send(f"?SlayContracts {progression_flags} {mission_race_code}")\n'
    text=text.replace(contracts,'')
    native=('            from slay_gear_rules import mission_native_commands\n'
            '            for command in mission_native_commands(slay, self.ctx, self.mission_id):\n'
            '                await self.chat_send(command)\n')
    text=text.replace(native,'')
    helpblock=('            # Optional help is prepared after the existing map-load handshake.\n'
               '            # Failure here must never stop initialization or item synchronization.\n'
               '            try:\n'
               '                from slay_gear_rules import mission_help_commands\n'
               '                self.slay_help_commands = mission_help_commands(slay, self.ctx, self.mission_id)\n'
               '                self.slay_help_commands = [c for c in self.slay_help_commands if not c.startswith("?SlayRomance ")]\n'
               '            except Exception:\n'
               '                sc2_logger.exception("Could not prepare mission help tips")\n')
    text=text.replace(helpblock,'')
    text=text.replace('            self.setup_done = True\n','',1)
    anchor='            self.last_received_update = len(self.ctx.items_received)\n'
    state='''            # SLAY_ENGINE_INIT_ACK: submitted is not engine-completed.
            self.slay_pending_native = (progression_flags, mission_race_code)
            self.slay_init_wait_started = __import__('time').monotonic()
            self.setup_done = True
'''
    if anchor not in text:raise RuntimeError('Missing startup completion assignment')
    text=text.replace(anchor,anchor+state,1)
    text=text.replace('        self.setup_done = False\n','''        self.setup_done = False
        self.slay_engine_ready = False
        self.slay_extensions_ready = False
        self.slay_pending_native = None
        self.slay_init_wait_started = 0.0
        self.slay_init_retries = 0
        self.slay_init_retry_after = 0.0
''',1)
    # Help is paused until native initialization acknowledges completion.
    text=text.replace('            if self.slay_help_commands:\n','            if self.slay_engine_ready and self.slay_help_commands:\n',1)
    anchor='            game_state = controller1_state + (controller2_state << 15)\n'
    confirm='''            self.slay_engine_ready = bool(game_state & 1)
            if self.slay_engine_ready and not self.slay_extensions_ready:
                from slay_game_init import apply_extensions
                await apply_extensions(self)
'''
    if anchor not in text:raise RuntimeError('Missing native controller acknowledgement')
    text=text.replace(anchor,anchor+confirm,1)
    # Apply the guarded wrapper only to this bot, preserving other bots.
    marker='    async def on_step(self, iteration: int):\n'
    wrapper='''    async def on_step(self, iteration: int):
        from slay_game_init import guarded_step
        await guarded_step(self, iteration, self._slay_original_on_step)

    async def _slay_original_on_step(self, iteration: int):
'''
    if marker not in text:raise RuntimeError('Missing bot startup method')
    return _patch_client_barrier(text.replace(marker,wrapper,1))

async def apply_extensions(bot):
    now=time.monotonic()
    if now < bot.slay_init_retry_after:return
    try:
        from worlds.sc2 import slay_the_starcraft as slay
        from slay_gear_rules import mission_native_commands,mission_help_commands
        flags,race=bot.slay_pending_native
        await _barrier_send(bot, f'?SlayContracts {flags} {race}')
        from slay_performance import read_scope
        started=time.perf_counter()
        royal_revision=getattr(bot.ctx,'slay_item_revision',0)
        commands=getattr(bot,'slay_barrier_commands',None)
        if commands is None:
            with read_scope(bot.ctx):
                commands=mission_native_commands(slay,bot.ctx,bot.mission_id)
        __import__("logging").getLogger("Starcraft2").info("[Perf] native extension preparation: %.3fs (%d commands)",time.perf_counter()-started,len(commands))
        for command in commands:
            __import__("logging").getLogger("Starcraft2").info("Slay native relic config: %s",command)
            await _barrier_send(bot, command)
            if re.match(r'^\?SlayBounty [0-4] 16 ', command):
                bot.slay_gas_contract=True
            if command.startswith('?SlayMengsk '):
                bot.slay_mengsk_command=command
            if command.startswith('?SlayRoyalGuard '):
                bot.slay_royal_guard_command=command
            if command.startswith('?SlayScavengers '):
                bot.slay_scavenger_command=command
            if command.startswith('?SlayProtossExpansion '):
                bot.slay_protoss_expansion_command=command
        if getattr(bot,'slay_barrier_required',False):
            policy=' 1' if bot.slay_barrier_deferred_policy else ''
            await _barrier_send(bot, f'?SlayInitCommit {bot.slay_barrier_token}{policy}')
            bot.slay_barrier_committed=True
            _barrier_stage(bot,_barrier_text('Waiting for mission initialization confirmation','正在确认关卡初始化'))
        bot.slay_royal_guard_revision=royal_revision
        bot.slay_scavenger_revision=royal_revision
        bot.slay_protoss_expansion_revision=royal_revision
        bot.slay_extensions_ready=True
    except Exception as error:
        _barrier_trace(bot, 'extension_exception', error=type(error).__name__ + ': ' + str(error))
        bot.slay_init_retry_after=now+2.0
        __import__('logging').getLogger('Starcraft2').exception('Mission initialized, but extension configuration failed; will retry without restarting the map')
        return
    try:
        with read_scope(bot.ctx):
            bot.slay_help_commands=mission_help_commands(slay,bot.ctx,bot.mission_id,include_native=False)
    except Exception:
        __import__('logging').getLogger('Starcraft2').exception('Mission initialized; optional help unavailable')

async def sync_bounty_gas(bot):
    """Display the same cumulative SC2 score used by victory settlement."""
    if not getattr(bot,'slay_gas_contract',False) or not bot.slay_extensions_ready or getattr(bot,'mission_completed',False):
        return
    if time.monotonic() < getattr(bot,'slay_gas_retry_after',0.0):
        return
    spent = int(bot.state.score.spent_vespene)
    if spent != getattr(bot,'slay_gas_display',0):
        try:
            await bot.chat_send(f'?SlayBounty gas {spent}')
        except Exception:
            bot.slay_gas_retry_after = time.monotonic() + 1.0
            __import__('logging').getLogger('Starcraft2').exception('Bounty gas display update failed; retrying')
        else:
            bot.slay_gas_display = spent

async def sync_kerrigan_allocation(bot):
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):
        return
    from slay_commanders import kerrigan_packet, recruitment_id
    ctx = bot.ctx
    if recruitment_id(getattr(ctx, 'slay_config', {})) != 'kerrigan':
        return
    now = time.monotonic()
    if now < getattr(bot, 'slay_next_kerrigan_sync', 0):
        return
    bot.slay_next_kerrigan_sync = now + 1.0
    try:
        from worlds.sc2 import slay_the_starcraft as rules
        from slay_performance import read_scope
        from slay_checkpoint_attempt import battle_view
        with battle_view(rules, bot), read_scope(ctx):
            packet = kerrigan_packet(rules, ctx)
        if packet != getattr(bot, 'slay_last_kerrigan_build', None):
            await bot.chat_send(packet)
            bot.slay_last_kerrigan_build = packet
    except Exception:
        __import__('logging').getLogger('Starcraft2').exception('Kerrigan allocation sync failed; retrying')


async def sync_royal_guard(bot):
    """Send changed local Royal Guard purchases after native initialization."""
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):return
    revision=getattr(bot.ctx,'slay_item_revision',0)
    if revision==getattr(bot,'slay_royal_guard_revision',None):return
    now=time.monotonic()
    if now<getattr(bot,'slay_royal_guard_retry_after',0.0):return
    try:
        from worlds.sc2 import slay_the_starcraft as slay
        if not slay.enabled(bot.ctx) or not slay.state_ready(bot.ctx):return
        from slay_royal_guard import native_command
        from slay_performance import read_scope
        from slay_checkpoint_attempt import battle_view
        with battle_view(slay, bot), read_scope(bot.ctx):
            command=native_command(slay,bot.ctx,bot.mission_id)
            from slay_mengsk import native_command as mengsk_command
            imperial=mengsk_command(slay,bot.ctx,bot.mission_id) if bot.ctx.slay_config.get('commander_id')=='mengsk' else None
        if imperial and imperial!=getattr(bot,'slay_mengsk_command',None):
            await bot.chat_send(imperial)
            bot.slay_mengsk_command=imperial
        if command!=getattr(bot,'slay_royal_guard_command',None):
            await bot.chat_send(command)
        # A purchase arriving during chat_send keeps its newer revision pending.
        bot.slay_royal_guard_revision=revision
        bot.slay_royal_guard_command=command
        bot.slay_royal_guard_retry_after=0.0
    except Exception:
        bot.slay_royal_guard_retry_after=now+2.0
        __import__('logging').getLogger('Starcraft2').exception('Royal Guard purchase synchronization failed; retained for retry')

async def flush_announcements(bot,limit=4):
    """Keep an in-flight queue item until its SC2 chat send succeeds."""
    ctx=bot.ctx
    limit=max(limit,getattr(ctx,'_slay_checkpoint_flush_remaining',0))
    for _ in range(limit):
        pending=getattr(ctx,'_slay_announcement_inflight',None)
        if pending is None:
            attempt = getattr(bot, "slay_checkpoint_attempt", None)
            announcements = attempt.announcements if attempt and not attempt.announcements.empty() else getattr(ctx, "announcements", None)
            if announcements is None:return
            try:
                message=announcements.get_nowait()
            except __import__('queue').Empty:
                return
            pending=(announcements,message)
            ctx._slay_announcement_inflight=pending
        announcements,message=pending
        if announcements is not getattr(ctx, "announcements", None) and announcements is not getattr(
                getattr(bot, "slay_checkpoint_attempt", None), "announcements", None):
            announcements.task_done()
            ctx._slay_announcement_inflight = None
            continue
        try:
            await bot.chat_send('?SendMessage '+message)
        except Exception:
            __import__('logging').getLogger('Starcraft2').exception('Archipelago announcement send failed; retained for retry')
            return
        announcements.task_done()
        ctx._slay_announcement_inflight=None
        ctx._slay_checkpoint_flush_remaining=max(0,getattr(ctx,'_slay_checkpoint_flush_remaining',0)-1)

async def guarded_step(bot,iteration,original):
    now=time.monotonic()
    if getattr(bot,'slay_barrier_required',False) and not getattr(bot,'slay_barrier_running',False):
        if getattr(bot,'want_close',False):
            bot.want_close=False
            await bot._client.quit()
            return
        if getattr(bot,'slay_barrier_retry_requested',False):
            await retry_barrier(bot)
        check_barrier_deadline(bot)
        if getattr(bot,'slay_barrier_failed',False):
            await barrier_tick(bot)  # Accept a late, genuine STARTED acknowledgement.
            if bot.slay_barrier_failed:return
    if not bot.setup_done and now < bot.slay_init_retry_after:return
    submitted=bot.setup_done
    if not submitted:
        _barrier_trace(bot, 'original_setup_begin')
    try:
        if getattr(bot, 'slay_barrier_required', False):
            bot.slay_barrier_waiting = 'original_on_step'
        await original(iteration)
        if (bot.setup_done and bot.slay_engine_ready and not bot.want_close and
                (not getattr(bot, 'slay_barrier_required', False) or bot.slay_barrier_running)):
            from worlds.sc2 import slay_the_starcraft
            from slay_battle_saves import handle
            if await handle(bot, slay_the_starcraft):
                return
        if not submitted:
            _barrier_trace(bot, 'original_setup_complete', setup=bot.setup_done)
    except Exception as error:
        _barrier_trace(bot, 'original_step_exception', error=type(error).__name__ + ': ' + str(error), traceback=__import__('traceback').format_exc())
        if getattr(bot,'slay_barrier_required',False) and not getattr(bot,'slay_barrier_running',False):
            fail_barrier(bot,type(error).__name__+': '+str(error))
            return
        if submitted or bot.slay_engine_ready:raise
        # A Python preparation failure cannot mark setup as successful.
        bot.setup_done=False
        bot.slay_init_retry_after=now+2.0
        __import__('logging').getLogger('Starcraft2').exception('Mission startup transaction failed; initialization remains pending')
        bot.slay_preparation_failures=getattr(bot,'slay_preparation_failures',0)+1
        if bot.slay_preparation_failures>=3:
            bot.slay_init_retry_after=float('inf')
            bot.ctx.gui_error('关卡初始化失败', '初始化准备连续失败，未标记为完成。\n'+type(error).__name__+': '+str(error))
        return
    finally:
        if getattr(bot, 'slay_barrier_waiting', '') == 'original_on_step':
            bot.slay_barrier_waiting = ''
        # Checkpoint detection occurs inside original(): send its new notices now.
        if bot.setup_done and bot.slay_engine_ready and (not getattr(bot,'slay_barrier_required',False) or bot.slay_barrier_running):
            await flush_announcements(bot)
    if getattr(bot,'slay_barrier_required',False):
        await barrier_tick(bot)
        if not bot.slay_barrier_running:
            # The old core acknowledgement is only a prerequisite. Its guarded
            # recovery is safe; replaying raw LoadFinished would rerun mapInit.
            if bot.setup_done and not bot.slay_engine_ready and now-bot.slay_init_wait_started>=4.0 and bot.slay_init_retries<3:
                bot.slay_init_retries+=1
                bot.slay_init_wait_started=now
                await bot.chat_send('?SlayEnsureInit')
            return
    await sync_kerrigan_allocation(bot)
    await sync_bounty_gas(bot)
    await sync_royal_guard(bot)
    await __import__('slay_scavengers').sync(bot)
    await __import__('slay_protoss_expansion').sync(bot)
    await __import__('slay_zerg_research').sync(bot)
    await __import__('slay_stukov_heart_products').sync(bot)
    await __import__('slay_stukov_hero').sync(bot)
    await __import__('slay_hero_training').sync(bot)
    await __import__('slay_boss_factors').sync_end(bot)
    if (getattr(bot,'mission_completed',False) and not getattr(bot,'slay_quota_victory_done',False)
            and not getattr(bot.ctx, "slay_settle_victory", None)):
        from worlds.sc2 import slay_the_starcraft as slay
        from slay_adventure_shop import record_victory
        record_victory(slay,bot.ctx,bot.mission_id,getattr(bot,'slay_floor_token',None))
        bot.slay_quota_victory_done=True
    if bot.setup_done and not bot.slay_engine_ready and now-bot.slay_init_wait_started>=4.0:
        if bot.slay_init_retries<3:
            bot.slay_init_retries+=1
            bot.slay_init_wait_started=now
            await bot.chat_send('?SlayEnsureInit')
            __import__('logging').getLogger('Starcraft2').warning('Waiting for native mission initialization acknowledgement; guarded retry %s',bot.slay_init_retries)
        elif bot.slay_init_retries==3:
            bot.slay_init_retries=4
            __import__('logging').getLogger('Starcraft2').error('Native mission initialization was not acknowledged. Inspect map initialization, dependency and script errors; optional features remain disabled.')

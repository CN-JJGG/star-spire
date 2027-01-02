"""Responsive mission preparation; SC2 and AP sockets stay on their original loop."""
import asyncio
import contextvars
import logging
import os
import platform
import re
import shutil
import sys
import threading
import time
from pathlib import Path

LOG=logging.getLogger('Starcraft2')
_PREPARATION_CANCEL=contextvars.ContextVar('slay_preparation_cancel',default=None)


def preparation_cancelled():
    """Whether the file worker currently running in this context was cancelled."""
    event=_PREPARATION_CANCEL.get()
    return event is not None and event.is_set()


def _raise_if_preparation_cancelled():
    if preparation_cancelled():
        from slay_mapcache import PreparationCancelled
        raise PreparationCancelled('Mission preparation cancelled')

# SC2 protocol/client state changes go through the bundled bot logger.
BOT_LOGGER_NAME='worlds._sc2common.bot'

def _bridge_bot_logger(handler,expected):
    """Route the bot's loguru messages into the same portable file.

    The bundled bot package logs with loguru, so a standard-library logger
    named after the package would never see its records. One sink, added once.
    """
    try:
        from loguru import logger as bot_loguru
    except ImportError:
        return False
    if getattr(bot_loguru,'_slay_portable_log',None)==expected:
        return True
    def sink(message):
        record=getattr(message,'record',None) or {}
        level=getattr(getattr(record.get('level'),'name',None),'lower',lambda:'info')()
        if level=='trace':level='debug'
        if level=='success':level='info'
        if level not in {'debug','info','warning','error','critical'}:level='info'
        # Keep only the message: loguru records can carry local paths.
        try:
            text=str(message).rstrip('\n').split('\n',1)[-1]
        except Exception:
            text=repr(message)
        logging.getLogger(BOT_LOGGER_NAME+'.loguru').log(getattr(logging,level.upper(),logging.INFO),'%s',text)
    try:bot_loguru.add(sink,level='INFO',format='{level} | {message}')
    except Exception:return False
    bot_loguru._slay_portable_log=expected
    return True

def configure_launch_logging(context_class=None):
    """Portable imports skip the upstream __main__ logging setup."""
    portable=os.environ.get('SLAY_DATA_DIR','').strip() or os.environ.get('SLAY_PORTABLE_ROOT','').strip()
    if not portable:return None
    target=Path(portable)/'Runtime/Logs/SlayLauncher.log'
    loggers=[logging.getLogger(name) for name in ('Starcraft2','Client',BOT_LOGGER_NAME+'.loguru')]
    try:
        target.parent.mkdir(parents=True,exist_ok=True)
        expected=str(target.resolve())
        handler=next((h for logger in loggers for h in logger.handlers
                      if getattr(h,'_slay_portable_log',None)==expected),None)
        if handler is None:
            handler=logging.FileHandler(target,mode='a',encoding='utf-8',errors='backslashreplace')
            handler._slay_portable_log=expected
            handler.addFilter(lambda record:not getattr(record,'NoFile',False))
            handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(name)s - %(message)s'))
        for logger in loggers:
            for old in logger.handlers[:]:
                if getattr(old,'_slay_portable_log',None) and old is not handler:
                    logger.removeHandler(old)
                    if not any(old in other.handlers for other in loggers):old.close()
            if handler not in logger.handlers:logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logger.disabled=False
        _bridge_bot_logger(handler,expected)
        if context_class is not None and not getattr(context_class,'_slay_gui_error_logged',False):
            original=context_class.gui_error
            def gui_error(ctx,title,text):
                active=sys.exc_info()[0] is not None
                logging.getLogger('Client').error('GUI error: %s\n%s',title,text,exc_info=active)
                flush_launch_logging()
                popup=original(ctx,title,text)
                if getattr(ctx,'slay_show_launch_diagnostics',False):
                    ctx.slay_show_launch_diagnostics=False
                    try:decorate_launch_error(ctx,popup,title,text)
                    except Exception:LOG.exception('Could not attach launch diagnostic actions')
                return popup
            context_class.gui_error=gui_error
            context_class._slay_gui_error_logged=True
        return target
    except OSError as error:
        # Logging must not replace the original permission/launch error.
        print('Cannot open portable launch log: '+str(target)+'; '+str(error),file=sys.stderr,flush=True)
        return None


def flush_launch_logging():
    for name in ('Starcraft2','Client',BOT_LOGGER_NAME+'.loguru'):
        for handler in logging.getLogger(name).handlers:
            if getattr(handler,'_slay_portable_log',None):
                try:handler.flush()
                except OSError:pass


def windowed_retry_state(ctx,report):
    """Whether the dialog may offer an opt-in windowed retry, and why not."""
    from slay_expedition import lang
    if getattr(ctx,'slay_game_active',False) or getattr(ctx,'slay_hotkey_cleanup_active',False):
        return False,lang('The previous launch is still closing. Retry in a moment.',
                         '上次启动仍在结束，请稍后重试。')
    mission=report.get('mission')
    if not isinstance(mission,int) or isinstance(mission,bool):
        return False,lang('This failure did not record a mission to retry.',
                          '本次失败没有记录可重试的关卡。')
    if report.get('launch_options',{}).get('-displayMode')=='0':
        # Already windowed: switching changes nothing, so offer nothing.
        # '2' (exclusive fullscreen) and the legacy '1' can still be retried in a window.
        return False,lang('The last attempt already used windowed mode.',
                          '上一次启动已经是窗口模式。')
    return True,''

def enable_windowed_mode_and_replay(ctx,mission_id):
    """Opt-in retry: persist windowed mode, then re-enter the same mission.

    Called only from the dialog button; normal starts never take this path.
    """
    ok,reason=windowed_retry_state(ctx,{'mission':mission_id,
        'launch_options':(getattr(ctx,'slay_error_diagnostics',None) or {}).get('launch_options',{})})
    if not ok:return False,reason
    from worlds.sc2 import client as c
    settings=getattr(c.SC2World,'settings',None)
    if settings is not None:
        settings.game_display_mode='windowed'
        settings.game_windowed_mode=True
        try:
            # Reuse the settings' own persistence instead of a second file path.
            settings.save(getattr(settings,'_filename',None) or None)
        except Exception:
            LOG.exception('Could not persist windowed mode; retrying with it for this session only')
    LOG.info('Opt-in windowed retry for mission %s',mission_id)
    ctx.slay_launch_error=None
    accepted=bool(ctx.play_mission(mission_id))
    return accepted,''


def decorate_launch_error(ctx,popup,title,text):
    if popup is None or not hasattr(popup,'content'):return
    import json,subprocess
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.textinput import TextInput
    from kivy.uix.button import Button
    from kivy.core.clipboard import Clipboard
    from kivy.metrics import dp
    from slay_expedition import lang
    report=getattr(ctx,'slay_error_diagnostics',None) or {}
    body=BoxLayout(orientation='vertical',spacing=dp(10),padding=dp(12))
    display=TextInput(text=str(text),readonly=True,multiline=True,font_size=dp(14))
    body.add_widget(display)
    actions=BoxLayout(size_hint_y=None,height=dp(42),spacing=dp(8))
    def copy(*_):
        Clipboard.copy(str(title)+'\n'+str(text)+'\n'+json.dumps(report,ensure_ascii=False,indent=2))
    copy_button=Button(text=lang('Copy diagnostics','复制诊断'));copy_button.bind(on_release=copy)
    actions.add_widget(copy_button)
    if report.get('diagnosis')=='d3d9_device_lost':
        allowed,reason=windowed_retry_state(ctx,report)
        if allowed:
            def retry(*_):
                # Let the failed attempt's own cleanup finish before re-entering.
                from kivy.clock import Clock
                def task(_):
                    try:accepted,why=enable_windowed_mode_and_replay(ctx,report['mission'])
                    except Exception as error:
                        LOG.exception('Windowed retry could not start')
                        display.text=lang('The windowed retry could not start: ','以窗口模式重试未能启动：')+str(error);return
                    if not accepted:
                        display.text=why or lang('The mission could not be started again. Pick it from the journey.',
                                                 '无法再次启动该关卡，请在旅程页面重新选择。')
                    else:
                        popup.dismiss()
                Clock.schedule_once(task,0)
            button=Button(text=lang('Retry in windowed mode','以窗口模式重试'));button.bind(on_release=retry)
            actions.add_widget(button)
    if report.get('map') and report.get('selected_installation',{}).get('base'):
        def independent(*_):
            if getattr(ctx,'slay_game_active',False) or getattr(ctx,'slay_hotkey_cleanup_active',False):
                display.text=lang('The previous launch is still closing. Retry in a moment.','上次启动仍在结束，请稍后重试。');return
            running=getattr(ctx,'slay_probe_process',None)
            if running is not None and running.poll() is None:
                display.text=lang('The independent startup check is already running.','独立启动检测正在运行。');return
            from slay_launch_api import game_process_environment
            environment,_=game_process_environment()
            args=[sys.executable,'-X','utf8',str(Path(__file__).with_name('slay_launch_api.py')),
                  '--startup-probe','--base',report['selected_installation']['base'],
                  '--map',report['map'],'--portable',os.environ['SLAY_PORTABLE_ROOT'],'--wait',
                  '--wait-for-pid',str(os.getpid())]
            import psutil
            args+=['--wait-for-created',str(psutil.Process().create_time())]
            flags=subprocess.CREATE_NEW_CONSOLE if sys.platform=='win32' else 0
            ctx.slay_probe_process=subprocess.Popen(args,env=environment,creationflags=flags)
            ctx.exit_event.set()
        probe=Button(text=lang('Exit launcher and check','退出启动器并检测'));probe.bind(on_release=independent)
        actions.add_widget(probe)
    close=Button(text=lang('Close','关闭'));close.bind(on_release=popup.dismiss);actions.add_widget(close)
    body.add_widget(actions)
    popup.content=body;popup.size_hint=(.86,.82)


async def launcher_window_state(ctx,minimize):
    if getattr(ctx,'ui',None) is None:return
    if not minimize and not getattr(ctx,'slay_window_minimized_for_game',False):return
    from kivy.core.window import Window
    from kivy.clock import Clock
    loop=asyncio.get_running_loop();done=loop.create_future()
    def change(_):
        if done.cancelled():return
        try:
            if minimize:
                Window.minimize();ctx.slay_window_minimized_for_game=True
            else:
                Window.restore();ctx.slay_window_minimized_for_game=False
        except Exception:LOG.exception('Could not change launcher window state')
        finally:loop.call_soon_threadsafe(lambda:None if done.done() else done.set_result(None))
    Clock.schedule_once(change,0)
    try:await asyncio.wait_for(done,timeout=3)
    except asyncio.TimeoutError:LOG.warning('Launcher window did not respond; continuing native startup without changing settings')

async def _await_profile_task(task):
    """A second cancel must not abandon an already mutating worker thread."""
    interrupted=False
    while True:
        try:
            return await asyncio.shield(task),interrupted
        except asyncio.CancelledError:
            if task.cancelled():raise
            interrupted=True

ROUTE_ACCESS_BLOCK = """        # SLAY_ROUTE_OWNS_ACCESS
        route_access = slay.can_launch(self, mission_id) if slay.enabled(self) else is_mission_available(self, mission_id)
        if slay.enabled(self) and mission_id not in self.mission_id_to_location_ids:
            sc2_logger.warning("当前关卡尚未与服务端任务注册表匹配，请等待连接同步完成。")
            return False
"""


def restore_route_access_for_install(text):
    if '# SLAY_ROUTE_OWNS_ACCESS' not in text:return text
    text=text.replace(ROUTE_ACCESS_BLOCK,'')
    return text.replace('self.missions_unlocked or route_access','self.missions_unlocked or is_mission_available(self, mission_id)')


def patch_route_access(text):
    if '# SLAY_ROUTE_OWNS_ACCESS' in text:return text
    anchor='        # Slay the StarCraft v0.2: branch commitment / completed-node lockout.\n'
    if anchor not in text:raise RuntimeError('Could not locate Slay route access gate')
    text=text.replace(anchor,ROUTE_ACCESS_BLOCK+anchor,1)
    return text.replace('self.missions_unlocked or is_mission_available(self, mission_id)','self.missions_unlocked or route_access')


def patch_client(text):
    if '# SLAY_ASYNC_LAUNCH' in text:return patch_route_access(text)
    pattern=r'async def starcraft_launch\(ctx: SC2Context, mission_id: int(?:, transaction=None)?\):\n.*?(?=\nclass ArchipelagoBot\()'
    body='''async def starcraft_launch(ctx: SC2Context, mission_id: int, transaction=None):
    # SLAY_ASYNC_LAUNCH
    from slay_launch import launch
    await launch(ctx,mission_id,transaction)


'''
    text,count=re.subn(pattern,lambda _:body,text,count=1,flags=re.S)
    if count!=1:raise RuntimeError('Could not locate mission launch coroutine')
    anchor='    def play_mission(self, mission_id: int) -> bool:\n'
    guard='''        # Reserve one game task before committing another route branch.
        if self.sc2_run_task is not None and not self.sc2_run_task.done():
            sc2_logger.warning("当前游戏仍在启动或运行，请先退出当前游戏。")
            self.gui_error("游戏尚未退出", "当前游戏仍在启动或运行，请先退出当前游戏后再选择关卡。")
            return False
'''
    if text.count(anchor)!=1:raise RuntimeError('Could not locate launch reservation')
    return patch_route_access(text.replace(anchor,anchor+guard,1))

def install_process_runtime():
    from worlds._sc2common.bot import sc2process as proc
    if getattr(proc.SC2Process,'_slay_async_process',False):return
    import signal,tempfile,subprocess
    original_clean=proc.SC2Process._clean
    def preserve_failure(process):
        failure=getattr(process,'_slay_startup_failure',None)
        if failure is None or getattr(process,'_slay_diagnostics_captured',False):return
        record=getattr(process,'_slay_startup_record',None)
        child=process._process
        if record is not None:
            code=child.poll() if child is not None else None
            record['process_state_before_cleanup']={'pid':getattr(child,'pid',None),
                'exit_code':code,'alive':child is not None and code is None}
        try:
            from slay_launch_api import capture_startup_failure
            capture_startup_failure(process,failure)
        except Exception:
            LOG.exception('Could not preserve SC2 startup diagnostics')
        process._slay_diagnostics_captured=True
    def clean_owned(process):
        # Only the API-owned process and its independently created temp folder.
        folder=Path(process._tmp_dir).resolve();temp_root=Path(tempfile.gettempdir()).resolve()
        if not folder.is_relative_to(temp_root) or not folder.name.startswith('SC2_'):
            raise RuntimeError('Refusing cleanup outside the SC2 temporary folder')
        preserve_failure(process)
        child=process._process
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill();child.wait(timeout=3)
        process._process=None
        original_clean(process,verbose=False)
    async def __aenter__(process):
        # Slay launches a local, owned SC2 process, never an inherited remote API.
        process._host='127.0.0.1';process._serverhost='127.0.0.1'
        from slay_launch_api import note_process_start
        note_process_start(process)
        proc.kill_switch.add(process)
        signal.signal(signal.SIGINT,lambda *_:proc.kill_switch.kill_all())
        job=asyncio.create_task(asyncio.to_thread(process._launch))
        try:
            try:process._process=await asyncio.shield(job)
            except asyncio.CancelledError:
                process._process=await job
                raise
            process._ws=await process._connect()
        except BaseException as failure:
            if not isinstance(failure,asyncio.CancelledError):process._slay_startup_failure=failure
            preserve_failure(process)
            try:
                await process._close_connection()
                await asyncio.to_thread(clean_owned,process)
            finally:
                if process in proc.kill_switch._to_kill:proc.kill_switch._to_kill.remove(process)
                signal.signal(signal.SIGINT,signal.SIG_DFL)
            raise
        return proc.Controller(process._ws,process)
    async def __aexit__(process,*args):
        if len(args)>1 and args[1] is not None and not isinstance(args[1],asyncio.CancelledError):
            process._slay_startup_failure=args[1]
        preserve_failure(process)
        try:
            await process._close_connection()
            await asyncio.to_thread(clean_owned,process)
        finally:
            if process in proc.kill_switch._to_kill:proc.kill_switch._to_kill.remove(process)
            signal.signal(signal.SIGINT,signal.SIG_DFL)
    proc.SC2Process.__aenter__=__aenter__;proc.SC2Process.__aexit__=__aexit__
    proc.SC2Process._slay_async_process=True

def _configuration(base):
    memory='unknown'
    if sys.platform=='win32':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[('size',ctypes.c_ulong),('load',ctypes.c_ulong),
                      *[(n,ctypes.c_ulonglong) for n in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]]
        values=Memory();values.size=ctypes.sizeof(values)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(values)):
            memory=f'{values.available//(1024**2)}/{values.total//(1024**2)} MiB available/total; commit available/limit={values.page_available//(1024**2)}/{values.page_total//(1024**2)} MiB'
    free=shutil.disk_usage(base).free//(1024**2)
    # Avoid a Windows WMI probe just to print diagnostics before startup.
    system=f'Windows {sys.getwindowsversion().build}' if sys.platform=='win32' else platform.platform()
    cpu=os.environ.get('PROCESSOR_IDENTIFIER') or os.environ.get('PROCESSOR_ARCHITECTURE','unknown')
    return f'OS={system}; CPU={cpu}; logical CPUs={os.cpu_count()}; RAM={memory}; free disk={free} MiB; Python={platform.python_version()}/{64 if sys.maxsize>2**32 else 32}bit; SC2={base}'

def prepare_files(s,physical,variant,budget=5,abathur_plan=None,progress=None):
    _raise_if_preparation_cancelled()
    from worlds._sc2common.bot.paths import Paths
    from worlds._sc2common.bot import maps
    from slay_launch_api import bind_installation
    installation=bind_installation()
    LOG.info('Mission launch configuration: %s',_configuration(Paths.BASE))
    from slay_launch_api import validate_install, validate_map_install
    validate_install(Paths.BASE,Paths.EXECUTABLE,Paths.CWD)
    _raise_if_preparation_cancelled()
    if progress:progress('准备运行时依赖变体')
    s.install_dependency_variant(variant,physical.id)
    _raise_if_preparation_cancelled()
    from slay_mapcache import priced_mission_map, progress_sink
    if progress:progress('检查任务地图与装备定价')
    with progress_sink(progress, cancelled=preparation_cancelled):
        _raise_if_preparation_cancelled()
        game_map = priced_mission_map(maps.get(physical.map_file), budget)
    _raise_if_preparation_cancelled()
    if abathur_plan is not None:
        from slay_abathur import specimen_map
        game_map = specimen_map(game_map, abathur_plan)
    _raise_if_preparation_cancelled()
    if progress:progress('校验任务地图与模组依赖')
    validate_map_install(game_map,Paths.BASE)
    game_map._slay_installation=installation
    return game_map

def _compile_progress_detail(message,state):
    """Turn one mapcache progress line into a small, UI-friendly snapshot."""
    detail={'detail':message}
    if not isinstance(state,dict):
        state={}
    match=re.search(r'模组\s+(\d+)/(\d+)',message)
    if match:
        current,total=int(match.group(1)),int(match.group(2))
        state['total']=max(int(state.get('total') or 0),total+1)
        detail.update(current=current,total=state['total'])
    else:
        match=re.search(r'(?:模组依赖共|需要编译)\s+(\d+)\s+个',message)
        if match:
            state['total']=int(match.group(1))+1
            detail.update(current=0,total=state['total'])
        elif message.startswith('地图 ') and state.get('total'):
            detail.update(current=state['total'],total=state['total'])
    return detail

def _progress(ctx,text,elapsed=0):
    notify=getattr(ctx,'slay_launch_progress',None)
    if notify:
        notify(text,getattr(ctx,'slay_launch_cancel_token',None),elapsed)

def stage(ctx,text,*,preparing=False):
    # A delayed click must never cancel a different attempt or a live game.
    ctx.slay_launch_cancel_token=str(time.monotonic_ns()) if preparing else None
    ctx.slay_launch_stage=text
    ctx.slay_launch_progress_detail=None
    LOG.info('Mission launch stage: %s',text)
    _progress(ctx,text)
    manager=getattr(ctx,'ui',None)
    if manager is not None:
        from kivy.clock import Clock
        Clock.schedule_once(manager.build_mission_table,0)

def cancel_preparation(ctx,token):
    task=getattr(ctx,'sc2_run_task',None)
    if not token or token!=getattr(ctx,'slay_launch_cancel_token',None) or not task or task.done():
        return False
    ctx.slay_launch_cancel_token=None
    ctx.slay_cancelled_preparation=task
    cancel=getattr(ctx,'slay_file_cancel',None)
    if cancel is not None:cancel.set()
    task.cancel()
    return True

def files_pending(ctx):
    job=getattr(ctx,'slay_file_preparation',None)
    return job is not None and not job.done()

async def _prepare_map(ctx,*args,progress=None):
    """Cancel a previous worker at safe checkpoints, then prepare this attempt."""
    previous=getattr(ctx,'slay_file_preparation',None)
    if previous is not None and not previous.done():
        # A cancelled worker normally aborts at its next safe checkpoint. Wait for
        # it so two preparation workers never write the same game files at once.
        try:
            await asyncio.shield(previous)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
    cancel=threading.Event()
    ctx.slay_file_cancel=cancel
    token=_PREPARATION_CANCEL.set(cancel)
    try:
        preparation=ctx.slay_file_preparation=asyncio.create_task(
            asyncio.to_thread(prepare_files,*args,progress=progress))
    finally:
        _PREPARATION_CANCEL.reset(token)
    def finished(job):
        if job.cancelled():return
        error=job.exception()
        if error is None:return
        from slay_mapcache import PreparationCancelled
        if not isinstance(error,PreparationCancelled):
            LOG.warning('Cancelled mission file preparation failed: %s',error)
    try:
        return await asyncio.shield(preparation)
    except asyncio.CancelledError:
        cancel.set()
        if getattr(ctx,'slay_cancelled_preparation',None) is not asyncio.current_task():
            await preparation
        else:
            # No hotkeys, battle receipts, or SC2 process exist yet. The worker
            # stops at its next safe checkpoint and never replaces files midway.
            preparation.add_done_callback(finished)
        raise
    except Exception:
        if cancel.is_set():
            # The worker reached a cancellation checkpoint before task.cancel()
            # was delivered; report this as the user cancellation it was.
            raise asyncio.CancelledError() from None
        raise

def refresh_native_feature_snapshot(s,ctx,mission_id):
    """New games read current purchases; consumed potion receipts remain frozen."""
    from slay_expedition import records
    if not s.enabled(ctx) or not s.state_ready(ctx):return
    snapshot=records(s,ctx).get('gear_missions',{}).get(str(mission_id))
    if snapshot is not None:
        for key in ('iron_nest_unlock','iron_nest_range','iron_nest_guard','iron_nest_salvage','iron_nest_support_v1','imperial_support_v1'):
            snapshot.pop(key,None)
        __import__('slay_performance').invalidate(ctx)

async def launch(ctx,mission_id,transaction=None):
    ctx.slay_native_restart_recovered=False
    try:
        while not ctx.exit_event.is_set():
            ctx.slay_restart_battle=False
            await _launch_once(ctx,mission_id,transaction)
            if not ctx.slay_restart_battle or ctx.slay_launch_error:
                return
    finally:
        # A failure before the attempt's own teardown must not leave the branch
        # committed either. A sealed transaction ignores this call.
        if transaction is not None:
            from slay_launch_txn import rollback_launch_commit
            rollback_launch_commit(transaction,ctx)


def _exit_snapshot(bot, ctx, physical):
    from collections import Counter
    state = getattr(bot, "state", None)
    units = getattr(getattr(state, "observation_raw", None), "units", ())
    return {
        "map": getattr(physical, "map_file", None) or getattr(physical, "id", None),
        "commander": (getattr(ctx, "slay_config", None) or {}).get("commander_id"),
        "game_loop": getattr(state, "game_loop", None),
        "observed_by_owner": dict(Counter(u.owner for u in units)),
        "selected_types": dict(Counter(u.unit_type for u in units if u.is_selected)),
    }


async def _launch_once(ctx,mission_id,transaction=None):
    from aiohttp import ClientConnectionError
    from slay_native_transition import NativeProcessExited, should_reopen_restart
    from worlds.sc2 import client as c
    from worlds._sc2common.bot.main import _host_game
    from worlds._sc2common.bot.protocol import ConnectionAlreadyClosed,ProtocolError
    from slay_gear_rules import launch_mission
    from slay_performance import read_scope
    from slay_expedition import lang
    configure_launch_logging()
    s=c.slay;ai=None;profile_session=None;startup=None;started=time.monotonic();ctx.slay_game_active=True
    ctx.last_bot=None
    ctx.slay_hotkey_cleanup_active=False
    ctx.slay_launch_error=None
    def completed_notice():
        if getattr(ctx, "slay_settle_victory", None):
            return  # The journey session owns rewards and settlement recovery.
        ctx.gui_error(lang('Current mission completed','当前关卡已完成'),
            lang('Victory progress has been recorded. Collect your battle rewards to continue.','胜利进度已记录，请领取战后奖励后继续选择下一关。'))
    async def monitor():
        last_log=0.0
        last_sent=0.0
        last_detail=None
        while True:
            await asyncio.sleep(0.5)
            if ai is not None:
                if getattr(ai,'slay_barrier_required',False):
                    from slay_game_init import check_barrier_deadline, barrier_watchdog_trace
                    check_barrier_deadline(ai)
                    barrier_watchdog_trace(ai)
                    if ai.slay_barrier_running:
                        _progress(ctx,'')
                        return
                    if ai.slay_barrier_failed:continue  # Keep the watchdog for an explicit retry.
                elif ai.setup_done:
                    _progress(ctx,'')
                    return
            elapsed=int(time.monotonic()-started)
            detail=getattr(ctx,'slay_launch_progress_detail',None)
            now=time.monotonic()
            changed=detail is not last_detail
            if not getattr(ctx,'slay_cancelled_preparation',None) and (changed or (elapsed>=5 and now-last_sent>=5.0)):
                _progress(ctx,ctx.slay_launch_stage,elapsed)
                last_detail=detail
                last_sent=now
            if elapsed>=5 and now-last_log>=5.0:
                last_log=now
                LOG.info('Mission launch still pending after %s seconds: %s',elapsed,ctx.slay_launch_stage)
    watch=asyncio.create_task(monitor())
    try:
        install_process_runtime()
        stage(ctx,lang('Preparing mission files','正在准备地图和模组'),preparing=True)
        refresh_native_feature_snapshot(s,ctx,mission_id)
        with read_scope(ctx):
            physical=launch_mission(ctx,mission_id)
            variant=s.dependency_variant_for_mission(ctx,physical.id)
            import slay_mengsk_statecraft as statecraft
            budget=statecraft.build_mission_config(s,ctx,mission_id)["sliders"]["trooper"] if statecraft.enabled(ctx) else 5
            from slay_abathur_parts import enabled as assembly_enabled
            plan = None
            if assembly_enabled(ctx):
                from slay_abathur import deployment
                plan = deployment(s, ctx)
        # Compression, filesystem traversal and file replacement can take minutes
        # on a first launch. Keep them away from UI and websocket heartbeats.
        # The worker thread only updates a snapshot; the monitor task below
        # emits it on the loop, throttled and without any compile timeout.
        compile_progress={}
        def on_prepare_progress(message):
            ctx.slay_launch_progress_detail=_compile_progress_detail(message,compile_progress)
        map_settings=await _prepare_map(ctx,s,physical,variant,budget,plan,
                                        progress=on_prepare_progress)
        if s.enabled(ctx):
            stage(ctx,lang('Preparing hotkey profile','正在准备快捷键配置'),preparing=True)
            from slay_hotkey_profiles import prepare_for_launch
            profile_job=asyncio.create_task(asyncio.to_thread(prepare_for_launch))
            profile_session,interrupted=await _await_profile_task(profile_job)
            if interrupted:raise asyncio.CancelledError()
        # Cancellation ends here, before any battle receipt is allocated.
        ctx.slay_launch_cancel_token=None
        # The battle owns the committed branch from this line on.
        if transaction is not None:transaction.seal()
        # Give each attempt a distinct receipt, including retries of the same seed and map.
        ctx.slay_kh_attempt=time.time_ns()
        ai=c.ArchipelagoBot(ctx,mission_id)
        from slay_battle_potions import begin_attempt
        begin_attempt(s,ctx,mission_id,ai.slay_floor_token if s.endless_mode(ctx) else None)
        from slay_game_init import prime_barrier
        prime_barrier(ai,physical)
        stage(ctx,lang('Starting SC2 and connecting to its local API','正在启动星际2并连接本地接口'))
        await launcher_window_state(ctx,True)
        with c.DllDirectory(None):
            # The synchronous run_game nests asyncio.run inside the UI's loop.
            # Await the existing host coroutine so cancellation and timers work.
            from slay_launch_api import launch_scope
            with launch_scope(lambda text:stage(ctx,text),getattr(map_settings,'_slay_installation',None),getattr(map_settings,'path',None)) as startup:
                lobby_race = c.Race.Zerg if (getattr(ctx, 'slay_config', None) or {}).get('commander_id') == 'dehaka' else c.Race.Terran
                await _host_game(map_settings,[c.Bot(lobby_race,ai,name='Archipelago',
                    fullscreen=c.SC2World.settings.game_display_mode)],realtime=True)
        ai=ctx.last_bot or ai
        if ai.mission_completed:completed_notice()
    except asyncio.CancelledError:
        LOG.info('Mission launch cancelled during %s',getattr(ctx,'slay_launch_stage',''))
        raise
    except Exception as exc:
        active_bot=ctx.last_bot or ai
        if should_reopen_restart(ctx,active_bot,exc):
            ctx.slay_native_restart_recovered=True
            ctx.slay_restart_battle=True
            LOG.warning("SC2 exited during native restart (%s). Reopening the same mission once.",exc.exit_code)
            return
        if ctx.slay_restart_battle and (isinstance(exc,(ConnectionAlreadyClosed,ClientConnectionError)) or
                isinstance(exc,ProtocolError) and exc.is_game_over_error):
            return
        if ai is not None and ai.mission_completed and isinstance(exc,(ConnectionAlreadyClosed,ProtocolError)):
            completed_notice();return
        failed=getattr(ctx,'slay_launch_stage','')
        message=lang('Stage: ','失败阶段：')+failed+'\n'+str(exc)
        portable=os.environ.get('SLAY_DATA_DIR','').strip() or os.environ.get('SLAY_PORTABLE_ROOT','')
        if portable:message+='\n'+lang('Log: ','日志：')+str(Path(portable)/'Runtime/Logs/SlayLauncher.log')
        ctx.slay_launch_error={'mission':mission_id,'stage':failed,'elapsed':round(time.monotonic()-started,2),'exception':repr(exc)}
        if isinstance(exc, NativeProcessExited) and ai is not None:
            try:
                ctx.slay_launch_error["last_observation"] = _exit_snapshot(active_bot, ctx, physical)
            except Exception:
                LOG.warning("SC2 last observation unavailable", exc_info=True)
        LOG.exception('Mission launch failed: %s',ctx.slay_launch_error)
        from slay_hotkey_profiles import ProfileError
        title=lang('Hotkey preparation failed','快捷键准备失败') if isinstance(exc,ProfileError) else lang('Mission launch failed','关卡启动失败')
        if isinstance(exc, NativeProcessExited) and exc.exit_code not in (None, 0):
            title=lang('StarCraft II exited during the mission','星际 II 在关卡中退出')
            message+=lang(
                '\nYou can re-enter the same mission from the journey. Native battle saves remain on disk.',
                '\n可以从旅程页面重新进入同一关。原生战斗存档仍保存在磁盘上。')
        native_failure=startup.get('diagnostics') if startup else None
        ctx.slay_error_diagnostics=native_failure or {'error':repr(exc),'stage':failed}
        # The dialog needs the mission and the display mode to offer a retry.
        ctx.slay_error_diagnostics.setdefault('mission',mission_id)
        ctx.slay_error_diagnostics.setdefault('launch_options',(startup or {}).get('launch_options'))
        native_error=(startup or {}).get('native_error')
        if native_error:
            ctx.slay_error_diagnostics['native_error']=native_error
            if native_error.get('error_type')=='e_errorIdMemory':
                message+=lang(
                    '\nStarCraft II reported an out-of-memory error. Close unused apps and check available disk space for the Windows page file before retrying.',
                    '\n星际 II 报告内存不足。请关闭不用的程序，确认 Windows 分页文件所在磁盘有足够空间，再重试本关。')
        import traceback
        ctx.slay_error_diagnostics['launcher_traceback']=traceback.format_exc()
        ctx.slay_show_launch_diagnostics=True
        if native_failure:
            from slay_launch_api import startup_failure_hint
            message+='\n'+startup_failure_hint(native_failure)
        flush_launch_logging()
        await launcher_window_state(ctx,False)
        ctx.gui_error(title,message)
    finally:
        # Undo a commit that never reached the battle boundary (user cancel or a
        # preparation error) before anything reports the route. Sealed once the
        # battle started, so a cancel or crash afterwards keeps the lock.
        if transaction is not None:
            from slay_launch_txn import rollback_launch_commit
            rollback_launch_commit(transaction,ctx)
        ctx.slay_launch_cancel_token=None
        ctx.slay_cancelled_preparation=None
        watch.cancel()
        _,cleanup_interrupted=await _await_profile_task(asyncio.gather(watch,return_exceptions=True))
        restore_interrupted=False
        ctx.slay_game_active=False
        ctx.slay_launch_stage=''
        ctx.slay_launch_progress_detail=None
        manager=getattr(ctx,'ui',None)
        if manager is not None:
            from kivy.clock import Clock
            def finished(_):manager.launching=None;manager.build_mission_table(0)
            Clock.schedule_once(finished,0)
        if profile_session is not None:
            ctx.slay_hotkey_cleanup_active=True
            restore_job=asyncio.create_task(asyncio.to_thread(profile_session.finish))
            try:
                restored,restore_interrupted=await _await_profile_task(restore_job)
                LOG.info('AP hotkey profile collected (game files kept): %s',restored)
                ctx.slay_hotkey_recovery_pending=False
                if restored.get('requires_review'):
                    ctx.gui_error(lang('Hotkey edits preserved separately','快捷键修改已分别保留'),
                        lang('Different edits were found. No saved profile was overwritten. Review the local AP Hotkeys revisions: ',
                             '检测到不同修改，未覆盖已有方案。请检查群岛本地Hotkeys修订文件：')+restored.get('local_store',''))
            except Exception as exc:
                # A still-running SC2 process must keep its pending journal;
                # the next launch recovers after the game has really exited.
                LOG.exception('AP hotkey collection deferred; journal retained for recovery')
                ctx.slay_hotkey_recovery_pending=True
                ctx.slay_hotkey_recovery_error=str(exc)
                ctx.gui_error(lang('Hotkeys awaiting sync','快捷键等待同步'),
                    lang('Game hotkey files were kept; the collection journal was retained. Exit SC2 completely and retry from this client. ',
                         '游戏目录内的快捷键方案已保留；同步日记已保留，请完全退出星际2后从本客户端重试。')+str(exc))
            finally:ctx.slay_hotkey_cleanup_active=False
        await launcher_window_state(ctx,False)
        if cleanup_interrupted or restore_interrupted:raise asyncio.CancelledError()

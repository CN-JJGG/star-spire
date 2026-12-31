"""Validate a portable mission and keep failed API joins out of gameplay."""
import asyncio
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path, PurePosixPath
import json
import logging
import ntpath
import os
import sys
import time
import xml.etree.ElementTree as ET

LOG = logging.getLogger('Starcraft2')
_launch = ContextVar('slay_local_game_launch', default=None)


def _lang(english, chinese):
    from slay_expedition import lang
    return lang(english, chinese)


class LaunchAPIError(RuntimeError):
    pass


def select_initial_installation(portable_root):
    """Resolve before importing AP; its Paths class caches its first lookup."""
    portable = Path(portable_root) if portable_root is not None else None
    inherited = os.environ.get('SC2PATH', '').strip()
    # The native launcher has already applied the user's directory selection.
    if os.environ.get('SLAY_LAUNCHER_MODE', '').lower() in {'1', 'true', 'yes', 'on'}:
        if inherited and (Path(inherited) / 'Versions').is_dir():
            return Path(inherited)
    if portable is not None:
        try:
            data = Path(os.environ.get('SLAY_DATA_DIR', '').strip() or portable)
            cfg = json.loads((data / 'Config/slay_install.json').read_text(encoding='utf-8-sig'))
            if not isinstance(cfg, dict):
                cfg = {}
            selected = cfg.get('sc2_root')
            if cfg.get('sc2_root_user_selected') is True and isinstance(selected, str) and selected.strip():
                if (Path(selected) / 'Versions').is_dir():
                    return Path(selected)
        except (OSError, ValueError, TypeError):
            pass
        adjacent = next((p for p in portable.parents if (p / 'Versions').is_dir()), None)
        if adjacent is not None:
            return adjacent
    return Path(inherited) if inherited else None


def bind_installation():
    """Bind every cached path to the current selection as one validated set."""
    from worlds._sc2common.bot.paths import Paths, latest_executeble
    from worlds._sc2common.bot import logger
    selected = os.environ.get('SC2PATH', '').strip()
    base = Path(selected).expanduser().resolve() if selected else Path(Paths.BASE).resolve()
    executable = latest_executeble(base / 'Versions')
    cwd = base / 'Support64' if os.name == 'nt' else Paths.CWD
    validate_install(base, executable, cwd)
    snapshot = {'base': base, 'executable': Path(executable), 'cwd': cwd,
                'maps': base / ('maps' if (base / 'maps').is_dir() else 'Maps'),
                'replays': base / 'Replays'}
    Paths.BASE, Paths.EXECUTABLE, Paths.CWD = base, executable, cwd
    Paths.MAPS, Paths.REPLAYS = snapshot['maps'], snapshot['replays']
    os.environ['SC2PATH'] = str(base)
    logger.info('Slay selected installation: requested={}; resolved={}; executable={}', selected, base, executable)
    return snapshot


def verify_installation_snapshot(snapshot):
    if snapshot is None:
        return
    from worlds._sc2common.bot.paths import Paths
    fields = {'base': 'BASE', 'executable': 'EXECUTABLE', 'cwd': 'CWD', 'maps': 'MAPS', 'replays': 'REPLAYS'}
    for key, attribute in fields.items():
        expected, actual = snapshot[key], getattr(Paths, attribute)
        if (None if expected is None else Path(expected).resolve()) != (None if actual is None else Path(actual).resolve()):
            raise LaunchAPIError(_lang('The selected SC2 directory changed while preparing the mission. Please launch again.',
                                      '准备关卡时星际2目录已更改，请重新进入关卡。'))
    selected = os.environ.get('SC2PATH', '').strip()
    if selected and Path(selected).resolve() != snapshot['base'].resolve():
        raise LaunchAPIError(_lang('The selected SC2 directory changed while preparing the mission. Please launch again.',
                                  '准备关卡时星际2目录已更改，请重新进入关卡。'))


def note_process_start(process):
    record = _launch.get()
    snapshot = record.get('installation') if record else None
    verify_installation_snapshot(snapshot)
    process._slay_startup_started = time.time()
    process._slay_startup_record = record
    environment, changes = game_process_environment()
    process._slay_launch_environment = environment
    arguments = process._arguments
    if os.name == 'nt' and arguments.get('-displayMode') == '0':
        # Windowed launch otherwise reuses arbitrary saved monitor geometry.
        for name, value in (('-windowwidth', '1280'), ('-windowheight', '720'), ('-windowx', '32'), ('-windowy', '32')):
            arguments.setdefault(name, value)
    if record is not None:
        record['launch_options'] = dict(arguments)
        record['environment_changes'] = changes
        record['installation_metadata'] = installation_runtime_info(snapshot['base'] if snapshot else os.environ.get('SC2PATH', ''))
        try:
            from slay_hotkey_profiles import process_integrity_level
            record['launcher_integrity_rid'] = process_integrity_level()
        except OSError:
            record['launcher_integrity_rid'] = None


def game_process_environment():
    """Do not pass Python/Kivy's DLL search paths to the native game."""
    environment = os.environ.copy()
    if os.name != 'nt':
        return environment, {'removed_path_entries': [], 'removed_keys': []}
    portable = os.environ.get('SLAY_PORTABLE_ROOT', '').strip()
    roots = [str(Path(sys.executable).parent)]
    if portable:
        roots += [str(Path(portable) / 'Runtime'), str(Path(portable).resolve() / 'Runtime')]
    for name in ('angle', 'glew', 'sdl2'):
        roots += list(getattr(sys.modules.get('kivy_deps.' + name), 'dep_bins', []))
    def normalized(value):
        return ntpath.normcase(ntpath.abspath(os.path.expandvars(value.strip().strip('"')))).rstrip('\\')
    roots = [normalized(p) for p in roots]
    source_path = os.environ.get('SLAY_GAME_BASE_PATH', os.environ.get('PATH', ''))
    kept, removed = [], []
    for entry in source_path.split(os.pathsep):
        path = normalized(entry) if entry.strip() else ''
        if not path or any(path == root or path.startswith(root + '\\') for root in roots):
            removed.append(entry)
        else:
            kept.append(entry)
    environment['PATH'] = os.pathsep.join(kept)
    keys = [key for key in environment if key.upper().startswith(('SDL_', 'PYTHON', 'SLAY_'))]
    for key in keys:
        del environment[key]
    return environment, {'removed_path_entries': removed, 'removed_keys': keys}


def installation_runtime_info(base):
    result = {}
    try:
        lines = (Path(base) / '.build.info').read_text('utf-8-sig').splitlines()
        fields = [value.split('!', 1)[0] for value in lines[0].split('|')]
        records = [dict(zip(fields, line.split('|'))) for line in lines[1:]]
        result['active_versions'] = [row.get('Version') for row in records if row.get('Active') == '1']
    except (OSError, IndexError, UnicodeError):
        result['active_versions'] = []
    try:
        import re
        from slay_hotkey_profiles import default_userdata
        path = default_userdata() / 'ExecuteInfo.txt'
        with path.open('rb') as stream:
            raw = stream.read(65536)
        if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
            text = raw.decode('utf-16')
        else:
            try:text = raw.decode('utf-8-sig')
            except UnicodeError:text = raw.decode('mbcs' if os.name == 'nt' else 'utf-8', errors='replace')
        match = re.search(r'(?im)^\s*executable\s*=\s*(.*?)\s*$', text)
        result['execute_info_before_launch'] = match.group(1) if match else None
    except OSError:
        result['execute_info_before_launch'] = None
    return result


def startup_log_directories(process):
    roots = [Path(process._tmp_dir)]
    if os.name == 'nt':
        import ctypes
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0:
            roots.append(Path(buffer.value) / 'StarCraft II/GameLogs')
    return roots


# SC2 writes the graphics backend log next to its user settings. It is small,
# free-form text, so only a bounded tail is ever read.
GRAPHICS_LOG_NAME = 'Graphics.txt'
GRAPHICS_TAIL_BYTES = 65536
D3D9_MARKERS = (
    'lost d3d9 device',
    'd3d9 device lost',
    'd3d9 device reset',
    'e_errorkindgfx',
    'd3derr_devicelost',
    'device reset failed',
)
D3D9_DIAGNOSIS = 'd3d9_device_lost'


def graphics_log_candidates(process):
    """Recent Graphics.txt files belonging to this launch, newest first."""
    cutoff = getattr(process, '_slay_startup_started', None)
    if cutoff is None:
        # Never read a log written before this attempt started.
        return []
    candidates = []
    seen = set()
    for root in startup_log_directories(process):
        for directory in (Path(root), Path(root) / 'GameLogs'):
            try:
                entries = list(directory.iterdir())
            except OSError:
                continue
            for path in entries:
                if not path.name.casefold().endswith('graphics.txt'):
                    continue
                try:
                    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
                        continue
                    key = str(path.resolve()).casefold()
                    if key in seen:
                        continue
                    stat = path.stat()
                except OSError:
                    continue
                if not path.is_file() or stat.st_size <= 0 or stat.st_mtime < cutoff:
                    continue
                seen.add(key)
                candidates.append((stat.st_mtime, path))
    return [path for _, path in sorted(candidates, key=lambda item: item[0], reverse=True)[:8]]


def graphics_log_tail(path, limit=GRAPHICS_TAIL_BYTES):
    """Read a bounded tail without following a link the log may have become."""
    try:
        with path.open('rb') as stream:
            stream.seek(max(0, path.stat().st_size - limit))
            raw = stream.read(limit)
    except OSError:
        return ''
    for encoding in ('utf-8', 'utf-16-le'):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if text.count('\0') > len(text) // 100:
            continue
        return text
    return raw.decode('utf-8', errors='ignore')


def _graphics_markers(text):
    """The D3D9 device-loss markers present in one tail, without false hits."""
    folded = text.casefold()
    return [marker for marker in D3D9_MARKERS if marker in folded]


def detect_graphics_device_loss(process):
    """First D3D9 device-loss evidence found in the newest Graphics.txt."""
    for path in graphics_log_candidates(process):
        markers = _graphics_markers(graphics_log_tail(path))
        if markers:
            return {'diagnosis': D3D9_DIAGNOSIS, 'path': str(path), 'markers': markers}
    return None


def _native_memory_report(text):
    import re
    result = {}
    match = re.search(r'<ErrorType>\s*(\w+)', text)
    if match:
        result['error_type'] = match[1]
    # Only retain the script identifier and game clock, never arguments,
    # account data, user paths, binary dumps or replay content.
    context = re.search(r'(?m)^<Set\.FunctionContext>[ \t]+TrigFunc[ \t]+([A-Za-z_]\w{0,127})[ \t]*\r?$', text)
    if context:
        result['trigger'] = context[1]
    for field, key in (('GameLoop', 'game_loop'), ('GameTime', 'game_seconds')):
        value = re.search(r'(?m)^' + field + r'[ \t]+(\d{1,10}(?:\.\d{1,10})?)[ \t]*\r?$', text)
        if value:
            result[key] = int(float(value[1])) if field == 'GameLoop' else float(value[1])
    for name, key in (('Physical Mem Free', 'free_ram_mib'),
                      ('Process Commit Free', 'free_commit_mib'),
                      ('Pagefile Usage', 'game_commit_mib')):
        match = re.search(r'(?m)^[ \t]*' + name + r'[ \t]+[\d,]+[ \t]+[\d,]+[ \t]+([\d,]+)', text)
        if match:
            result[key] = int(match[1].replace(',', '')) // 1048576
    return result


def _recent_native_error(process):
    # Only a single recent SC2 error is usable. Never log raw dumps or settings.
    now = time.time()
    cutoff = max(getattr(process, '_slay_startup_started', now) - 1, now - 90)
    matches = []
    for root in startup_log_directories(process):
        if not root.is_dir():
            continue
        for folder in root.iterdir():
            if not folder.name.endswith((' Error', ' Crash')) or not folder.is_dir():
                continue
            if folder.is_symlink() or getattr(folder, 'is_junction', lambda: False)():
                continue
            try:
                stamp = time.mktime(time.strptime(folder.name[:19], '%Y-%m-%d %H.%M.%S'))
            except (ValueError, OverflowError):
                continue
            if not cutoff <= stamp <= now + 1:
                continue
            path = folder / (folder.name + '.txt')
            if path.is_file() and not path.is_symlink() and path.stat().st_mtime >= cutoff:
                matches.append(path)
    if len(matches) == 1:
        with matches[0].open('rb') as stream:
            return _native_memory_report(stream.read(4194304).decode('utf-8', 'ignore'))


def capture_startup_failure(process, error):
    """Keep small native log tails before the API-owned temp folder is removed."""
    record = getattr(process, '_slay_startup_record', None)
    portable = os.environ.get('SLAY_DATA_DIR', '').strip() or os.environ.get('SLAY_PORTABLE_ROOT', '').strip()
    native = None
    if record and (record.get('process_state_before_cleanup') or {}).get('exit_code') not in (None, 0):
        native = _recent_native_error(process)
        if native:
            record['native_error'] = native
            LOG.error('SC2 native error near exit: %s', native)
    if not portable or not record or record.get('joined'):
        return None
    report = {'error': repr(error), 'ping': record.get('ping'), 'responses': record.get('responses', []),
              'selected_installation': {k: str(v) if v is not None else None for k, v in (record.get('installation') or {}).items()},
              'map': record.get('map'), 'launch_options': record.get('launch_options'),
              'environment_changes': record.get('environment_changes'),
              'installation_metadata': record.get('installation_metadata'),
              'launcher_integrity_rid': record.get('launcher_integrity_rid'),
              'process_state_before_cleanup': record.get('process_state_before_cleanup'),
              'logs': []}
    if native:
        report['native_error'] = native
    roots = startup_log_directories(process)
    cutoff = getattr(process, '_slay_startup_started', time.time()) - 2
    candidates = []
    for root in roots:
        if not root.is_dir():
            continue
        # No Banks/saves/configs, no reparse traversal and at most three levels.
        pending = [(root, 0)]
        while pending and len(candidates) < 128:
            directory, depth = pending.pop()
            for path in directory.iterdir():
                if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
                    continue
                if path.is_dir() and depth < 2:
                    if path.name.endswith((' Error', ' Crash')):
                        continue
                    pending.append((path, depth + 1))
                elif path.suffix.casefold() in {'.log', '.txt'} and path.is_file() and path.stat().st_mtime >= cutoff:
                    candidates.append(path)
                    if len(candidates) >= 128:
                        break
    for path in sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True)[:8]:
        with path.open('rb') as stream:
            stream.seek(max(0, path.stat().st_size - 65536))
            report['logs'].append({'path': str(path), 'tail': stream.read(65536).decode('utf-8', errors='replace')})
    # A fast failure stops the wait early, so the launcher may still hold the
    # D3D9 evidence in Graphics.txt rather than in a captured log tail.
    early = detect_graphics_device_loss(process)
    if early:
        report['graphics_log'] = early
    report.update(classify_startup_logs(report['logs']))
    filename = 'SlaySC2StandaloneFailure.json' if record.get('independent_probe') else 'SlaySC2StartupFailure.json'
    target = Path(portable) / 'Runtime/Logs' / filename
    report['path'] = str(target)
    report['captured_before_cleanup'] = True
    # Retain the actual report even if a filesystem/AV rule prevents saving it.
    record['diagnostics'] = report
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = target.with_suffix('.json.tmp')
        staged.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(staged, target)
    except OSError as write_error:
        report['write_error'] = str(write_error)
        LOG.exception('Native startup report retained in memory; could not write %s', target)
    # The conclusion belongs in the main launcher log, not only in the JSON.
    LOG.error('SC2 startup failure: diagnosis=%s; display mode=%s; evidence=%s; report=%s; file_written=%s',
              report.get('diagnosis'), (report.get('launch_options') or {}).get('-displayMode'),
              [entry.get('path') for entry in report.get('evidence', [])], target,
              'write_error' not in report)
    from worlds._sc2common.bot import logger
    logger.info('SC2 startup failure diagnostics: {} ({} native log tails; file_written={})',
                target, len(report['logs']), 'write_error' not in report)
    return target


async def wait_for_join(client, request, timeout=None, poll=None, interval=1.0):
    """Await a join_game response, failing fast on D3D9 device loss.

    Only the wait is intercepted; the request itself still runs through the
    protocol read with its own configured timeout. This watcher is what turns a
    dead game into an immediate answer instead of a full timeout.
    """
    from worlds._sc2common.bot.protocol import StartupWaitAborted, startup_timeout
    if poll is None:
        # The owned SC2 process carries this attempt's start time, which bounds
        # which Graphics.txt files count as evidence for it.
        process = (getattr(client, 'slay_process_owner', None)
                   or getattr(client, '_slay_process', None))
        poll = (lambda: detect_graphics_device_loss(process)) if process is not None else (lambda: None)
    if timeout is None:
        timeout = startup_timeout()
    read = asyncio.ensure_future(request)
    evidence = None
    try:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            left = deadline - loop.time()
            if left <= 0:
                # The protocol read owns the timeout and its own cleanup.
                return await asyncio.shield(read)
            done, _ = await asyncio.wait({read}, timeout=min(interval, left))
            if done:
                return read.result()
            try:
                evidence = await asyncio.to_thread(poll)
            except Exception:
                LOG.exception('Graphics log watch failed; continuing to wait for the join')
                evidence = None
            if evidence:
                break
        await client._ws.close()
        LOG.error('SC2 join_game aborted: DirectX device lost while loading the map; evidence=%s',
                  evidence.get('path'))
        raise StartupWaitAborted(_device_lost_message(evidence), evidence)
    except asyncio.CancelledError:
        # A real cancel still owns the pending read, exactly as before this
        # watcher existed: the response must arrive before the cancel is
        # re-raised, otherwise Protocol.__request would be cancelled twice.
        try:
            await asyncio.shield(read)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOG.info('join_game read failed while cancelling', exc_info=True)
        raise
    finally:
        if evidence:
            # The websocket is already closed, so the abandoned protocol read
            # may fail instead of cancelling cleanly. Never let that secondary
            # error replace the device-loss diagnosis.
            if not read.done():
                read.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await read


def classify_startup_logs(logs):
    """Label evidence in a failed launch, without claiming its unique cause."""
    evidence = []
    for item in logs:
        found = _graphics_markers(item.get('tail', ''))
        if found:
            evidence.append({'path': item.get('path', ''), 'markers': found})
    return {'diagnosis': D3D9_DIAGNOSIS if evidence else 'unknown', 'evidence': evidence}


def startup_failure_hint(report):
    if report.get('write_error'):
        message = _lang('Could not save the native report; use Copy diagnostics in this dialog.',
                        '原生诊断文件未能写入，请使用此窗口的“复制诊断”。')
    else:
        message = _lang('SC2 native startup report: ', '星际2原生启动诊断：') + report.get('path', '')
    if report.get('diagnosis') == D3D9_DIAGNOSIS:
        message += '\n' + _lang(
            'The graphics log recorded DirectX device loss/reset failure. This is often a transient graphics glitch: '
            'retry the mission first. If it keeps happening, use windowed mode (the "Retry in windowed mode" button '
            'or /windowed_mode true in the launcher console), then check display-mode/overlay/driver conflicts. '
            'This evidence does not establish a unique cause.',
            '图形日志记录了DirectX设备丢失／重置失败。这类记录常见于偶发的图形异常：请先直接重试本关；'
            '若反复出现，可改用窗口模式（点击“以窗口模式重试”，或在启动器命令栏输入 /windowed_mode true），'
            '再检查显示模式、覆盖层和显卡驱动冲突。这条记录尚不能确定唯一原因。')
    return message


def validate_install(base, executable, working_directory):
    base, executable = Path(base).resolve(), Path(executable).resolve()
    if not executable.is_relative_to((base / 'Versions').resolve()) or not executable.is_file():
        raise LaunchAPIError(_lang('The selected SC2 installation has no usable game executable: ',
                                  '所选星际2安装目录中找不到游戏程序：') + str(executable))
    if executable.stat().st_size == 0 or working_directory is not None and not Path(working_directory).is_dir():
        raise LaunchAPIError(_lang('The SC2 installation is incomplete. Repair the selected installation: ',
                                  '所选星际2安装不完整，请修复该安装目录：') + str(base))


def _document_info(path):
    import mpyq
    with path.open('rb') as stream:
        archive = mpyq.MPQArchive(stream, listfile=False)
        raw = archive.read_file('DocumentInfo')
    if not raw:
        raise LaunchAPIError(_lang('Missing map/mod metadata: ', '地图或模组缺少元数据：') + str(path))
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise LaunchAPIError(_lang('Invalid map/mod metadata: ', '地图或模组元数据损坏：') + str(path)) from error
    if root.tag != 'DocInfo':
        raise LaunchAPIError(_lang('Invalid map/mod metadata root: ', '地图或模组元数据格式错误：') + str(path))
    return root


def validate_map_install(map_settings, base):
    """Check the actual packed custom dependency closure, not a developer path."""
    base = Path(base).resolve()
    game_map = Path(map_settings.path).resolve()
    if not game_map.is_relative_to((base / 'Maps').resolve()) or not game_map.is_file():
        raise LaunchAPIError(_lang('The mission is not installed under the selected SC2 directory: ',
                                  '关卡未正确安装到所选星际2目录：') + str(game_map))
    pending, seen, official = [game_map], set(), set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        root = _document_info(path)
        for entry in root.findall('./Dependencies/Value'):
            value = (entry.text or '').strip().replace('\\', '/')
            if not value.startswith('file:'):
                # Official dependencies commonly carry a bnet handle followed
                # by a local CASC fallback; include those in the same audit.
                _, separator, fallback = value.rpartition(',file:')
                if not separator:
                    continue
                value = 'file:' + fallback
            relative = PurePosixPath(value[5:])
            if relative.is_absolute() or '..' in relative.parts or any(':' in p for p in relative.parts):
                raise LaunchAPIError(_lang('Invalid dependency path: ', '模组依赖路径无效：') + value)
            if relative.parts and relative.parts[0].casefold() == 'campaigns':
                # Official campaigns are normally in CASC, not loose folders.
                official.add(str(relative))
            elif relative.name.casefold().startswith('archipelago') and relative.suffix.casefold() == '.sc2mod':
                dependency = base.joinpath(*relative.parts).resolve()
                if not dependency.is_relative_to((base / 'Mods').resolve()) or not dependency.is_file():
                    raise LaunchAPIError(_lang('Missing installed custom mod: ', '所选游戏目录缺少已安装模组：') + str(dependency))
                pending.append(dependency)
    LOG.info('Portable mission preflight passed: map=%s; custom documents=%s; official campaigns=%s',
             game_map, len(seen), sorted(official))
    return {'map': str(game_map), 'custom_documents': len(seen), 'official_campaigns': sorted(official)}


def _phase(record, key, english, chinese):
    if key not in record['phases']:
        record['phases'].add(key)
        record['notify'](_lang(english, chinese))


def _has(message, field):
    try:
        return message.HasField(field)
    except (ValueError, AttributeError):
        return False


def _error_description(payload):
    number = int(getattr(payload, 'error', 0))
    descriptor = payload.DESCRIPTOR.fields_by_name.get('error')
    enum = descriptor.enum_type.values_by_number.get(number) if descriptor and descriptor.enum_type else None
    code = enum.name if enum else str(number)
    details = getattr(payload, 'error_details', '')
    return code + (': ' + details if details else '')


def _device_lost_message(evidence):
    """A written-Chinese explanation naming the map load, not a guess at cause."""
    path = (evidence or {}).get('path', '')
    return _lang(
        'DirectX lost the graphics device while SC2 was loading the map, so the mission never started. '
        'This is often transient: retry the mission first, and use windowed mode if it repeats. Evidence: ' + path,
        '星际2在加载地图时 DirectX 设备丢失（Lost D3D9 device），地图未能加载完成，关卡没有开始。'
        '这类情况通常是偶发异常：请先直接重试本关；若反复出现，可改用窗口模式。证据文件：' + path)


def install():
    from worlds._sc2common.bot.protocol import Protocol, ProtocolError
    from worlds._sc2common.bot.data import Status
    if getattr(Protocol, '_slay_checked_startup', False):
        return
    original = Protocol._execute

    async def execute(client, **request):
        record = _launch.get()
        if record is None or not record['active']:
            return await original(client, **request)
        verify_installation_snapshot(record.get('installation'))
        kind = next(iter(request)) if len(request) == 1 else ''
        if kind == 'create_game':
            _phase(record, kind, 'Creating the mission in SC2', '正在星际2中创建关卡')
        elif kind == 'join_game':
            _phase(record, kind, 'Joining the mission', '正在加入关卡')
        elif kind == 'data':
            if not record['joined']:
                raise LaunchAPIError(_lang('SC2 has not accepted the mission join; game data was not requested.',
                                          '星际2尚未成功加入关卡，已停止读取游戏数据。'))
            _phase(record, kind, 'Reading mission data', '正在读取关卡数据')
        try:
            if kind == 'join_game':
                response = await wait_for_join(client, original(client, **request))
            else:
                response = await original(client, **request)
        except ProtocolError as error:
            if kind in ('create_game', 'join_game', 'data'):
                raise LaunchAPIError(_lang('SC2 API failed during ', '星际2接口失败于 ')
                                     + kind + ': ' + str(error)) from error
            raise
        if kind == 'ping' and _has(response, 'ping'):
            ping = response.ping
            record['ping'] = {name: getattr(ping, name) for name in ('game_version', 'data_version', 'data_build', 'base_build')}
            from worlds._sc2common.bot import logger
            logger.info('SC2 startup version: {}', record['ping'])
        if kind in ('create_game', 'join_game'):
            if not _has(response, kind):
                raise LaunchAPIError(_lang('SC2 returned no startup result for ', '星际2未返回启动结果：') + kind)
            payload = getattr(response, kind)
            record['responses'].append({'request': kind, 'status': str(getattr(client, '_status', None)), 'result': str(payload).strip()})
            LOG.info('SC2 startup result: request=%s; status=%s; result=%s', kind,
                     getattr(client, '_status', None), str(payload).strip())
            if _has(payload, 'error') and payload.error:
                raise LaunchAPIError(_lang('SC2 rejected ', '星际2拒绝了 ') + kind + ': ' + _error_description(payload))
            if kind == 'join_game':
                if payload.player_id <= 0 or client._status not in (Status.in_game, Status.in_replay):
                    raise LaunchAPIError(_lang('SC2 did not enter the mission: ', '星际2未进入关卡：')
                                         + 'player_id=' + str(payload.player_id) + '; status=' + str(client._status))
                record['joined'] = True
        return response

    Protocol._execute = execute
    Protocol._slay_checked_startup = True


@contextmanager
def launch_scope(notify, installation=None, game_map=None, process=None):
    install()
    verify_installation_snapshot(installation)
    record = {'notify': notify, 'phases': set(), 'joined': False, 'active': True,
              'installation': installation, 'responses': [], 'map': str(game_map) if game_map else None,
              'process': process}
    token = _launch.set(record)
    try:
        yield record
    finally:
        record['active'] = False
        _launch.reset(token)


async def independent_startup_probe(base, game_map, portable):
    """Join the same installed map without Kivy, profile switching or an AP bot."""
    from types import SimpleNamespace
    from worlds._sc2common.bot.sc2process import SC2Process
    from worlds._sc2common.bot.client import Client
    from worlds._sc2common.bot.player import Human
    from worlds._sc2common.bot.data import Race
    from slay_launch import install_process_runtime
    os.environ['SLAY_PORTABLE_ROOT'] = str(portable)
    os.environ['SC2PATH'] = str(base)
    os.environ['SLAY_GAME_BASE_PATH'] = os.environ.get('PATH', '')
    installation = bind_installation()
    game_map = Path(game_map).resolve()
    validate_map_install(SimpleNamespace(path=game_map), installation['base'])
    install_process_runtime()
    result = {'kind': 'independent_probe', 'map': str(game_map), 'accepted': False,
              'gui_imported': any(key == 'kivy' or key.startswith('kivy.') for key in sys.modules),
              'user_hotkeys_changed': False, 'route_progress_changed': False}
    record = None
    try:
        with launch_scope(lambda text: print(text, flush=True), installation, game_map) as record:
            record['independent_probe'] = True
            async with SC2Process(fullscreen=False, resolution=(1280, 720), placement=(32, 32)) as server:
                await server.ping()
                settings = SimpleNamespace(path=game_map, name=game_map.stem,
                                           relative_path=game_map.relative_to(installation['base']))
                await server.create_game(settings, [Human(Race.Terran)], realtime=True)
                client = Client(server._ws)
                result['player_id'] = await client.join_game(name='Slay startup check', race=Race.Terran)
                await client.get_game_info()
                result['accepted'] = True
                try:
                    import asyncio
                    await asyncio.wait_for(client.quit(), timeout=5)
                except Exception:
                    LOG.exception('Standalone probe accepted; graceful exit request failed')
    except Exception as error:
        result['error'] = repr(error)
        LOG.exception('Independent startup check failed')
    if record:
        result['ping'] = record.get('ping')
        result['launch_options'] = record.get('launch_options')
        result['diagnostics'] = record.get('diagnostics')
        result['installation_metadata'] = record.get('installation_metadata')
        result['launcher_integrity_rid'] = record.get('launcher_integrity_rid')
    return result


def startup_probe_main():
    import argparse
    import asyncio
    parser = argparse.ArgumentParser(description='Test native SC2 map startup without the launcher GUI or AP gameplay bot.')
    parser.add_argument('--startup-probe', action='store_true')
    parser.add_argument('--base', required=True)
    parser.add_argument('--map', required=True)
    parser.add_argument('--portable', required=True)
    parser.add_argument('--wait', action='store_true')
    parser.add_argument('--wait-for-pid', type=int)
    parser.add_argument('--wait-for-created', type=float)
    args = parser.parse_args()
    os.environ['SLAY_PORTABLE_ROOT'] = args.portable
    os.environ['SC2PATH'] = args.base
    from slay_launch import configure_launch_logging
    configure_launch_logging()
    global _lang
    _lang = lambda en, zh: zh
    result = None
    try:
        if args.wait_for_pid:
            import psutil
            try:
                parent = psutil.Process(args.wait_for_pid)
                if args.wait_for_created is None or abs(parent.create_time() - args.wait_for_created) < .01:
                    print('正在等待启动器完全退出，以隔离图形环境……', flush=True)
                    parent.wait(timeout=30)
            except psutil.NoSuchProcess:
                pass
        from slay_hotkey_profiles import running_sc2_pids
        active = running_sc2_pids()
        if active:
            raise LaunchAPIError('请先完全退出星际2再进行独立检测；未关闭任何已有游戏进程。PID=' + str(active))
        result = asyncio.run(independent_startup_probe(args.base, args.map, args.portable))
    except Exception as error:
        LOG.exception('Could not run independent startup check')
        result = {'kind': 'independent_probe', 'accepted': False, 'error': repr(error)}
    data = os.environ.get('SLAY_DATA_DIR', '').strip() or args.portable
    target = Path(data) / 'Runtime/Logs/SlaySC2StandaloneProbe.json'
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), 'utf-8')
    except OSError as error:
        result['write_error'] = str(error)
    print('\n独立启动检测：' + ('同一关卡成功加载' if result.get('accepted') else '同一关卡仍未加载'), flush=True)
    summary = {key: value for key, value in result.items() if key != 'diagnostics'}
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print('诊断文件：' + str(target), flush=True)
    if args.wait:
        try:input('\n请复制以上结果后，按回车关闭。')
        except (EOFError, KeyboardInterrupt):pass
    return 0 if result.get('accepted') else 1


if __name__ == '__main__':
    # Helpers imported by slay_launch must share this module's launch ContextVar.
    sys.modules['slay_launch_api'] = sys.modules[__name__]
    raise SystemExit(startup_probe_main())

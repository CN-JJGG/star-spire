"""Stage an SC2 hotkey profile permanently and collect edits into local AP storage.

Once a profile is written to the game directory it is never withdrawn: the
offline-root profile file and the ``hotkeyprofile`` selector stay in place
after the game exits, so third-party tools can keep editing the profile.
Account copies are staged for the game session and consolidated back into the
single offline-root profile afterwards. Existing valid profile edits are
adopted as-is instead of being overwritten. A durable
journal precedes every mutation. Normal SC2 profiles are migration sources only.
Nothing runs at import time.
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sys
import time
import uuid

LOG = logging.getLogger('Starcraft2')
PROFILE_NAME = 'Archipelago_SlayTheStarCraft'
TEMPLATE_PROFILE = b'[Settings]\n\n[Hotkeys]\n\n[Commands]\n'
SELECTOR = re.compile(rb'(?im)^[ \t]*hotkeyprofile[ \t]*=[^\r\n]*(?:\r?\n|$)')
VALUE = re.compile(rb'(?im)^[ \t]*hotkeyprofile[ \t]*=([^\r\n]*)')


class ProfileError(RuntimeError):
    pass


class RecoveryDeferred(ProfileError):
    pass


class ProfileAccessError(ProfileError):
    """A permission/storage failure, distinct from a live transaction lock."""


class ProfileBusyError(ProfileError):
    pass


def process_integrity_level():
    """Read our token, never change file labels, privileges or system policy."""
    if sys.platform != 'win32':
        return None
    from ctypes import wintypes as W
    advapi = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetCurrentProcess.restype = W.HANDLE
    kernel.CloseHandle.argtypes = [W.HANDLE]
    advapi.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, ctypes.POINTER(W.HANDLE)]
    advapi.OpenProcessToken.restype = W.BOOL
    advapi.GetTokenInformation.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD)]
    advapi.GetTokenInformation.restype = W.BOOL
    advapi.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
    advapi.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    advapi.GetSidSubAuthority.argtypes = [ctypes.c_void_p, W.DWORD]
    advapi.GetSidSubAuthority.restype = ctypes.POINTER(W.DWORD)
    token = W.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        return None
    try:
        size = W.DWORD()
        advapi.GetTokenInformation(token, 25, None, 0, ctypes.byref(size))
        if not size.value or size.value > 65536:
            return None
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 25, buffer, size.value, ctypes.byref(size)):
            return None
        sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
        count = advapi.GetSidSubAuthorityCount(sid)
        if not count or not count[0]:
            return None
        rid = advapi.GetSidSubAuthority(sid, count[0] - 1)
        return int(rid[0]) if rid else None
    finally:
        kernel.CloseHandle(token)


def _access_error(operation, path, error):
    if operation == 'lock':
        operation = _text('lock', '锁定')
    code = 'errno=' + str(getattr(error, 'errno', None)) + ', winerror=' + str(getattr(error, 'winerror', None))
    return ProfileAccessError(_text(
        f'Cannot {operation} hotkey file/directory: {path} ({code}; {error}). '
        'Check this process\'s write permission and security-software records. No lock was bypassed.',
        f'无法{operation}快捷键文件／目录：{path}（{code}；{error}）。'
        '请检查客户端的写入权限及安全软件拦截记录；未绕过安全锁。'))


def _check_integrity():
    level = process_integrity_level()
    LOG.info('Hotkey preflight: process integrity RID=%s', hex(level) if level is not None else 'unknown')
    if level is not None and level < 0x2000:
        raise ProfileAccessError(_text(
            f'The client is running at low integrity (RID={hex(level)}) and cannot safely switch user hotkeys. '
            'Check the installation integrity labels or sandbox settings; restart from a normal user process.',
            f'客户端正以低完整性级别运行（RID={hex(level)}），无法安全切换用户快捷键。'
            '请检查安装目录的完整性标签或沙箱设置，并从正常用户进程重新启动。'))


def _check_writable(directory):
    directory = Path(directory)
    probe = directory / ('.SlayHotkeyProbe-' + uuid.uuid4().hex)
    created = False
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with probe.open('xb') as stream:
            created = True
            stream.write(b'0')
            stream.flush()
    except OSError as error:
        raise _access_error(_text('write', '写入'), directory, error) from error
    finally:
        if created:
            try:
                probe.unlink()
            except OSError as error:
                raise _access_error(_text('remove temporary probe from', '清理临时探针于'), directory, error) from error


def _text(en, zh):
    # launch already imports the existing lang() helper. Reuse it lazily;
    # standalone tests and importing this module never initialize UI/config.
    module = sys.modules.get('slay_expedition') or sys.modules.get('worlds.sc2.slay_expedition')
    lang = getattr(module, 'lang', None)
    return lang(en, zh) if callable(lang) else en


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _read(path):
    path = Path(path)
    return path.read_bytes() if path.is_file() else None


def _atomic(path, data):
    path = Path(path)
    if isinstance(data, str):
        data = data.encode('utf-8')
    if _read(path) == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with tmp.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _json(path, value):
    _atomic(path, json.dumps(value, ensure_ascii=False, indent=2))


def _selected(data):
    if data is None:
        return ''
    matches = list(VALUE.finditer(data))
    return matches[-1].group(1).strip().decode('utf-8', 'replace') if matches else ''


def _select(data, name):
    prefix = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    body = data[len(prefix):]
    key = name.encode('ascii')
    if VALUE.search(body):
        return prefix + VALUE.sub(lambda m: m.group(0).split(b'=', 1)[0] + b'=' + key, body)
    ending = b'\r\n' if b'\r\n' in body else b'\n'
    return prefix + body + (b'' if not body or body.endswith(b'\n') else ending) + b'hotkeyprofile=' + key + ending


def _restore_selector(current, original, name, force=False):
    """Restore the pre-AP selection, preserving all unrelated current fields."""
    prefix = b'\xef\xbb\xbf' if current.startswith(b'\xef\xbb\xbf') else b''
    body = current[len(prefix):]
    values = [m.group(1).strip().decode('utf-8', 'replace') for m in VALUE.finditer(body)]
    if not force and (not values or any(value != name for value in values)):
        return current, 'user_selection_preserved'
    old_body = original[3:] if original.startswith(b'\xef\xbb\xbf') else original
    old_lines = [m.group(0) for m in SELECTOR.finditer(old_body)]
    if not values:
        ending = b'\r\n' if b'\r\n' in body else b'\n'
        return prefix + body + (b'' if not body or body.endswith(b'\n') else ending) + b''.join(old_lines), 'restored_own_selector_only'
    first = True
    def replace(match):
        nonlocal first
        result = b''.join(old_lines) if first else b''
        first = False
        return result
    restored = prefix + SELECTOR.sub(replace, body)
    # Appending our formerly absent selector can have required a separator.
    # Exact reversal is possible when SC2 changed no other settings.
    if current == _select(original, name):
        restored = original
    return restored, 'restored_own_selector_only'


def _validate_profile(data):
    if not data or b'\x00' in data:
        return False, 'empty or binary profile'
    try:
        text = data.decode('utf-8-sig')
    except UnicodeError:
        return False, 'invalid UTF-8 profile'
    sections = set(); keys = set(); section = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith((';', '#', '//')):
            continue
        if line.startswith('['):
            if not re.fullmatch(r'\[[A-Za-z][A-Za-z0-9_]*\]', line):
                return False, 'malformed section header'
            section = line[1:-1].casefold()
            if section in sections:
                return False, 'duplicate section'
            sections.add(section)
        elif section is None or '=' not in line or not line.partition('=')[0].strip():
            return False, 'malformed or truncated entry'
        else:
            key = (section, line.partition('=')[0].strip().casefold())
            if key in keys:
                return False, 'duplicate binding entry'
            keys.add(key)
    # SC2 stores a custom layout as a delta: only the bindings the player
    # changed. A profile may have [Hotkeys], [Commands], or only [Settings]
    # with explicit settings entries (e.g. Grid=1 / Suffix=0_Default), while a
    # truncated bare "[Settings]" header with no keys at all is still rejected.
    has_binding_section = bool(sections & {'hotkeys', 'commands'})
    has_settings_entries = 'settings' in sections and any(sec == 'settings' for sec, _ in keys)
    if not has_binding_section and not has_settings_entries:
        return False, 'missing Hotkeys or Commands section'
    return True, ''


def _inherit_burrow_keys(seed):
    """Drop blank shared burrow overrides only in the staged AP profile.

    SC2 saves bindings as deltas. A blank value disables the native key,
    whereas an omitted command inherits the active layout's default.
    """
    commands = False
    kept = []
    for line in seed.splitlines(keepends=True):
        entry = line.removeprefix(b'\xef\xbb\xbf').strip().lower()
        if entry.startswith(b'['):
            commands = entry == b'[commands]'
        elif commands:
            key, sep, value = entry.partition(b'=')
            if sep and not value.strip() and key.strip() in (b'burrowdown', b'burrowup', b'burrowmove'):
                continue
        kept.append(line)
    return b''.join(kept)


def running_sc2_pids():
    """Read process names without starting a shell or polling the disk."""
    if sys.platform == 'win32':
        from ctypes import wintypes as W
        class Entry(ctypes.Structure):
            _fields_ = [('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ProcessID', W.DWORD),
                        ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', W.DWORD),
                        ('cntThreads', W.DWORD), ('th32ParentProcessID', W.DWORD),
                        ('pcPriClassBase', W.LONG), ('dwFlags', W.DWORD), ('szExeFile', W.WCHAR * 260)]
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
        kernel.CreateToolhelp32Snapshot.restype = W.HANDLE
        kernel.Process32FirstW.argtypes = [W.HANDLE, ctypes.POINTER(Entry)]
        kernel.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(Entry)]
        kernel.CloseHandle.argtypes = [W.HANDLE]
        handle = kernel.CreateToolhelp32Snapshot(2, 0)
        if handle == ctypes.c_void_p(-1).value:
            raise ProfileError(_text('Cannot verify that SC2 has exited; hotkeys were not switched.', '无法确认星际2是否已退出；未切换快捷键配置。'))
        found = []
        try:
            entry = Entry(); entry.dwSize = ctypes.sizeof(entry)
            valid = kernel.Process32FirstW(handle, ctypes.byref(entry))
            if not valid:
                raise ProfileError(_text('Cannot read the process list; hotkeys were not switched.', '无法读取进程列表；未切换快捷键配置。'))
            while valid:
                if entry.szExeFile.casefold() in {'sc2_x64.exe', 'sc2.exe', 'sc2_x64', 'sc2'}:
                    found.append(int(entry.th32ProcessID))
                valid = kernel.Process32NextW(handle, ctypes.byref(entry))
        finally:
            kernel.CloseHandle(handle)
        return found
    proc = Path('/proc')
    if proc.is_dir():
        found = []
        for p in proc.iterdir():
            if p.name.isdigit():
                try:
                    if (p / 'comm').read_text().strip().casefold() in {'sc2', 'sc2_x64'}:
                        found.append(int(p.name))
                except (OSError, UnicodeError):
                    continue
        return found
    raise ProfileError(_text('SC2 process detection is not supported on this platform.', '此平台无法安全确认星际2进程状态；请显式提供进程检测适配器。'))


def default_userdata():
    raw = os.environ.get('SLAY_SC2_USERDATA', '').strip()
    if raw:
        return Path(raw).expanduser().resolve()
    if sys.platform == 'win32':
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) != 0:
            raise ProfileError(_text('Cannot locate Documents; configure SLAY_SC2_USERDATA.', '无法定位Windows文档目录；请配置SLAY_SC2_USERDATA。'))
        return Path(buffer.value) / 'StarCraft II'
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/Blizzard/StarCraft II'
    return Path.home() / 'Documents/StarCraft II'


def default_store():
    raw = os.environ.get('SLAY_HOTKEY_STORE', '').strip()
    if raw:
        return Path(raw).expanduser().resolve()
    # Deliberately outside the versioned portable/runtime directory.
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share')))
    return base / 'Archipelago/SlayTheStarCraft/Hotkeys'


class _Lease:
    def __init__(self, path):
        self.stream = None
        path = Path(path)
        operation = _text('open', '打开')
        try:
            self.stream = path.open('a+b')
            self.stream.seek(0)
            operation = 'lock'
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Windows byte-range locks also block reads by a second process.
            # Acquire first (locking past EOF is supported), then seed the byte.
            operation = _text('initialize', '初始化')
            if not self.stream.read(1):
                self.stream.write(b'0'); self.stream.flush()
            self.stream.seek(0)
        except OSError as exc:
            if self.stream is not None:
                try:
                    self.stream.close()
                except OSError:
                    pass
                self.stream = None
            winerror = getattr(exc, 'winerror', None)
            busy = winerror in (32, 33) or winerror is None and exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK)
            if operation == 'lock' and busy:
                raise ProfileBusyError(_text(
                    f'Another process holds the hotkey lock: {path} (errno={exc.errno}, winerror={winerror}). Close the other AP client and retry.',
                    f'快捷键锁正被其他进程占用：{path}（errno={exc.errno}，winerror={winerror}）。请关闭其他群岛客户端后重试。')) from exc
            raise _access_error(operation, path, exc) from exc

    def close(self):
        if self.stream is not None:
            self.stream.close(); self.stream = None


class ProfileSession:
    def __init__(self, userdata=None, store=None, process_probe=None):
        self.userdata = Path(userdata or default_userdata()).expanduser().resolve()
        self.store = Path(store or default_store()).expanduser().resolve()
        self.probe = process_probe or running_sc2_pids
        self.lease = None
        self.store_lease = None
        self.pending = self.store / 'pending.json'
        self.canonical = self.store / 'profile.SC2Hotkeys'

    def _idle(self):
        if self.probe():
            raise RecoveryDeferred(_text('SC2 is still running. Hotkeys were not switched or collected. Exit SC2 completely and retry.', '星际2仍在运行：快捷键未切换、未采集。请完全退出游戏后重试。'))

    def _save(self, journal):
        _json(self.store / journal['journal_relative'], journal)

    def _variables(self):
        result = [self.userdata / 'Variables.txt']
        accounts = self.userdata / 'Accounts'
        if accounts.is_dir():
            result.extend(p / 'Variables.txt' for p in sorted(accounts.iterdir())
                          if p.is_dir() and (p / 'Variables.txt').is_file())
        return [p for p in result if p.is_file()]

    def _seed(self, variables):
        # Existing SlayStarCraft profiles are sources only; never replace them.
        folders = [self.userdata / 'Hotkeys'] + [p.parent / 'Hotkeys' for p in variables if p.parent != self.userdata]
        names = {_selected(p.read_bytes()) for p in variables}
        tiers = [[p / 'SlayStarCraft.SC2Hotkeys' for p in folders],
                 [folder / (name + '.SC2Hotkeys') for folder in folders for name in names
                  if name and '/' not in name and '\\' not in name]]
        rejected = []
        for tier in tiers:
            # Newest first, exactly as before, but a damaged or foreign file is
            # never migrated or staged: keep looking for another native source.
            for source in sorted((p for p in tier if p.is_file()),
                                 key=lambda p: (p.stat().st_mtime_ns, str(p)), reverse=True):
                data = _read(source)
                valid, reason = _validate_profile(data)
                if valid:
                    return data, str(source)
                rejected.append(str(source) + ' (' + reason + ')')
        if rejected:
            LOG.warning('Ignoring native hotkey file(s) that cannot seed the local AP profile: %s', '; '.join(rejected))
        names -= {''}
        if names - {'0_Default'}:
            detail = _text(' Unusable native file(s): ', ' 不可用的原生文件：') + '; '.join(rejected) if rejected else ''
            raise ProfileError(_text('This native hotkey layout has no custom file to migrate. Save it as SlayStarCraft first, or provide the local AP profile.SC2Hotkeys.', '当前使用非标准原生快捷键方案且没有可迁移的自定义文件；请先将该方案另存为SlayStarCraft，或提供群岛本地profile.SC2Hotkeys。') + detail)
        return TEMPLATE_PROFILE, 'native 0_Default inheritance'

    def _choose_seed(self, variables):
        """Return (seed bytes, journal migration source, problem). Reads only.

        A local AP profile that is damaged or foreign, or a native layout that
        cannot be migrated, is reported as a problem instead of being replaced:
        the caller decides whether the launch may continue without hotkeys.
        """
        if self.canonical.is_file():
            seed, migration, origin = _read(self.canonical), 'existing local AP profile', str(self.canonical)
        else:
            try:
                seed, migration = self._seed(variables)
            except ProfileError as error:
                return None, '', str(error)
            origin = migration
        valid, reason = _validate_profile(seed)
        if not valid:
            return None, '', origin + ': ' + reason
        return seed, migration, None

    def _release(self):
        if self.lease is not None:
            self.lease.close(); self.lease = None
        if self.store_lease is not None:
            self.store_lease.close(); self.store_lease = None

    def begin(self, allow_uninitialized=False):
        self._idle()
        _check_integrity()
        if not self.userdata.is_dir() or not (self.userdata / 'Variables.txt').is_file():
            if allow_uninitialized and not self.pending.is_file():
                # A fresh SC2 installation creates these files on its first run.
                # Do not create/modify normal SC2 settings just to stage AP keys.
                LOG.warning('SC2 user settings are not initialized at %s; first launch will use SC2 native hotkeys. '
                            'No user profile or selector was changed.', self.userdata)
                return None
            raise ProfileError(_text('SC2 user Variables.txt was not found; configure SLAY_SC2_USERDATA.', '未找到星际2用户Variables.txt；请配置SLAY_SC2_USERDATA为实际用户数据目录。'))
        _check_writable(self.store)
        self.store_lease = _Lease(self.store / '.transaction.lock')
        try:
            self.lease = _Lease(self.userdata / '.ArchipelagoSlayHotkeys.lock')
            self._idle()
            pending_failed = False
            if self.pending.is_file():
                try:
                    self._recover()
                except RecoveryDeferred:
                    raise
                except Exception as error:
                    pending_failed = True
                    LOG.warning('Pending hotkey recovery failed (%s); using template hotkey profile.', error)
                    try:
                        self.pending.unlink()
                    except OSError:
                        pass
            variables = self._variables()
            folders = [self.userdata / 'Hotkeys'] + [p.parent / 'Hotkeys' for p in variables if p.parent != self.userdata]
            if any(not p.resolve().is_relative_to(self.userdata) for p in folders):
                raise ProfileError(_text('The Hotkeys folder resolves outside the configured SC2 user directory; hotkeys were not switched.', 'Hotkeys目录链接到了用户目录之外；未切换配置。请配置实际SLAY_SC2_USERDATA。'))
            for folder in folders:
                _check_writable(folder)
            self.store.mkdir(parents=True, exist_ok=True)
            identity_path = self.store / 'identity.json'
            config = json.loads(identity_path.read_text('utf-8')) if identity_path.is_file() else {}
            if not isinstance(config, dict):
                raise ProfileError(_text('The AP hotkey identity is invalid.', '群岛快捷键方案记录无效。'))
            stored_name = config.get('profile_name')
            if stored_name is not None and (not isinstance(stored_name, str)
                    or not re.fullmatch(r'[A-Za-z0-9_ -]{1,90}', stored_name)):
                raise ProfileError(_text('The AP hotkey profile name is invalid.', '群岛快捷键方案名无效。'))

            def scan_name(candidate):
                present = []
                invalid_any = False
                for folder in folders:
                    path = folder / (candidate + '.SC2Hotkeys')
                    if not path.exists():
                        continue
                    data = _read(path)
                    if data is None or not _validate_profile(data)[0]:
                        invalid_any = True
                    present.append((path, data))
                return present, invalid_any

            # A name recorded in identity belongs to us: keep reusing it even
            # though its file stays in the game directory. Unknown collisions
            # still get a fresh suffix so foreign files are never overwritten.
            if stored_name is not None:
                present, invalid = scan_name(stored_name)
                if not invalid:
                    name = stored_name
                else:
                    stored_name = None
            if stored_name is None:
                for suffix in range(100):
                    candidate = PROFILE_NAME if suffix == 0 else PROFILE_NAME + '_' + str(suffix)
                    present, invalid = scan_name(candidate)
                    if not present:
                        name = candidate
                        break
                else:
                    raise ProfileError(_text('No independent hotkey profile name is available without replacing an existing file.', '无法找到不覆盖现有文件的独立快捷键方案名。'))
                present = []
            existing_valid = [(path, data) for path, data in present if data is not None]

            if pending_failed:
                previous = _read(self.canonical)
                if previous is not None:
                    try:
                        _atomic(self.store / 'revisions' / (_hash(previous) + '.SC2Hotkeys'), previous)
                    except OSError:
                        LOG.warning('Could not back up the previous AP hotkey profile', exc_info=True)
                _atomic(self.canonical, TEMPLATE_PROFILE)
                seed, migration = TEMPLATE_PROFILE, 'template hotkey profile'
                problem = None
            elif existing_valid:
                # Persistent game-directory profile (possibly edited by a
                # third-party tool) wins over the local canonical copy.
                existing_valid.sort(key=lambda item: (item[0].stat().st_mtime_ns, str(item[0])), reverse=True)
                candidate = existing_valid[0][1]
                migration = 'existing game-dir profile'
                problem = None
                current = _read(self.canonical)
                canonical_valid = current is not None and _validate_profile(current)[0]
                if canonical_valid and candidate in (current, _inherit_burrow_keys(current)):
                    # The game file is just the normalized staging copy of the
                    # local canonical profile; keep the canonical bytes intact.
                    seed = current
                else:
                    seed = candidate
                    if current != seed:
                        if current is not None:
                            suffix = '.SC2Hotkeys' if canonical_valid else '.invalid.SC2Hotkeys'
                            try:
                                _atomic(self.store / 'revisions' / (_hash(current) + suffix), current)
                            except OSError:
                                LOG.warning('Could not back up the previous AP hotkey profile', exc_info=True)
                        _atomic(self.canonical, seed)
            else:
                seed, migration, problem = self._choose_seed(variables)
            if problem is not None:
                if not allow_uninitialized:
                    raise ProfileError(_text(
                        f'The local AP hotkey file is unusable ({problem}); user settings were not switched.',
                        f'群岛本地快捷键文件不可用（{problem}）；未切换用户配置。'))
                # Keep the normal staging/collection lifecycle even after repair.
                damaged = _read(self.canonical)
                if damaged is not None:
                    if _validate_profile(damaged)[0]:
                        raise ProfileError('Hotkey profile changed during recovery')
                    backup = self.store / 'revisions' / (_hash(damaged) + '.invalid.SC2Hotkeys')
                    _atomic(backup, damaged)
                    if _read(backup) != damaged:
                        raise ProfileError('Hotkey backup verification failed')
                try:
                    seed, migration = self._seed(variables)
                except ProfileError:
                    seed, migration = TEMPLATE_PROFILE, 'native 0_Default inheritance'
                if _read(self.canonical) != damaged:
                    raise ProfileError('Hotkey profile changed during recovery')
                _atomic(self.canonical, seed)
                LOG.warning('Rebuilt editable AP hotkey profile from %s (%s)', migration, problem)
            if not self.canonical.exists():
                _atomic(self.canonical, seed)
            _json(identity_path, {'version': 1, 'profile_name': name})
            ident = time.strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:10]
            relative = 'sessions/' + ident + '/journal.json'
            journal = {'version': 1, 'id': ident, 'journal_relative': relative, 'userdata': str(self.userdata),
                       'profile_name': name, 'phase': 'prepared', 'migration_source': migration,
                       'canonical_before': _hash(seed), 'profiles': [], 'variables': [], 'events': []}
            for i, p in enumerate(variables):
                original = p.read_bytes()
                backup = 'sessions/' + ident + '/variables-' + str(i) + '.bin'
                _atomic(self.store / backup, original)
                journal['variables'].append({'path': str(p), 'backup_relative': backup,
                                              'before_sha256': _hash(original), 'applied': False})
            # canonical_before tracks the untouched local file. SC2 edits are
            # detected against the bytes actually staged in each account.
            seed = _inherit_burrow_keys(seed)
            for folder in folders:
                path = folder / (name + '.SC2Hotkeys')
                existing = _read(path)
                if existing is not None:
                    if not _validate_profile(existing)[0]:
                        raise ProfileError(_text('A hotkey profile changed during preparation.', '准备期间快捷键方案发生变化。'))
                    journal['profiles'].append({'path': str(path), 'staged_sha256': _hash(existing),
                                                'created': False, 'trusted': True})
                else:
                    journal['profiles'].append({'path': str(path), 'staged_sha256': _hash(seed),
                                                'created': False, 'trusted': True})
            self._save(journal)
            _json(self.pending, {'journal_relative': relative, 'userdata': str(self.userdata)})
            for item in journal['profiles']:
                self._idle()
                p = Path(item['path']); p.parent.mkdir(parents=True, exist_ok=True)
                if p.exists():
                    continue
                with p.open('xb') as stream:
                    stream.write(seed); stream.flush(); os.fsync(stream.fileno())
                item['created'] = True; self._save(journal)
            for item in journal['variables']:
                self._idle()
                p = Path(item['path']); current = p.read_bytes()
                if _hash(current) != item['before_sha256']:
                    raise ProfileError(_text('User settings changed during preparation; switching stopped and the edits were preserved.', '准备期间用户配置发生变化；已停止切换并保留修改。'))
                _atomic(p, _select(current, name))
                item['applied'] = True; self._save(journal)
            journal['phase'] = 'active'; self._save(journal)
            LOG.info('AP hotkey profile staged: %s; local storage: %s', name, self.store)
            return self
        except BaseException:
            try:
                if self.lease is not None and self.pending.is_file() and not self.probe():
                    self.finish()
            finally:
                self._release()
            raise

    def _recover(self):
        self._idle()
        pointer = json.loads(self.pending.read_text('utf-8'))
        if Path(pointer['userdata']).resolve() != self.userdata:
            raise ProfileError(_text('A recovery journal belongs to another SC2 user directory; restore with its original SLAY_SC2_USERDATA.', '尚有另一SC2用户目录的恢复日记；请使用原SLAY_SC2_USERDATA恢复。'))
        journal_path = (self.store / pointer['journal_relative']).resolve()
        if not journal_path.is_relative_to(self.store / 'sessions'):
            raise ProfileError(_text('The hotkey recovery journal path is invalid.', '快捷键恢复日记路径无效。'))
        journal = json.loads(journal_path.read_text('utf-8'))
        for item in journal['profiles']:
            target = Path(item['path']).resolve()
            if not target.is_relative_to(self.userdata) or target.name != journal['profile_name'] + '.SC2Hotkeys':
                raise ProfileError(_text('A private profile target in the recovery journal is invalid.', '恢复日记的独立profile目标路径无效。'))
        for item in journal['variables']:
            target = Path(item['path']).resolve()
            if not target.is_relative_to(self.userdata) or target.name != 'Variables.txt':
                raise ProfileError(_text('A Variables target in the recovery journal is invalid.', '恢复日记的Variables目标路径无效。'))
        # Capture which profile SC2 actually selected so its edits can be
        # collected. The selector itself is never restored afterwards.
        selected = {x['path']: x for x in journal.get('selected_profiles', [])}
        if not journal.get('selection_captured'):
            for item in journal['variables']:
                variable = Path(item['path'])
                name = _selected(_read(variable))
                if not name or name in {'.', '..'} or '/' in name or '\\' in name:
                    continue
                profile = variable.parent / 'Hotkeys' / (name + '.SC2Hotkeys')
                if not profile.is_file():
                    profile = self.userdata / 'Hotkeys' / (name + '.SC2Hotkeys')
                if profile.is_file() and profile.resolve().is_relative_to(self.userdata):
                    selected[str(profile)] = {'path': str(profile), 'profile_name': name,
                                              'explicit_selection': name != journal['profile_name']}
            journal['selected_profiles'] = list(selected.values())
            journal['selection_captured'] = True
            self._save(journal)
        snapshots = {}; changed = {}; explicitly_selected = {}; invalid = []
        candidates = {x['path']: dict(x, owned=True) for x in journal['profiles']}
        for path, item in selected.items():
            if not Path(path).resolve().is_relative_to(self.userdata) or Path(path).suffix.casefold() != '.sc2hotkeys':
                raise ProfileError(_text('A selected profile path in the recovery journal is invalid.', '恢复日记的实际选中方案路径无效。'))
            candidates.setdefault(path, dict(item, owned=False))
            candidates[path]['explicit_selection'] = item['explicit_selection']
        for item in candidates.values():
            p = Path(item['path']); data = _read(p)
            if data is None:
                continue
            digest = _hash(data)
            valid, reason = _validate_profile(data)
            revision = self.store / 'revisions' / (digest + ('.SC2Hotkeys' if valid else '.invalid.SC2Hotkeys'))
            _atomic(revision, data)  # Hash-named, deduplicated recovery copies.
            if not valid:
                invalid.append(str(p))
                journal['events'].append({'profile': str(p), 'status': 'invalid_profile_preserved', 'reason': reason})
                continue  # Do not promote or delete a malformed native file.
            if item.get('owned'):
                if item.get('trusted') is not True and not item['created'] and digest != item['staged_sha256']:
                    journal['events'].append({'profile': str(p), 'status': 'unacknowledged_external_file_preserved'})
                    continue
                snapshots[str(p)] = digest
                if digest != item['staged_sha256']:
                    changed[digest] = data
            if item.get('explicit_selection'):
                explicitly_selected[digest] = data
        promote = explicitly_selected if explicitly_selected else changed
        canonical_now = _read(self.canonical)
        if not _validate_profile(canonical_now)[0]:
            journal['events'].append({'status': 'invalid_canonical_preserved_recovery_revisions_saved'})
        # A selected malformed file must not fall back to a different file and
        # silently replace a known-good local profile.
        selected_invalid = any(x['path'] in invalid for x in selected.values())
        if len(promote) == 1 and not selected_invalid:
            digest, data = next(iter(promote.items()))
            current = _read(self.canonical)
            if current is not None and _validate_profile(current)[0] and _hash(current) in {journal['canonical_before'], digest}:
                _atomic(self.canonical, data)
                journal['events'].append({'status': 'edited_AP_profile_collected', 'sha256': digest})
            else:
                journal['events'].append({'status': 'local_AP_edit_preserved; native_edit_saved_as_revision'})
        elif len(promote) > 1:
            journal['events'].append({'status': 'divergent_native_edits_preserved_as_revisions', 'count': len(promote)})
        journal['phase'] = 'collected'; self._save(journal)
        # Persistent mode: profile files and Variables.txt selectors are never
        # restored or deleted. Third-party edits therefore remain in the game.
        for item in journal['variables']:
            journal['events'].append({'variables': item['path'], 'status': 'selector_preserved'})
        for item in journal['profiles']:
            journal['events'].append({'profile': item['path'], 'status': 'profile_preserved'})
        journal['phase'] = 'complete'; self._save(journal)
        self.pending.unlink()
        review = [event for event in journal['events'] if event.get('status', '').startswith(
            ('local_AP_edit_preserved', 'divergent_native_edits', 'concurrent_edit_preserved', 'unacknowledged_external', 'invalid_'))]
        return {'profile_name': journal['profile_name'], 'local_store': str(self.store),
                'collected_edits': len(set(changed) | set(explicitly_selected)), 'events': journal['events'],
                'requires_review': bool(review)}

    def finish(self):
        try:
            self._idle()
            result = self._recover() if self.pending.is_file() else {'status': 'already_kept'}
            if result.get('profile_name'):
                self._consolidate_game_profile(result['profile_name'])
            return result
        except Exception:
            # Keep the journal and game-directory files untouched for retry.
            LOG.exception('Hotkey profile collection deferred; journal retained')
            raise
        finally:
            self._release()

    def _consolidate_game_profile(self, name):
        """Keep one editable profile in the offline root; account copies are temporary."""
        if (not name or self.probe()
                or not re.fullmatch(r'[A-Za-z0-9_ -]{1,90}', name)):
            return
        folders = [self.userdata / 'Hotkeys'] + [
            p.parent / 'Hotkeys' for p in self._variables() if p.parent != self.userdata]
        folders = [f for f in folders if f.resolve().is_relative_to(self.userdata)]
        seed = _read(self.canonical)
        if seed is None or not _validate_profile(seed)[0]:
            candidates = []
            for folder in folders:
                path = folder / (name + '.SC2Hotkeys')
                data = _read(path)
                if data is not None and _validate_profile(data)[0]:
                    candidates.append((path.stat().st_mtime_ns, str(path), data))
            if not candidates:
                return
            seed = max(candidates)[2]
            _atomic(self.canonical, seed)
        root = self.userdata / 'Hotkeys' / (name + '.SC2Hotkeys')
        staged = _inherit_burrow_keys(seed)
        current = _read(root)
        if current != staged:
            if current is not None:
                _atomic(self.store / 'revisions' / (_hash(current) + '.SC2Hotkeys'), current)
            _atomic(root, staged)
        for folder in folders:
            target = folder / (name + '.SC2Hotkeys')
            if target.resolve() == root.resolve():
                continue
            current = _read(target)
            if current is None:
                continue
            suffix = '.SC2Hotkeys' if _validate_profile(current)[0] else '.invalid.SC2Hotkeys'
            _atomic(self.store / 'revisions' / (_hash(current) + suffix), current)
            target.unlink()


def prepare_for_launch():
    """Best-effort staging: a hotkey problem must never block a mission launch.

    Every validation, access or timing failure is logged as a warning and
    reported as ``None`` — no private profile was staged, nothing in the
    user's SC2 settings was changed, and the launch continues with SC2's
    own hotkeys.
    """
    try:
        return ProfileSession().begin(allow_uninitialized=True)
    except Exception as error:
        # Includes ProfileError/OSError and malformed-json ValueError/KeyError
        # from identity/pending/journal files: a broken hotkey bookkeeping
        # file must not block the mission either.
        LOG.warning('Hotkey profile preparation skipped (%s); user settings were not changed. '
                    'This launch uses SC2 native hotkeys.', error)
        return None


def prepare_on_launcher_start(userdata=None, store=None, process_probe=None):
    """Create or keep the editable AP profile when the launcher opens.

    The profile is written to the game directory immediately, before any
    mission is entered, and collected back into local storage without a
    pending journal. Failures stay non-blocking and leave SC2 settings alone.
    """
    try:
        session = ProfileSession(userdata, store, process_probe)
        started = session.begin(allow_uninitialized=True)
        if started is None:
            return None
        result = started.finish()
        LOG.info('AP hotkey profile ready at launcher start: %s',
                 result.get('profile_name') or result.get('status'))
        return result
    except Exception as error:
        LOG.warning('Hotkey profile creation at launcher start skipped (%s).', error)
        return None


def recover_pending(userdata=None, store=None, process_probe=None):
    session = ProfileSession(userdata, store, process_probe)
    session._idle()
    if not session.pending.is_file():
        return {'status': 'nothing_pending'}
    session.store_lease = _Lease(session.store / '.transaction.lock')
    try:
        session.lease = _Lease(session.userdata / '.ArchipelagoSlayHotkeys.lock')
        return session.finish()
    finally:
        if session.store_lease is not None:
            session.store_lease.close(); session.store_lease = None

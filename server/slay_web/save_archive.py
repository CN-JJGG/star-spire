"""Versioned, bounded archives for the current journey layout."""
from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import tempfile
import zipfile
import zlib
from pathlib import Path
from typing import BinaryIO

MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 256 * 1024 * 1024
MAX_ENTRIES = 2048
_CHUNK = 64 * 1024
_JSON_LIMIT = 8 * 1024 * 1024
_HEADER = "archive.json"
_FORMAT = "star-spire-save"
_REQUIRED = {"manifest.json", "run.json", "seed.zip"}
_MAIN_FILES = _REQUIRED | {"player.yaml", "slay_state.json", "server.apsave"}
_SLOT_FILES = {"slot.json", "manifest.json", "run.json", "slay_state.json", "server.apsave"}
_LOCK = ".journey.lock"
_WIN_DEVICES = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.IGNORECASE)


class SaveBusy(Exception):
    """The runtime or another save operation is using this save."""


class SaveConflict(Exception):
    """The archive ID already exists in the destination."""


def validate_save_id(save_id: str) -> str:
    if (not isinstance(save_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", save_id)
            or _WIN_DEVICES.fullmatch(save_id)):
        raise ValueError("旅程编号无效。")
    return save_id


def _check(path: Path, *, directory: bool = False) -> os.stat_result:
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            or not directory and info.st_nlink != 1):
        raise ValueError("存档包含链接或非普通文件。")
    return info


def save_path(root: Path, save_id: str) -> Path:
    path = root / validate_save_id(save_id)
    with contextlib.suppress(FileNotFoundError):
        _check(root, directory=True)
        _check(path, directory=True)
    return path


@contextlib.contextmanager
def _lock(path: Path):
    with contextlib.suppress(FileNotFoundError):
        _check(path)
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise SaveBusy("旅程正在使用中，请关闭会话后重试。") from exc
        yield


@contextlib.contextmanager
def _save_lock(root: Path, save_id: str):
    path = save_path(root, save_id)
    _check(path, directory=True)
    with _lock(root / ".save-archive.lock"):
        _check(path, directory=True)
        _check(path / "manifest.json")
        with _lock(path / _LOCK):
            yield path


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("存档 JSON 包含重复字段。")
    return fields


def _json(source: BinaryIO) -> dict:
    try:
        raw = source.read(_JSON_LIMIT + 1)
        if len(raw) > _JSON_LIMIT:
            raise ValueError("存档 JSON 超过大小限制。")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("存档 JSON 无效。") from exc
    if not isinstance(value, dict):
        raise ValueError("存档 JSON 必须是对象。")
    return value


def _read_json(path: Path) -> dict:
    _check(path)
    with path.open("rb") as source:
        return _json(source)


def saved_avatar(manifest: dict) -> str | None:
    avatar = manifest.get("player_avatar")
    return avatar if isinstance(avatar, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", avatar) else None


def _row(save_id: str, manifest: dict, run: dict) -> dict:
    if (type(manifest.get("format_version")) is not int or manifest["format_version"] != 1
            or manifest.get("run_id") != save_id or run.get("run_id") != save_id
            or type(run.get("run_seed")) is not int or run["run_seed"] != manifest.get("run_seed")
            or not isinstance(run.get("player_name"), str) or run["player_name"] != manifest.get("player_name")
            or not isinstance(manifest.get("game_mode"), str)
            or not manifest["game_mode"] or not isinstance(manifest.get("save_name"), str)
            or not manifest["save_name"].strip()):
        raise ValueError("存档信息不完整、版本不支持或旅程编号不匹配。")
    row = {"id": save_id, "name": manifest["save_name"], "mode": manifest["game_mode"]}
    for output, key in (("player", "player_name"), ("seed", "run_seed"),
                        ("lastPlayed", "last_played_utc"), ("created", "created_utc"),
                        ("commander", "commander_id")):
        item = manifest.get(key)
        if output == "commander" and not item:
            item = run.get(key)
        if item is not None and type(item) not in (str, int):
            raise ValueError("存档信息字段无效。")
        row[output] = "" if item is None else str(item)
    for item in row.values():
        item.encode("utf-8")
    row["avatar"] = saved_avatar(manifest)
    return row


def _current_row(path: Path, manifest: dict) -> dict:
    _check(path / "seed.zip")
    return _row(path.name, manifest, _read_json(path / "run.json"))


def rename(root: Path, save_id: str, name: str) -> dict:
    if not isinstance(name, str):
        raise ValueError("旅程名称必须是文本。")
    name = name.strip()
    if not 1 <= len(name) <= 100 or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF for c in name):
        raise ValueError("旅程名称须为 1–100 个字符，不能包含控制字符。")
    with _save_lock(root, save_id) as path:
        manifest_path = path / "manifest.json"
        manifest = _read_json(manifest_path)
        row = _current_row(path, manifest)
        manifest["save_name"] = row["name"] = name
        data = json.dumps(manifest, indent=2).encode("utf-8") + b"\n"
        with tempfile.NamedTemporaryFile(dir=path, prefix=".manifest-", suffix=".tmp", delete=False) as handle:
            temp = Path(handle.name)
            try:
                handle.write(data)
                handle.close()
                temp.replace(manifest_path)
            finally:
                temp.unlink(missing_ok=True)
        return row


def delete(root: Path, save_id: str) -> None:
    path = save_path(root, save_id)
    _check(path, directory=True)
    with _lock(root / ".save-archive.lock"):
        _check(path, directory=True)
        tomb = root / (".deleted-" + os.urandom(12).hex())
        lock_path = path / _LOCK
        with _lock(lock_path):
            _current_row(path, _read_json(path / "manifest.json"))
            # On POSIX a runtime that already opened the old lock inode still holds it after rename.
            if os.name != "nt":
                path.rename(tomb)
        if os.name == "nt":
            # The runtime's open handle denies a directory move if it wins after our lock closes.
            try:
                path.rename(tomb)
            except PermissionError as exc:
                if getattr(exc, "winerror", None) in (5, 32, 33):
                    raise SaveBusy("旅程目录正被占用，未删除。") from exc
                raise
        # Never remove a file on which this operation still holds an open lock handle.
        shutil.rmtree(tomb)


def _temporary(name: str) -> bool:
    lower = name.lower()
    return (lower in {_LOCK, ".restore-journey", "_generated"}
            or lower.startswith((".pending-", ".restore-", ".apsave-")) or lower.endswith((".tmp", ".restore-tmp", ".slaytmp")))


def _members(path: Path) -> dict[str, Path]:
    members = {}
    for child in path.iterdir():
        if _temporary(child.name):
            continue
        if child.name in _MAIN_FILES:
            _check(child)
            members[child.name] = child
        elif child.name == "checkpoints":
            _check(child, directory=True)
            for slot in child.iterdir():
                if _temporary(slot.name):
                    continue
                if not re.fullmatch(r"[0-9a-f]{32}", slot.name):
                    raise ValueError("存档包含无效的分存档目录。")
                _check(slot, directory=True)
                for file in slot.iterdir():
                    if _temporary(file.name):
                        continue
                    _check(file)
                    members[f"checkpoints/{slot.name}/{file.name}"] = file
                    if len(members) >= MAX_ENTRIES:
                        raise ValueError("存档文件数量超出限制。")
        else:
            # Generation diagnostics are not required to run or restore a journey.
            _check(child)
    return members


def _portable_parts(name: str) -> list[str]:
    parts = name.split("/")
    # The live format uses ASCII filenames; a narrow alphabet also excludes Windows aliases and ADS.
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", part) or part.endswith(".")
           or _WIN_DEVICES.fullmatch(part.split(".", 1)[0]) for part in parts):
        raise ValueError("存档包含无效的文件路径。")
    return parts


def _validate_names(names) -> dict[str, set[str]]:
    roots = set()
    slots: dict[str, set[str]] = {}
    for name in names:
        parts = _portable_parts(name)
        if len(parts) == 1 and name in _MAIN_FILES:
            roots.add(name)
        elif (len(parts) == 3 and parts[0] == "checkpoints"
              and re.fullmatch(r"[0-9a-f]{32}", parts[1]) and parts[2] in _SLOT_FILES):
            slots.setdefault(parts[1], set()).add(parts[2])
        else:
            raise ValueError("存档包含不支持的文件路径。")
    if not _REQUIRED <= roots or any(files != _SLOT_FILES for files in slots.values()):
        raise ValueError("存档缺少必需文件。")
    return slots


class _Budget:
    def __init__(self, remaining: int):
        self.remaining = remaining

    def use(self, count: int) -> None:
        self.remaining -= count
        if self.remaining < 0:
            raise ValueError("存档解包大小超出限制。")


def _copy(source: BinaryIO, dest: BinaryIO, budget: _Budget) -> None:
    while raw := source.read(min(_CHUNK, budget.remaining + 1)):
        budget.use(len(raw))
        dest.write(raw)


def _zip_entries(source: BinaryIO):
    # Bound the central directory before ZipFile allocates one Python object per entry.
    size = source.seek(0, os.SEEK_END)
    if size < 22 or size > MAX_UPLOAD_BYTES:
        raise ValueError("ZIP 文件大小无效或超过限制。")
    source.seek(max(0, size - 22 - 65535))
    end = source.read()
    marker = end.rfind(b"PK\x05\x06")
    if marker < 0 or len(end) - marker < 22:
        raise ValueError("存档不是有效的 ZIP 文件。")
    disk, central_disk, on_disk, count, central_size, offset, comment_size = struct.unpack_from("<4H2IH", end, marker + 4)
    if (disk or central_disk or on_disk != count or not 1 <= count <= MAX_ENTRIES
            or central_size > 1024 * 1024 or offset + central_size != size - len(end) + marker
            or comment_size != len(end) - marker - 22):
        raise ValueError("ZIP 目录无效或超出限制。")
    return count


@contextlib.contextmanager
def _open_zip(source: BinaryIO):
    count = _zip_entries(source)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) != count or sum(info.file_size for info in entries) > MAX_UNPACKED_BYTES:
            raise ValueError("存档条目数或解包大小无效。")
        seen = set()
        for info in entries:
            _portable_parts(info.orig_filename)
            key = info.filename.lower()
            mode = stat.S_IFMT(info.external_attr >> 16)
            if (info.orig_filename != info.filename or key in seen or info.flag_bits & 1
                    or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or mode not in (0, stat.S_IFREG) or info.external_attr & 0x410):
                raise ValueError("ZIP 包含重复、加密、链接或特殊条目。")
            seen.add(key)
        yield archive


def _verify_zlib(source: BinaryIO, budget: _Budget) -> None:
    # Check AP payload bounds without interpreting the serialized Python objects.
    stream = zlib.decompressobj()
    while raw := source.read(_CHUNK):
        while raw:
            data = stream.decompress(raw, min(_CHUNK, budget.remaining + 1))
            budget.use(len(data))
            if stream.unused_data:
                raise ValueError("AP 数据末尾包含多余内容。")
            raw = stream.unconsumed_tail
    if not stream.eof:
        raise ValueError("AP 数据不完整。")


def _verify_payload(path: Path, names, slots, budget: _Budget) -> dict:
    manifest = _read_json(path / "manifest.json")
    run = _read_json(path / "run.json")
    row = _row(path.name, manifest, run)
    with (path / "seed.zip").open("rb") as source, _open_zip(source) as seed:
        members = seed.infolist()
        world = [info for info in members if info.filename.endswith(".archipelago")]
        if len(world) != 1 or any("/" in info.filename for info in members):
            raise ValueError("种子 ZIP 内容无效。")
        budget.use(sum(info.file_size for info in members))
        for info in members:
            with seed.open(info) as item:
                if info is world[0]:
                    if item.read(1) != b"\x03":
                        raise ValueError("种子数据版本不支持。")
                    _verify_zlib(item, budget)
                else:
                    while item.read(_CHUNK):
                        pass
    for name in names:
        if name.endswith(".apsave"):
            with (path / name).open("rb") as source:
                _verify_zlib(source, budget)
        if name.endswith("/slay_state.json") or name == "slay_state.json":
            _read_json(path / name)
    for slot_id in slots:
        folder = path / "checkpoints" / slot_id
        meta = _read_json(folder / "slot.json")
        hashes = meta.get("files")
        if (meta.get("run") != path.name or meta.get("id") != slot_id
                or not isinstance(hashes, dict) or set(hashes) != _SLOT_FILES - {"slot.json"}):
            raise ValueError("分存档信息与旅程不匹配。")
        slot_run = _read_json(folder / "run.json")
        _row(path.name, _read_json(folder / "manifest.json"), slot_run)
        if any(key not in run or slot_run.get(key) != run[key] for key in ("run_seed", "player_name")):
            raise ValueError("分存档与当前种子不匹配。")
        for name, digest in hashes.items():
            with (folder / name).open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                    raise ValueError("分存档完整性校验失败。")
    return row


def _no_replace(source: Path, target: Path) -> None:
    try:
        if os.name == "nt":
            source.rename(target)
        else:
            # POSIX rename could replace an empty directory being created by the generator.
            import ctypes
            import sys

            libc = ctypes.CDLL(None, use_errno=True)
            if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
                result = libc.renameat2(-100, os.fsencode(source), -100, os.fsencode(target), 1)
            elif sys.platform == "darwin":
                result = libc.renamex_np(os.fsencode(source), os.fsencode(target), 4)
            else:
                raise OSError(errno.ENOTSUP, "此平台不支持无覆盖发布存档。")
            if result:
                code = ctypes.get_errno()
                raise OSError(code, os.strerror(code), target)
    except OSError as exc:
        if isinstance(exc, FileExistsError) or os.path.lexists(target):
            raise SaveConflict("同一编号的旅程已存在，未覆盖。") from exc
        raise


@contextlib.contextmanager
def _upload(source: BinaryIO):
    try:
        at_start = source.tell() == 0 and source.seekable()
    except (AttributeError, OSError):
        at_start = False
    if at_start:
        yield source
    else:
        with tempfile.TemporaryFile() as upload:
            _copy(source, upload, _Budget(MAX_UPLOAD_BYTES))
            yield upload


def import_save(root: Path, source: BinaryIO) -> dict:
    try:
        with _upload(source) as upload:
            with _open_zip(upload) as archive:
                entries = {info.filename: info for info in archive.infolist()}
                header_info = entries.pop(_HEADER, None)
                slots = _validate_names(entries)
                if header_info is None or header_info.file_size > 1024:
                    raise ValueError("缺少有效的存档包标识。")
                with archive.open(header_info) as header_file:
                    header = _json(header_file)
                if (header.get("format") != _FORMAT or type(header.get("version")) is not int
                        or header["version"] != 1):
                    raise ValueError("存档包版本不支持。")
                save_id = validate_save_id(header.get("id"))
                root.mkdir(parents=True, exist_ok=True)
                _check(root, directory=True)
                with tempfile.TemporaryDirectory(dir=root, prefix=".import-") as working:
                    path = Path(working) / save_id
                    path.mkdir()
                    budget = _Budget(MAX_UNPACKED_BYTES - header_info.file_size)
                    for name, info in entries.items():
                        target = path / name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(info) as item, target.open("xb") as dest:
                            _copy(item, dest, budget)
                    row = _verify_payload(path, entries, slots, budget)
                    with _lock(root / ".save-archive.lock"):
                        if any(child.name.lower() == save_id.lower() for child in root.iterdir()):
                            raise SaveConflict("同一编号的旅程已存在，未覆盖。")
                        _no_replace(path, root / save_id)
                    return row
    except (zipfile.BadZipFile, zlib.error, UnicodeError, EOFError, struct.error, NotImplementedError) as exc:
        raise ValueError("存档 ZIP 或 AP 数据损坏。") from exc


def export_save(root: Path, save_id: str) -> BinaryIO:
    stream = tempfile.TemporaryFile()
    try:
        with _save_lock(root, save_id) as path:
            if os.path.lexists(path / ".restore-journey"):
                raise SaveBusy("旅程上次恢复尚未完成，请打开旅程完成恢复后重试。")
            members = _members(path)
            slots = _validate_names(members)
            header = json.dumps({"format": _FORMAT, "version": 1, "id": save_id})
            budget = _Budget(MAX_UNPACKED_BYTES - len(header))
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, allowZip64=False) as archive:
                archive.writestr(_HEADER, header)
                for name, file in sorted(members.items()):
                    with file.open("rb") as source, archive.open(name, "w") as dest:
                        _copy(source, dest, budget)
                    if stream.tell() > MAX_UPLOAD_BYTES:
                        raise ValueError("导出的存档包超过大小限制。")
            _zip_entries(stream)
            _verify_payload(path, members, slots, budget)
        stream.seek(0)
        return stream
    except (zipfile.BadZipFile, zlib.error, UnicodeError, EOFError, struct.error, NotImplementedError) as exc:
        stream.close()
        raise ValueError("存档 ZIP 或 AP 数据损坏。") from exc
    except BaseException:
        stream.close()
        raise

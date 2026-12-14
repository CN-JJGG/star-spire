"""Localize race-swap conversations in the derived SC2 map only."""
import ctypes as C
from functools import lru_cache
import hashlib
import json
import logging
from pathlib import Path
import struct
import subprocess
import sys

TABLE = Path(__file__).with_name("slay_campaign_zh.json")
DLL = TABLE.parent / "slay_native/CascLib.dll"
TEXT = "zhCN.SC2Data/LocalizedData/ConversationStrings.txt"
# Keep only the line used by the map, cutting at a quiet Vorbis page boundary.
CUTS = {
    "zsm_evolutionmaster_evolutionmaster_213_accurate.ogg": (0, 1.226),
    "artaniswarpprisms.ogg": (0, 2.791),
    "raynorsiegetanks.ogg": (3.682, None),
}


@lru_cache(maxsize=1)
def catalog():
    return json.loads(TABLE.read_text("utf8"))


def signature(source, records):
    row = catalog().get(source.stem.lower())
    if not row:
        return
    build = source.parents[3] / ".build.info"
    version = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
    if TEXT in records:
        records[TEXT].extend(["dialogue-zh-1", version])
    for name in row.get("voices", {}):
        if name in records:
            records[name].extend(["voice-zh-2", version, build.stat().st_mtime_ns if build.exists() else 0,
                                  DLL.stat().st_size if DLL.exists() else 0])


def subtitles(data, entries):
    text = data.decode("utf-8-sig")
    result = []
    for line in text.splitlines(keepends=True):
        key, _, value = line.rstrip("\r\n").partition("=")
        if key in entries and value.strip() == entries[key][0].strip():
            line = key + "=" + entries[key][1] + line[len(key)+1+len(value):]
        result.append(line)
    return "".join(result).encode("utf-8-sig")


def excerpt(data, start, end):
    # Do not re-encode. Rebase sequence numbers and sample positions after trimming.
    pages = []
    i = 0
    while i < len(data):
        if data[i:i+4] != b"OggS":
            raise ValueError("invalid page")
        n = data[i+26]
        j = i + 27 + n
        j += sum(data[i+27:j])
        pages.append(bytearray(data[i:j]))
        i = j
    rate = struct.unpack_from("<I", data, data.index(b"\x01vorbis")+12)[0]
    def sample(page):
        return struct.unpack_from("<q", page, 6)[0]
    def boundary(t):
        i = min(range(2, len(pages)), key=lambda k: abs(sample(pages[k])/rate-t))
        if abs(sample(pages[i])/rate-t) > .005:
            raise ValueError("different recording")
        return i+1
    first = boundary(start) if start else 2
    last = boundary(end) if end else len(pages)
    base = sample(pages[first-1])
    # Drop the fragment of a packet begun on the preceding page.
    page = pages[first]
    if page[5] & 1:
        n = page[26]
        skip = next((k+1 for k, v in enumerate(page[27:27+n]) if v < 255), n)
        if skip == n:
            raise ValueError("no full packet")
        del page[27+n:27+n+sum(page[27:27+skip])]
        del page[27:27+skip]
        page[26] -= skip
        page[5] &= ~1
    if pages[last-1][26+pages[last-1][26]] == 255:
        raise ValueError("partial packet")
    keep = pages[:2] + pages[first:last]
    for no, page in enumerate(keep[2:], 2):
        if no == len(keep)-1:
            page[5] |= 4
        struct.pack_into("<q", page, 6, sample(page)-base)
        struct.pack_into("<II", page, 18, no, 0)
        crc = 0
        for b in page:
            crc ^= b << 24
            for _ in range(8):
                crc = ((crc << 1) ^ (0x04C11DB7 if crc & 0x80000000 else 0)) & 0xffffffff
        struct.pack_into("<I", page, 22, crc)
    return b"".join(keep)


def prepare(source, names, work):
    key = source.stem.lower()
    row = catalog().get(key, {})
    result = {}
    if TEXT in names and row:
        target = work / "campaign-zh.txt"
        target.write_bytes(subtitles((source / TEXT).read_bytes(), row["lines"]))
        result[TEXT] = target
    voices = sorted(set(names).intersection(row.get("voices", {})))
    if not voices:
        return result
    try:
        # Native CASC diagnostics and failures must not enter the launcher's protocol.
        subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, str(source.parents[3]), key, str(work)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=35, check=True)
    except (OSError, subprocess.SubprocessError):
        logging.getLogger("Starcraft2").warning("Chinese voice lookup failed for %s", key)
    for name in voices:
        f = work / Path(name).name
        if f.exists() and f.stat().st_size > 100:
            result[name] = f
        else:
            logging.getLogger("Starcraft2").warning("Using original map voice: %s", name)
    return result


def lookup(root, key, work):
    lib = C.WinDLL(str(DLL))
    ptr, word = C.c_void_p, C.c_uint32
    for name, args in {
        "CascOpenStorage": [C.c_char_p, word, C.POINTER(ptr)],
        "CascOpenFile": [ptr, C.c_char_p, word, word, C.POINTER(ptr)],
        "CascGetFileSize64": [ptr, C.POINTER(C.c_uint64)],
        "CascReadFile": [ptr, ptr, word, C.POINTER(word)],
        "CascCloseFile": [ptr], "CascCloseStorage": [ptr]
    }.items():
        getattr(lib, name).argtypes = args
    store = ptr()
    if not lib.CascOpenStorage(root.encode("mbcs"), 0xffffffff, C.byref(store)):
        raise OSError("No local SC2 data")
    try:
        for member, path in catalog()[key]["voices"].items():
            handle = ptr()
            if not lib.CascOpenFile(store, path.replace("/", "\\").encode("ascii"), 0xffffffff, 0x10, C.byref(handle)):
                continue
            try:
                size, count = C.c_uint64(), word()
                if not lib.CascGetFileSize64(handle, C.byref(size)) or not 0 < size.value < 16000000:
                    continue
                buf = C.create_string_buffer(size.value)
                if not lib.CascReadFile(handle, buf, size.value, C.byref(count)) or count.value != size.value:
                    continue
                data = buf.raw
                if data[:4] != b"OggS":
                    continue
                cut = CUTS.get(Path(member).name.lower())
                if cut:
                    data = excerpt(data, *cut)
                dest = Path(work) / Path(member).name
                tmp = dest.with_suffix(".part")
                tmp.write_bytes(data)
                tmp.replace(dest)
            except (ValueError, IndexError, struct.error):
                continue
            finally:
                lib.CascCloseFile(handle)
    finally:
        lib.CascCloseStorage(store)


if __name__ == "__main__":
    lookup(*sys.argv[1:])


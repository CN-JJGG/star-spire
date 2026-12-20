from pathlib import Path
import sys


def render(runtime, game, species):
    """Resolve diffuse maps from the player's installed game, in memory only."""
    import ctypes as C
    from io import BytesIO
    from PIL import Image
    if species not in ("zergling", "hydralisk", "roach"):
        raise ValueError("Unknown preview")
    lib = C.WinDLL(str(runtime / "Archipelago/slay_native/CascLib.dll"))
    ptr, word = C.c_void_p, C.c_uint32
    for name, args in {
        "CascOpenStorage": [C.c_char_p, word, C.POINTER(ptr)],
        "CascOpenFile": [ptr, C.c_char_p, word, word, C.POINTER(ptr)],
        "CascGetFileSize64": [ptr, C.POINTER(C.c_uint64)],
        "CascReadFile": [ptr, ptr, word, C.POINTER(word)],
        "CascCloseFile": [ptr], "CascCloseStorage": [ptr]
    }.items():
        getattr(lib, name).argtypes = args
    store, handle = ptr(), ptr()
    member = rf"mods\liberty.sc2mod\base.sc2assets\assets\textures\{species}_primal_collection_diff.dds"
    if not lib.CascOpenStorage(str(game).encode("mbcs"), 0xffffffff, C.byref(store)):
        raise OSError("SC2 data unavailable")
    try:
        if not lib.CascOpenFile(store, member.encode("ascii"), 0xffffffff, 0x10, C.byref(handle)):
            raise OSError("Skin unavailable")
        try:
            size, count = C.c_uint64(), word()
            if not lib.CascGetFileSize64(handle, C.byref(size)) or not 128 < size.value < 8000000:
                raise OSError("Invalid DDS")
            buf = C.create_string_buffer(size.value)
            if not lib.CascReadFile(handle, buf, size.value, C.byref(count)) or count.value != size.value:
                raise OSError("Incomplete DDS")
        finally:
            lib.CascCloseFile(handle)
    finally:
        lib.CascCloseStorage(store)
    result = BytesIO()
    with Image.open(BytesIO(buf.raw)) as im:
        im.convert("RGB").save(result, "PNG", compress_level=1)
    return result.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(render(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]))

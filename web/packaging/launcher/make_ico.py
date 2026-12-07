"""把 dev/shots 里导出的图标帧合成 .ico：<=64 用 DIB（兼容老 shell 路径），>64 用 PNG。"""
import struct, sys, pathlib
def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]

def dib_entry(bmp_path, size):
    bmp = pathlib.Path(bmp_path).read_bytes()
    off = u32(bmp, 10)
    header = bytearray(bmp[14:off])
    # BITMAPINFOHEADER: 高度要写成 2*h（XOR + AND 两张位图）
    struct.pack_into("<i", header, 8, size * 2)
    xor = bmp[off:off + (size * size * 4)]
    mask_row = ((size + 31) // 32) * 4
    andmap = b"\x00" * (mask_row * size)
    return bytes(header) + xor + andmap

def main(frame_dir, out):
    d = pathlib.Path(frame_dir)
    png = {int(p.stem.split("-")[2]): p for p in d.glob("frame-*-*.png")}
    entries = []
    for size in sorted(png):
        if size <= 64:
            blob = dib_entry(d / f"dib-{size}.bmp", size)
        else:
            blob = png[size].read_bytes()
        entries.append((size, blob))
    off = 6 + 16 * len(entries); dirs = b""
    for size, blob in entries:
        dim = 0 if size >= 256 else size
        dirs += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), off); off += len(blob)
    pathlib.Path(out).write_bytes(struct.pack("<HHH", 0, 1, len(entries)) + dirs + b"".join(b for _s, b in entries))
    print("ICO_OK", [(s, len(b)) for s, b in entries], pathlib.Path(out).stat().st_size)
if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
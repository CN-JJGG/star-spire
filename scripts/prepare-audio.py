#!/usr/bin/env python3
"""音频预处理：把 IMA ADPCM 的 wav 转成 PCM s16le，供浏览器播放。

WPF 的 MediaPlayer 吃得下 ADPCM，Chromium/WebView2 吃不下（DEMUXER_ERROR_NO_SUPPORTED_STREAMS）。
转换放在这里一次性做掉，运行时就只剩普通 PCM，前端不作任何解码处理。

产物落在 apps/web/public/audio/（普通目录，不是 junction），因此不会往只读素材源里写东西。
需要 ffmpeg：PATH 里或环境变量 FFMPEG。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "apps" / "web" / "public"
OUT = PUBLIC / "audio"
SOURCES = [
    PUBLIC / "assets" / "sounds",
    PUBLIC / "theme" / "Audio",
    PUBLIC / "theme" / "Music",
]
FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg")


def convert(src: Path) -> str:
    dst = OUT / src.name
    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
        return "OK  "
    if src.suffix.lower() == ".mp3":
        shutil.copyfile(src, dst)
        return "COPY"
    # -c:a pcm_s16le 44.1k 立体声：与原版采样率无关，浏览器统一吃这个
    result = subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-i", str(src),
         "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2", str(dst)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return f"FAIL {result.stderr.strip()[:80]}"
    return "DONE"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not FFMPEG:
        print("MISS  找不到 ffmpeg（装一个或设 FFMPEG=...）")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    total = failed = 0
    for folder in SOURCES:
        if not folder.is_dir():
            print(f"MISS  {folder}（素材没同步）")
            failed += 1
            continue
        for src in sorted(folder.iterdir()):
            if src.suffix.lower() not in (".wav", ".mp3"):
                continue
            total += 1
            tag = convert(src)
            if tag.startswith("FAIL"):
                failed += 1
            print(f"{tag:<5} {src.name}")
    print(f"共 {total} 个，{failed} 个失败 → {OUT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

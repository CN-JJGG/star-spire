"""把真实会话的帧落盘成 fixtures —— 手写帧迟早会偏，真机跑一次才是准的。

用法：python web/scripts/dev.py --run <存档> --record _captures/2026-12-06
"""
from __future__ import annotations

import json
from pathlib import Path

from .paths import SNAPSHOTS


class Recorder:
    def __init__(self, folder: Path | None) -> None:
        self.folder = folder
        self.log = None
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            self.log = (folder / "frames.jsonl").open("w", encoding="utf-8")

    def write(self, frame: dict) -> None:
        if self.log is None:
            return
        self.log.write(json.dumps(frame, ensure_ascii=False) + "\n")
        self.log.flush()
        event = str(frame.get("event", ""))
        if event in SNAPSHOTS:
            (self.folder / f"{event}.json").write_text(  # type: ignore[union-attr]
                json.dumps(frame, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def close(self) -> None:
        if self.log:
            self.log.close()
            self.log = None

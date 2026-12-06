"""帧里的图标地址归一 —— 本机绝对路径 → 前端 Icon.tsx 能直接用的 /assets/…。"""
from pathlib import Path

from .paths import asset_relative, extra_relative


def asset_url(value) -> str:
    """贴图路径 → /assets/…；/ 与 http 开头原样透传，裸文件名落 /assets/icons/。

    真实现发的是本机绝对路径（item_visuals → local_item_icon，如 slay_assets/icons/x.png），
    Icon.tsx:12-13 只认「/」「http」或裸名，否则拼成 /assets/icons/D:\\… → 404。
    asset_relative 保留 events/、icons/、commanders/ 子目录（遗物图标不止 icons/）。
    不在 slay_assets 下的（题材扩张模块的 slay_stukov_heart/icons、slay_protoss_expansion/*/ui）
    交给 extra_relative → /assets/extra/<slug>/…；那几个目录由 server.RESOURCES 单独挂载。
    """
    text = str(value or "")
    if not text or text.startswith(("http://", "https://", "/")):
        return text
    extra = extra_relative(text)
    if extra:
        return extra
    path = asset_relative(text)
    if ":" in path:
        # shortcut: 只认 paths.EXTRA_ASSETS 那张表；没挂载的本机目录退回同名图标，别把盘符拼进 URL。
        path = "icons/" + Path(path).name
    return "/assets/" + (path if "/" in path else "icons/" + path)


def icons(frame):
    """递归换掉帧里所有 icon 字段；shop / inventory / facility 三帧共用这一处。"""
    if isinstance(frame, dict):
        return {key: asset_url(value) if key == "icon" else icons(value) for key, value in frame.items()}
    if isinstance(frame, list):
        return [icons(value) for value in frame]
    return frame

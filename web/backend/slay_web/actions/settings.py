"""启动器偏好：界面语言落盘到 Config/slay_language.json。

slay_zhcn 在 import 时把语言读成模块常量（slay_zhcn.py:20-25），别的模块还
按值抄过一份，所以换语言要等**下一个会话进程**（重启启动器）才完整生效；
这里只如实落盘并说清要重启，不假装热切换。
"""

LANGUAGES = ("zhCN", "enUS")


def set_language(env, payload):
    lang = payload.get("lang")
    if lang not in LANGUAGES:
        env.emit("notice", message=f"语言取值无效：{lang!r}；只接受 {' / '.join(LANGUAGES)}。")
        return
    import slay_zhcn
    try:
        slay_zhcn.save_language(lang)
    except OSError as exc:
        env.emit("notice", message=f"无法保存语言设置：{exc}")
        return
    env.emit("notice", message="语言已保存。重启启动器后生效。")


def set_developer_mode(env, payload):
    """设置页的「开发者」开关：本局立即生效，重开这条旅程也还是开的。

    slay_developer_mode.enabled(ctx) 读的是 ctx.slay_config["developer_mode"]，
    而 slay_config 由 slay_the_starcraft.initialize_context 从 <run>/run.json 装配一次
    （slay_the_starcraft.py:2253 → _load_local_config:1897 → _run_file:1760），
    所以两条都写：run.json 是装配的真源（下次会话读它），ctx 是本局的那份。
    """
    import json
    value = payload.get("enabled")
    if type(value) is not bool:
        env.emit("notice", message="开发者模式取值无效。")
        return
    path = env.run / "run.json"
    try:
        saved = json.loads(path.read_text("utf-8"))
        if saved.get("developer_mode") is not value:
            saved["developer_mode"] = value
            stage = path.with_suffix(".developer-mode.tmp")
            stage.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
            stage.replace(path)
    except (OSError, ValueError) as exc:
        env.emit("notice", message=f"无法保存开发者模式：{exc}")
        return
    # 每次进设置页前端都会推一次开关，所以值没变就不发帧、不写盘（省得每次看设置都弹一句）。
    # 幂等静默是协议显式允许的：见 slay_web/protocol.py 的 SILENT_BY_DESIGN。
    if env.ctx.slay_config.get("developer_mode") is not value:
        env.ctx.slay_config["developer_mode"] = value
        env.emit("notice", message="开发者模式已开启。" if value else "开发者模式已关闭。")

def _developer_switch(env, payload, key, label):
    """开发者分组里的单个开关：run.json 是下次会话的真源，ctx 是本局那份。

    与 set_developer_mode 同构：值没变就不写盘、不发帧（设置页每次进页都会推一遍；
    幂等静默见 protocol.py 的 SILENT_BY_DESIGN）。
    """
    import json
    value = payload.get("enabled")
    if type(value) is not bool:
        env.emit("notice", message=f"{label}取值无效。")
        return
    path = env.run / "run.json"
    try:
        saved = json.loads(path.read_text("utf-8"))
        if saved.get(key) is not value:
            saved[key] = value
            stage = path.with_name(path.name + ".tmp")
            stage.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
            stage.replace(path)
    except (OSError, ValueError) as exc:
        env.emit("notice", message=f"无法保存{label}：{exc}")
        return
    if env.ctx.slay_config.get(key) is not value:
        env.ctx.slay_config[key] = value
        env.emit("notice", message=f"{label}已开启。" if value else f"{label}已关闭。")


def set_developer_events(env, payload):
    """开发者事件开关：会话启动时读 slay_config 的 developer_events_enabled（session.py:127）。"""
    _developer_switch(env, payload, "developer_events_enabled", "开发者事件")


def set_developer_skip_battles(env, payload):
    """跳过战斗开关：battle.py 的 skip_battle 与简报 canSkip 直接读本局 slay_config。"""
    _developer_switch(env, payload, "developer_skip_battles", "跳过战斗")


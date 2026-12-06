"""旅程存档：保存提示与写入。"""


def save(env, payload):
    command = payload
    action = command.get("action")
    if env.running():
        env.emit("notice",message="请在返回旅程后保存进度。")
    elif action=="save_prompt":
        env.emit("save_prompt",name=env.current_name())
    else:
        try:
            name=command.get("name","").strip() or env.current_name()
            saved=env.journey_saves.capture(env.run,env.rules,env.ctx,env.server,name,"manual")
            env.emit("notice",message="已保存旅程进度　"+saved["name"])
        except Exception as exc:
            env.emit("notice",message=f"未能保存旅程进度。{exc}")


def briefing(env, payload):
    """导航菜单的「简报」：Kivy 任意时刻读 manager.slay_briefing_text（slay_theme.py:663-666）。

    复用 event_detail 帧，App 的 EventDetail 面板直接显示正文；不新增事件名。
    """
    from worlds.sc2 import slay_launcher
    env.emit("event_detail", title=env.tr("Briefing"), description=env.tr(slay_launcher.BRIEFING_TEXT))

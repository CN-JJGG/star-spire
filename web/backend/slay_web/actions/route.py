"""星图：自由选关开关、区域浏览与手动刷新。"""
import json


def set_free_select(env, payload):
    command = payload
    value=command.get("enabled")
    if env.running() or type(value) is not bool:
        env.emit("notice",message="请在返回星图后调整自由选关。")
        return
    if env.free_select!=value:
        try:
            config_path=env.run/"run.json"
            saved=json.loads(config_path.read_text("utf-8"))
            saved["developer_free_select"]=value
            stage=config_path.with_suffix(".free-select.tmp")
            stage.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding="utf-8")
            stage.replace(config_path)
        except (OSError, ValueError) as exc:
            env.emit("notice",message=f"无法保存自由选关设置：{exc}")
            return
        env.free_select=env.ctx.slay_config["developer_free_select"]=value
        env.free_battles=env.load_battle_catalog() if value else []
        env.free_ids={row["id"] for row in env.free_battles}
    env.report()


def sector(env, payload):
    requested=payload.get("sector")
    if type(requested) is int and env.active_act and 1<=requested<=len(env.titles) and (requested<=env.active_act or env.free_select or env.gear.future_acts_visible(env.ctx)):
        env.view_act=requested
    env.report()


def refresh(env, payload):
    env.report()

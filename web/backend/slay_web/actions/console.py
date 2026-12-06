"""控制台与结束：命令处理器、关闭会话、命令帮助的参数表。"""
import inspect

# 与 slay_console.py:43-46 的 PARAM_ZH 同一张表（那份在 Kivy 模块顶层，headless 不能 import）。
PARAM_ZH = {
    "address": "服务器地址", "filter_search": "筛选文字", "filter_text": "筛选文字",
    "key": "分类名称", "effects": "效果列表", "effect": "效果名称", "boon": "赐福名称",
    "amount": "数量", "difficulty": "难度", "game_speed": "速度", "option_name": "选项名称",
    "option_value": "选项值", "faction": "阵营", "color": "颜色", "value": "值", "path": "安装路径",
}


def command_table(processor):
    """命令 → 参数写法；签名现取（slay_console.py:56-63 用 inspect.signature，这里同一套规则）。"""
    table = []
    for name, method in getattr(processor, "commands", {}).items():
        try:
            parameters = inspect.signature(method).parameters
        except (TypeError, ValueError):         # 没有签名的可调用对象：只列命令名
            parameters = {}
        params = []
        for key, parameter in parameters.items():
            if key == "self":
                continue
            caption = PARAM_ZH.get(key, key)
            params.append(f"<{caption}>" if parameter.default is inspect.Parameter.empty else f"[{caption}]")
        table.append({"name": name, "signature": " ".join(params)})
    return table


def close(env, payload):
    env.autosave()
    env.stop = True


def console(env, payload):
    text = str(payload.get("text", ""))
    if text.strip() in ("", "/help", "/?"):
        # 帮助弹窗打开时前端发空文本要命令表；Kivy 是在 get_help_text() 里现取（slay_console.py:52-66）。
        env.emit("console", commands=command_table(env.processor))
    if text.strip():
        env.processor(text)
    if env.ctx.exit_event.is_set():
        env.stop = True

"""Translate rendered SC2 system messages; preserve player names and network data."""
import re
from slay_zhcn import tr, protect_display_text, LANGUAGE

PHRASES = {
    " found their ": " 找到了自己的 ",
    " found ": " 找到了 ",
    " sent ": " 发送了 ",
    " to ": " 给 ",
    "'s ": "的 ",
    "[Hint]: ": "[提示]：",
    " at ": "，来源：",
    " is at ": "，来源：",
    " in ": "，位于 ",
    "'s World": "的世界",
    "'s World at ": "的世界，入口：",
}


def install_parser(parser_class):
    if parser_class.__dict__.get("_slay_messages_installed", False):
        return
    original = parser_class.handle_node
    def handle_node(self, node):
        kind = node.get("type", "text")
        # The original parser resolves numeric IDs, colors and item tooltip refs.
        rendered = original(self, node)
        if LANGUAGE == "enUS":
            return rendered
        if kind in {"player_id", "player_name"}:
            return protect_display_text(rendered)
        if kind in {"item_id", "item_name", "location_id", "location_name"}:
            slot = self.ctx.slot_info.get(node.get("player"))
            if slot is not None and slot.game == "Starcraft 2":
                if kind in {"item_id", "item_name"}:
                    rendered = re.sub(r'(\[ref=\d+\|)([^\]]*)(\])',
                                      lambda m: m[1] + tr(m[2]) + m[3], rendered)
                return tr(rendered)
            return protect_display_text(rendered)
        if kind == "color" and re.fullmatch(r"\d+ Credits", str(node.get("text", ""))):
            return tr(rendered)
        if kind == "hint_status":
            return tr(rendered)
        if kind in {"text", None}:
            return PHRASES.get(rendered, rendered)
        return rendered
    parser_class.handle_node = handle_node
    parser_class._slay_messages_installed = True


def install_client(module):
    install_parser(module.SC2JSONtoTextParser)
    bot = module.ArchipelagoBot
    if getattr(bot, '_slay_system_messages_installed', False):
        return
    original = bot.chat_send
    messages = {
        '?SendMessage Warning: Archipelago unable to connect or has lost connection to Starcraft 2 (This is likely a map issue)':
            '?SendMessage 警告：群岛无法连接到星际争霸 II，或连接已经中断。这通常与地图有关。',
        '?SendMessage LostConnection - Lost connection to game.':
            '?SendMessage 连接中断：已失去与游戏的连接。',
    }
    async def chat_send(self, message, *args, **kwargs):
        # Only these two client-generated diagnostic messages are rewritten.
        # Structured messages may contain player names and are already localized node by node.
        return await original(self, messages.get(message, message) if LANGUAGE == "zhCN" else message, *args, **kwargs)
    bot.chat_send = chat_send
    bot._slay_system_messages_installed = True


def install_kvui(module):
    install_parser(module.KivyJSONtoTextParser)
    if getattr(module.ServerLabel, '_slay_status_installed', False):
        return
    original_status = module.ServerLabel.get_text
    def get_text(self):
        if LANGUAGE == "enUS":
            return original_status(self)
        ctx = self.ctx
        if not ctx.server:
            return '尚未连接服务器。\n请连接到群岛服务器。'
        lines = ['已连接：' + protect_display_text(str(ctx.server_address)) + '。']
        if ctx.slot is None:
            lines.append('尚未完成身份验证。')
        else:
            nickname = protect_display_text(str(ctx.player_names[ctx.slot]))
            lines.append(f'你位于队伍 {ctx.team} 的玩家位 {ctx.slot}，昵称：{nickname}。')
            if ctx.items_received:
                lines.append(f'已收到 {len(ctx.items_received)} 件物品，可用 /received 按顺序查看。')
            if ctx.total_locations:
                lines.append(f'已完成 {len(ctx.checked_locations)}/{ctx.total_locations} 个检查点，可用 /missing 查看剩余检查点。')
            if ctx.permissions:
                lines.append('权限：')
                for name, value in ctx.permissions.items():
                    lines.append('    ' + tr(str(name)) + '：' + tr(str(value)))
            if ctx.total_locations and ctx.hint_cost is not None:
                if ctx.hint_cost == 0:
                    lines.append('!hint 可免费使用。')
                else:
                    cost = max(int(ctx.server_version >= (0, 3, 9)), int(ctx.hint_cost * .01 * ctx.total_locations))
                    lines.append(f'每条新提示的费用为检查点总数的 {ctx.hint_cost}%，即 {cost} 点；使用 !hint <物品名称> 查询。')
                    lines.append(f'当前拥有 {ctx.hint_points} 点提示积分。')
            if ctx.stored_data and '_read_race_mode' in ctx.stored_data:
                lines.append('竞速模式已启用。' if ctx.stored_data['_read_race_mode'] else '竞速模式已关闭。')
        return '\n'.join(lines)
    module.ServerLabel.get_text = get_text
    module.ServerLabel._slay_status_installed = True

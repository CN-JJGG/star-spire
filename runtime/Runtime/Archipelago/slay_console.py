"""Native command console navigation and complete localized command help."""
import inspect
from types import MethodType
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

HELP_ZH = {
    'help': '显示全部命令和参数的说明。',
    'license': '显示客户端的许可证信息。',
    'exit': '断开连接并退出客户端。',
    'connect': '连接群岛服务器。可填写服务器地址；省略时重连上次地址。',
    'disconnect': '断开当前群岛服务器连接。',
    'received': '按收到时间列出物品。可用物品名称片段或完整分类名筛选；/received recent 20 显示最近20件。',
    'missing': '列出本地记录中尚未完成的检查点。可添加文字筛选。',
    'items': '列出当前游戏中的所有物品名称。',
    'locations': '列出当前游戏中的所有检查点名称。',
    'item_groups': '列出物品分类；填写分类名称可查看该分类的物品。',
    'location_groups': '列出检查点分类；填写分类名称可查看该分类的检查点。',
    'ready': '向服务器发送准备就绪状态。',
    'rogue_poc': '调试命令：没有进行中的尖塔旅程时，覆盖 APRogue 效果。',
    'addtest': '测试命令：为当前尚未完成的关卡，或下一个选中的关卡，强制添加指定效果。',
    'cleartest': '测试命令：清除当前尚未完成的关卡，或下一个选中的关卡中的效果。',
    'canceltest': '取消尚未生效的 /addtest 和 /cleartest 测试设置。',
    'victory': '测试命令：自动完成下一个选中的关卡，并领取其全部检查点。',
    'boon': '测试命令：免费授予指定永久赐福，不消耗军费。',
    'credits': '测试命令：向当前旅程增加指定数量的军费。',
    'godmode': '测试命令：让下一个选中的关卡获得无限测试资源和极快的生产速度。',
    'difficulty': '查看或覆盖战役难度。参数 casual / normal / hard / brutal 分别为休闲、普通、困难、残酷。',
    'game_speed': '查看或覆盖游戏速度。参数 default / slower / slow / normal / fast / faster 分别为按难度默认、较慢、慢、普通、快、较快。',
    'option': '修改生成后仍可调整的游戏选项。输入 /option list 查看选项与允许的参数值。',
    'color': '修改指定阵营的玩家颜色，使用阵营代码与颜色名称作为参数。',
    'windowed_mode': '设置星际争霸 II 是否以窗口模式启动，并跨会话保存。此命令影响游戏；启动器的显示模式在启动器设置中调整。',
    'disable_mission_check': '关闭关卡可用性检查。原用于合作旅程中两位玩家的任务进度不同步时。',
    'set_path': '自动检测失败时，手动指定星际争霸 II 安装目录。包含空格的路径请加引号。',
    'download_data': '下载群岛所需的地图与模组数据，会覆盖对应的已有文件。',
}
PARAM_ZH = {'address':'服务器地址','filter_search':'筛选文字','filter_text':'筛选文字',
            'key':'分类名称','effects':'效果列表','effect':'效果名称','boon':'赐福名称',
            'amount':'数量','difficulty':'难度','game_speed':'速度','option_name':'选项名称',
            'option_value':'选项值','faction':'阵营','color':'颜色','value':'值','path':'安装路径'}


def install_help(processor):
    if getattr(processor, '_slay_help_installed', False): return
    native = processor.get_help_text
    def get_help_text(self):
        from slay_zhcn import LANGUAGE, protect_display_text
        if LANGUAGE != 'zhCN': return native()
        lines = ['控制台命令说明', '命令与参数代码保持原样输入。尖括号为必填参数，方括号为可选参数。', '']
        for name, method in self.commands.items():
            params = []
            for key, parameter in inspect.signature(method).parameters.items():
                if key == 'self': continue
                caption = PARAM_ZH.get(key, key)
                params.append('<'+caption+'>' if parameter.default is inspect.Parameter.empty else '['+caption+']')
            lines.append('/'+name+(' '+' '.join(params) if params else ''))
            lines.append('    '+HELP_ZH.get(name, inspect.getdoc(method) or '暂无命令说明。'))
            lines.append('')
        return protect_display_text('\n'.join(lines))
    processor.get_help_text = MethodType(get_help_text, processor)
    processor._slay_help_installed = True


def open_help(manager):
    from slay_theme import panel, button, palette
    from slay_expedition import lang
    from kivy.uix.button import Button
    current = getattr(manager, 'slay_command_help', None)
    if current and current._is_open: return
    root = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(12)); panel(root)
    search = TextInput(multiline=False, hint_text=lang('Find a command or effect…','搜索命令或说明…'), size_hint_y=None, height=dp(34))
    search.background_normal=search.background_active='';search.background_color=palette()['base'];search.foreground_color=palette()['text'];search.cursor_color=palette()['accent']
    root.add_widget(search)
    scroll = ScrollView(do_scroll_x=False)
    text = Label(text=manager.commandprocessor.get_help_text(), markup=False, font_size=dp(13),
                 halign='left', valign='top', size_hint_y=None)
    text.bind(width=lambda w,v:setattr(w,'text_size',(v,None)), texture_size=lambda w,v:setattr(w,'height',v[1]+dp(16)))
    from slay_text import bind_wrap
    bind_wrap(text)
    scroll.add_widget(text); root.add_widget(scroll)
    def filter_help(_, query):
        full = manager.commandprocessor.get_help_text()
        text.text = '\n\n'.join(block for block in full.split('\n\n') if query.casefold() in block.casefold()) if query.strip() else full
        scroll.scroll_y = 1
    search.bind(text=filter_help)
    close = Button(text=lang('Close','关闭'), size_hint_y=None, height=dp(34)); button(close); root.add_widget(close)
    pop = Popup(title=lang('Command Help · /help','命令帮助 · /help'), content=root, size_hint=(None,None), size=(min(dp(1000),Window.width*.90),min(dp(720),Window.height*.90)))
    manager.slay_command_help = pop; close.bind(on_release=lambda *_:pop.dismiss()); pop.open()


def key_name(key, modifiers):
    from kivy.core.window import Keyboard
    name = next((name for name,value in Keyboard.keycodes.items() if value==key), '').lower()
    if not name or name in ('lctrl','rctrl','lshift','rshift','lalt','ralt','escape'): return None
    mods = [m for m in ('ctrl','alt','shift') if m in modifiers]
    if not any(m in mods for m in ('ctrl','alt')) and name not in ['f'+str(i) for i in range(1,13)]: return None
    return '+'.join(mods+[name])


def attach_console(manager, tab):
    from slay_theme import panel, button, themed_text
    from slay_expedition import lang
    from slay_display import PREFERENCES
    from kivy.uix.button import Button
    if tab is None: return
    log = tab.content; parent = log.parent; parent.remove_widget(log)
    page = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8)); panel(page,border=False)
    header = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(12))
    title = Label(text=lang('Console & Run Log','控制台与运行日志'), font_size=dp(17), halign='left')
    title.bind(size=lambda w,v:setattr(w,'text_size',v)); themed_text(title,True); header.add_widget(title)
    help_button = Button(text=lang('Command Help','命令帮助'),size_hint_x=None,width=dp(130)); button(help_button)
    help_button.bind(on_release=lambda *_:open_help(manager)); header.add_widget(help_button)
    page.add_widget(header); page.add_widget(log); parent.add_widget(page); tab.content=page
    manager.slay_console_tab = tab
    manager.textinput.hint_text = lang('Enter a command · /help shows all commands','输入命令 · /help 查看全部说明')
    previous = [manager.slay_home_tab]
    def toggle():
        if any(isinstance(w,Popup) and w._is_open for w in Window.children): return
        if manager.screens.current == tab.text:
            manager.textinput.focus = False; manager.screens.switch_screens(previous[0])
        else:
            previous[0] = manager.screens.current_tab
            manager.screens.switch_screens(tab)
            Clock.schedule_once(lambda _:setattr(manager.textinput,'focus',True),.18)
    def key_down(_, key, scancode, text, modifiers):
        if key_name(key,modifiers) == PREFERENCES['console_hotkey']:
            toggle(); return True
    Window.bind(on_key_down=key_down)
    manager.slay_console_key_handler = key_down
    manager.slay_toggle_console = toggle

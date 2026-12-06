"""SC2 campaign presentation; reuses original controls and event bindings."""
from pathlib import Path
from kivy.graphics import Color, Rectangle, Line, RoundedRectangle, BorderImage
from kivy.animation import Animation
from weakref import WeakSet
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserListView
import json
import os
import shutil
import time
from kivy.core.audio import SoundLoader
from kivy.clock import Clock
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.behaviors import FocusBehavior
from kivy.core.text import LabelBase

ASSETS = Path(__file__).with_name('slay_assets')
BLUE = (0.28, 0.76, 1, 1)
PALETTES={
    'terran':dict(accent=(.27,.76,1,1),surface=(.035,.065,.095,1),base=(.014,.025,.04,1),text=(.87,.93,.98,1),edge=(.16,.31,.4,1),hero='ui_screen_mainmenunovalow.png',icon='terr'),
    'zerg':dict(accent=(.78,.48,.94,1),surface=(.075,.037,.095,1),base=(.029,.016,.04,1),text=(.95,.89,.98,1),edge=(.32,.18,.4,1),hero='mainmenuswarmlow.png',icon='zerg'),
    'protoss':dict(accent=(.96,.77,.36,1),surface=(.055,.065,.09,1),base=(.02,.025,.045,1),text=(.97,.94,.85,1),edge=(.38,.32,.18,1),hero='ui_screens_mainmenuvoidlow.png',icon='prot'),
}
_THEMED=WeakSet()
_BUTTONS=WeakSet()
_LINKS=WeakSet()
_THEME='terran'
COMMAND=ASSETS/'command'
DISPLAY_FONT=Path(__file__).with_name('slay_fonts')/'SC2-EurostileExt-Medium.otf'
if DISPLAY_FONT.is_file():LabelBase.register(name='SC2Display',fn_regular=str(DISPLAY_FONT))

class CommandButton(FocusBehavior,Button):
    """Original command actions with native keyboard focus and activation."""
    def keyboard_on_key_down(self,window,keycode,text,modifiers):
        if keycode[1] in ('enter','numpadenter','spacebar') and not self.disabled:
            self.trigger_action(duration=.05);return True
        return super().keyboard_on_key_down(window,keycode,text,modifiers)

def effects_enabled():
    from slay_display import PREFERENCES
    return bool(PREFERENCES.get('effects',True))

def section_heading(text,subtitle=''):
    row=BoxLayout(orientation='vertical',size_hint_y=None,height=dp(52 if subtitle else 30),spacing=dp(2))
    heading=Label(text=text,font_size=dp(18),halign='left',valign='middle')
    if text.isascii() and DISPLAY_FONT.is_file():heading.font_name='SC2Display';heading.font_size=dp(16)
    heading.bind(size=lambda w,v:setattr(w,'text_size',v));themed_text(heading,True);row.add_widget(heading)
    if subtitle:
        note=Label(text=subtitle,font_size=dp(12),halign='left',valign='middle')
        note.bind(size=lambda w,v:setattr(w,'text_size',v));register_paint(note,lambda:setattr(note,'color',palette()['muted']));row.add_widget(note)
    return row

def text_field(widget):
    if getattr(widget,'_slay_field',False):return
    widget._slay_field=True;widget.padding=[dp(12),dp(8)]
    widget.background_normal=widget.background_active=widget.background_disabled_normal=''
    with widget.canvas.after:
        color=Color(1,1,1,1);edge=Line(rectangle=(*widget.pos,*widget.size),width=1)
    def paint(*_):
        p=palette();widget.background_color=p['base'];widget.foreground_color=p['text'];widget.cursor_color=p['accent']
        widget.disabled_foreground_color=p['muted'];widget.selection_color=(*p['accent'][:3],.25)
        color.rgba=p['accent'] if widget.focus else (*p['edge'][:3],.5 if widget.disabled else 1)
        edge.rectangle=(*widget.pos,*widget.size)
    widget.bind(focus=paint,disabled=paint,pos=paint,size=paint);register_paint(widget,paint)

def decorate_links(widget):
    if getattr(widget,'_slay_links',False) or not getattr(widget,'markup',False):return
    widget._slay_links=True;_LINKS.add(widget)
    import re
    busy=[False]
    def style(*_):
        if busy[0]:return
        text=re.sub(r'(\[ref=[^\]]+\])(?!\[u\])(.*?)\[/ref\]',lambda m:m[1]+'[u]'+m[2]+'[/u][/ref]',widget.text,flags=re.S)
        if text!=widget.text:
            busy[0]=True;widget.text=text;busy[0]=False
    def pressed(*_):
        if not effects_enabled():return
        Animation.cancel_all(widget,'opacity');widget.opacity=.72;Animation(opacity=1,duration=.14,t='out_quad').start(widget)
    widget.bind(text=style,on_ref_press=pressed);style()

def _visible(widget):
    if not widget.get_root_window():return False
    parent=widget
    while parent is not None:
        if not hasattr(parent,'disabled'):break
        if parent.opacity<=0 or getattr(parent,'disabled',False):return False
        if hasattr(parent,'manager') and getattr(parent,'manager',None) is not None and hasattr(parent,'name'):
            if parent.manager.current_screen is not parent:return False
        parent=parent.parent
    return True

def _hover_controls(window,pos):
    from kivy.uix.modalview import ModalView
    modal=next((w for w in window.children if isinstance(w,ModalView)),None)
    pointer=False
    for widget in list(_BUTTONS):
        inside=False
        if _visible(widget):
            lineage=[];parent=widget;inside=widget.collide_point(*widget.to_widget(*pos))
            while inside and parent is not None and parent is not window:
                lineage.append(parent)
                if isinstance(parent,ScrollView) and parent.parent is not None:inside=parent.collide_point(*parent.parent.to_widget(*pos))
                parent=parent.parent
            inside=inside and (modal is None or modal in lineage)
        if inside!=getattr(widget,'_slay_hover',False):
            widget._slay_hover=inside
            paint=getattr(widget,'_slay_button_paint',None)
            if paint:paint()
        pointer=pointer or inside
    if not pointer:
        for widget in list(_LINKS):
            if not widget.refs or not _visible(widget):continue
            parent=widget;allowed=modal is None
            while parent is not None and parent is not window:
                if parent is modal:allowed=True
                if isinstance(parent,ScrollView) and parent.parent is not None and not parent.collide_point(*parent.parent.to_widget(*pos)):
                    allowed=False;break
                parent=parent.parent
            if not allowed:continue
            x,y=widget.to_widget(*pos)
            x=x-widget.center_x+widget.texture_size[0]/2
            y=widget.center_y-y+widget.texture_size[1]/2
            if any(x1<=x<=x2 and y1<=y<=y2 for bounds in widget.refs.values() for x1,y1,x2,y2 in bounds):
                pointer=True;break
    window.set_system_cursor('hand' if pointer else 'arrow')

def _install_hover(*_):
    from kivy.core.window import Window
    if not getattr(Window,'_slay_command_hover',False):
        Window.bind(mouse_pos=_hover_controls);Window._slay_command_hover=True
Clock.schedule_once(_install_hover,0)

def palette():
    colors=PALETTES[_THEME]
    colors.setdefault('muted',tuple(v*.78 for v in colors['text'][:3])+(1,))
    return colors

def register_paint(widget,callback):
    callbacks=getattr(widget,'_slay_paints',None)
    if callbacks is None:widget._slay_paints=[]
    widget._slay_paints.append(callback);_THEMED.add(widget);callback()

def set_theme(name,manager=None):
    global _THEME,BLUE
    _THEME=name if name in PALETTES else 'terran';BLUE=palette()['accent']
    for widget in list(_THEMED):
        for paint in getattr(widget,'_slay_paints',()):paint()
    if manager:
        from kivy.core.window import Window
        Window.clearcolor=palette()['base']
        manager.theme_cls.primary_palette={'terran':'Blue','zerg':'Purple','protoss':'Gold'}[_THEME]
        try:
            import slay_command_ui as command
            command.CYAN=BLUE;command.STATUS['available']=('可选',BLUE)
            manager.slay_chart_buttons=()
            if getattr(manager,'ctx',None) and manager.ctx.slot:manager.build_mission_table(0)
        except AttributeError:pass

def themed_text(widget,accent=False):
    register_paint(widget,lambda:setattr(widget,'color',palette()['accent' if accent else 'text']))
_SOUNDS={}
_LAST_SOUND=0.0

def preload_sounds(*_):
    for kind,filename in {'click':'ui_pushbuttonselect.wav','nav':'ui_navbuttonselect.wav','command':'ui_commandcardbuttonselect.wav'}.items():
        if kind in _SOUNDS:continue
        try:
            sound=SoundLoader.load(str(ASSETS/'sounds'/filename))
            if sound:
                from slay_display import PREFERENCES
                sound.volume=PREFERENCES['volume']/100 if PREFERENCES['sound'] else 0
            _SOUNDS[kind]=sound
        except Exception:
            _SOUNDS[kind]=None

def play_button_sound(widget,*_):
    global _LAST_SOUND
    now=time.monotonic()
    if now-_LAST_SOUND<.075:return
    _LAST_SOUND=now
    sound=_SOUNDS.get(getattr(widget,'slay_sound','click'))
    if sound:
        sound.stop();sound.play()

def bind_button_sound(widget):
    if not getattr(widget,'_slay_sound_bound',False):
        widget.bind(on_release=play_button_sound)
        widget._slay_sound_bound=True

# Covers original Kivy/KivyMD buttons, popup controls and dynamically created cards.
# The existing handlers and disabled behavior remain unchanged.
if not getattr(ButtonBehavior,'_slay_audio_installed',False):
    _button_init=ButtonBehavior.__init__
    def _init_with_sound(self,**kwargs):
        _button_init(self,**kwargs)
        bind_button_sound(self)
        if isinstance(self,Button):Clock.schedule_once(lambda _:button(self) if type(self).__name__ not in ('MissionButton','HistoryButton','GearButton','TechButton') else None,0)
    ButtonBehavior.__init__=_init_with_sound
    ButtonBehavior._slay_audio_installed=True
Clock.schedule_once(preload_sounds,0)

def installation_root():
    portable = Path(os.environ.get('SLAY_PORTABLE_ROOT', Path(__file__).parents[2]))
    config = portable / 'Config/slay_install.json'
    try:
        cfg = json.loads(config.read_text(encoding='utf-8'))
        selected = Path(cfg.get('sc2_root', ''))
        if cfg.get('sc2_root_user_selected') and (selected / 'Versions').is_dir():
            return selected
    except (OSError, ValueError):
        pass
    return next((p for p in portable.parents if (p / 'Versions').is_dir()), Path(os.environ.get('SC2PATH', 'C:/Program Files (x86)/StarCraft II')))

def select_installation(candidate, persist=True):
    from slay_expedition import lang
    candidate = Path(candidate).expanduser().resolve()
    from worlds._sc2common.bot.paths import Paths, latest_executeble
    if not (candidate / 'Versions').is_dir():
        raise ValueError(lang('Select the StarCraft II installation folder containing Versions.','请选择星际2安装文件夹，目录内应包含 Versions 文件夹。'))
    executable = latest_executeble(candidate / 'Versions')
    if not executable.is_file():
        raise ValueError(lang('SC2_x64.exe was not found.','找不到实际运行文件 SC2_x64.exe。'))
    if persist:
        portable = Path(os.environ['SLAY_PORTABLE_ROOT'])
        config = portable / 'Config/slay_install.json'
        cfg = json.loads(config.read_text(encoding='utf-8')) if config.exists() else {}
        backup = config.with_name('slay_install.before-directory-selection.json')
        if config.exists() and not backup.exists():
            shutil.copy2(config, backup)
        cfg.update(sc2_root=str(candidate), sc2_root_user_selected=True)
        config.parent.mkdir(parents=True, exist_ok=True)
        temp = config.with_suffix('.json.tmp')
        temp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(config)
    os.environ['SC2PATH'] = str(candidate)
    Paths.BASE, Paths.EXECUTABLE = candidate, executable
    Paths.CWD, Paths.MAPS, Paths.REPLAYS = candidate / 'Support64', candidate / 'Maps', candidate / 'Replays'
    missing = []
    if not (candidate / 'Mods/ArchipelagoPlayer.SC2Mod').exists():
        missing.append(lang('Main mod','主 Mod'))
    if not (candidate / 'Maps/ArchipelagoCampaign').is_dir():
        missing.append(lang('Campaign maps','战役地图'))
    return candidate, missing

def directory_picker(path_label):
    from slay_expedition import lang
    content = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(14))
    path_input = TextInput(text=str(installation_root()), multiline=False, size_hint_y=None, height=dp(42))
    chooser = FileChooserListView(path=path_input.text, dirselect=True)
    chooser.bind(path=lambda _, value: setattr(path_input, 'text', value))
    message = Label(text=lang('Select the installation folder or enter its path above.','选择安装文件夹，或在上方输入路径；支持多个盘符。'), size_hint_y=None, height=dp(60), halign='left')
    message.bind(size=lambda w, v: setattr(w, 'text_size', v))
    controls = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(12))
    browse, accept, cancel = Button(text=lang('Go to path','转到路径')), Button(text=lang('Use this folder','使用此目录')), Button(text=lang('Cancel','取消'))
    for b in (browse, accept, cancel):
        button(b)
        controls.add_widget(b)
    for w in (path_input, chooser, message, controls):
        content.add_widget(w)
    popup = Popup(title=lang('StarCraft II installation folder','选择星际2安装目录'), content=content, size_hint=(0.85, 0.85))
    def navigate(*_):
        if Path(path_input.text).is_dir():
            chooser.path = path_input.text
        else:
            message.text = lang('Folder not found. Check the path.','目录不存在，请检查路径。')
    def accept_path(*_):
        try:
            path, missing = select_installation(path_input.text)
            path_label.text = lang('Game folder: ','游戏目录：')+str(path) + (lang(' · Missing: ',' · 缺少：') + ', '.join(missing) if missing else lang(' · Mods and maps found',' · Mod 与地图齐全'))
            popup.dismiss()
        except (OSError, ValueError) as exc:
            message.text = str(exc)
    browse.bind(on_release=navigate)
    accept.bind(on_release=accept_path)
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()



def panel(widget, image=None, color=(0.025, 0.055, 0.10, 0.98), border=True, border_color=None):
    # Single restrained surface, original SC2 artwork, race-specific edges.
    if getattr(widget,'_slay_panel',None):
        widget._slay_panel['image']=image;widget._slay_panel['paint']();return
    with widget.canvas.before:
        tint=Color(1,1,1,1)
        bg=Rectangle(pos=widget.pos,size=widget.size)
        grain_color=Color(1,1,1,.12)
        grain=Rectangle(source=str(COMMAND/'ui_battlenet_glue_campaign_panelbg.png'),pos=widget.pos,size=widget.size)
        shade=Color(0,0,0,0)
        overlay=Rectangle(pos=widget.pos,size=widget.size)
        stroke=Color(1,1,1,1)
        edge=Line(points=[],width=1)
        top_color=Color(1,1,1,1);top=Line(points=[],width=1)
    data={'image':image,'border_color':border_color};widget._slay_panel=data
    def resize(*_):
        x,y=widget.pos;w,h=widget.size
        bg.pos=overlay.pos=(x,y);bg.size=overlay.size=(w,h)
        grain.pos=(x,y);grain.size=(w,h)
        cut=dp(10) if _THEME=='protoss' else dp(5)
        edge.points=[x+cut,y,x+w-cut,y,x+w,y+cut,x+w,y+h-cut,x+w-cut,y+h,x+cut,y+h,x,y+h-cut,x,y+cut,x+cut,y]
        top.points=[x+cut,y+h-1,x+min(w-cut,dp(100)),y+h-1]
        if data['image'] and bg.texture and w>0 and h>0:
            tw,th=bg.texture.size;ratio=tw/th/(w/h)
            cx,cy=(1/ratio,1) if ratio>1 else (1,ratio)
            left,bottom=(1-cx)/2,(1-cy)/2
            bg.tex_coords=(left,1-bottom,left+cx,1-bottom,left+cx,1-bottom-cy,left,1-bottom-cy)
    def paint():
        image=data['image'];bg.source=str(ASSETS/image) if image else ''
        tint.rgba=(.65,.65,.65,color[3]) if image else (*palette()['surface'][:3],color[3])
        shade.rgba=(*palette()['base'][:3],.48) if image else (0,0,0,0)
        grain_color.a=0 if image else .18
        stroke.rgba=(*((data['border_color'] or palette()['edge'])[:3]),.8 if border else 0)
        top_color.rgba=(*palette()['accent'][:3],.5 if border else 0)
        resize()
    data['paint']=paint;widget.bind(pos=resize,size=resize);register_paint(widget,paint)


def button(widget):
    bind_button_sound(widget)
    if type(widget).__name__ in ('MissionButton','HistoryButton','GearButton','TechButton'):return
    if getattr(widget,'_slay_modern_button',False):return
    widget._slay_modern_button=True;_BUTTONS.add(widget)
    widget.background_normal=widget.background_down=''
    widget.background_color=(0,0,0,0)
    widget.font_size=dp(14)
    widget.halign='center';widget.valign='middle'
    widget.bind(size=lambda w,v:setattr(w,'text_size',(max(1,v[0]-dp(12)),v[1])))
    with widget.canvas.before:
        fill=Color(1,1,1,1);surface=RoundedRectangle(pos=widget.pos,size=widget.size,radius=[dp(5)])
        skin_color=Color(1,1,1,.9)
        skin=BorderImage(source=str(COMMAND/'sc2_ui_glues_bluebuttons_taskbarsmallup.png'),border=(12,12,12,12),pos=widget.pos,size=widget.size)
        border=Color(1,1,1,1);edge=Line(rounded_rectangle=(*widget.pos,*widget.size,dp(5)),width=1)
        glow=Color(1,1,1,0);bar=Rectangle(pos=widget.pos,size=(0,dp(2)))
    def update(*_):
        surface.pos=widget.pos;surface.size=widget.size
        skin.pos=widget.pos;skin.size=widget.size
        surface.radius=[dp(10 if _THEME=='zerg' else 4)]
        edge.rounded_rectangle=(*widget.pos,*widget.size,dp(10 if _THEME=='zerg' else 4))
        bar.pos=(widget.x+dp(8),widget.y);bar.size=(max(0,widget.width-dp(16)),dp(2))
        paint()
    def paint(*_):
        p=palette();active=bool(getattr(widget,'slay_active',False) or getattr(widget,'slay_primary',False));down=widget.state=='down';focus=bool(getattr(widget,'focus',False))
        hover=getattr(widget,'_slay_hover',False) and not widget.disabled
        fill.rgba=tuple(min(1,c*(1.8 if down else 1.4 if active or hover else 1)) for c in p['surface'][:3])+(1,)
        skin.source=str(COMMAND/('sc2_ui_glues_bluebuttons_taskbarsmall'+('disabled' if widget.disabled else 'down' if active or down else 'over' if hover or focus else 'up')+'.png'))
        skin_color.rgba=(*((1,1,1) if _THEME=='terran' else p['accent'][:3]),.5 if widget.disabled else .92)
        border.rgba=p['accent'] if active or down or hover or focus else p['edge']
        glow.rgba=(*p['accent'][:3],.9 if active else .45 if down or hover else 0)
        widget.color=(*p['text'][:3],.42 if widget.disabled else 1)
        if getattr(widget,'slay_variant','')=='link':
            fill.a=skin_color.a=0;border.a=.7 if hover or focus else 0;glow.a=0;widget.color=p['accent']
    widget._slay_button_paint=paint
    widget.bind(pos=update,size=update,state=paint,disabled=paint)
    if hasattr(widget,'focus'):widget.bind(focus=paint)
    register_paint(widget,lambda:(update(),paint()));update()

def decorate(manager, container):
    from slay_zhcn import LANGUAGE
    for widget in container.walk():
        if isinstance(widget,ButtonBehavior):bind_button_sound(widget)
    manager.theme_cls.theme_style = 'Dark'
    panel(container, color=(0.012, 0.025, 0.045, 1), border=False)
    root = manager.slay_setup_tab.content
    children = list(reversed(root.children))
    if len(children) != 6:
        return
    title, instructions, form, status, actions, spacer = children
    root.clear_widgets()
    root.padding = [dp(14), dp(8)]
    root.spacing = dp(8)

    hero = BoxLayout(orientation='vertical', padding=[dp(16), dp(6)], size_hint_y=None, height=dp(68))
    panel(hero, 'ui_screens_zeratul_prologue_starfield_generic_diff.png', border=False)
    title.text = '[b]星际尖塔[/b]  [size=14]1.3.0[/size]' if LANGUAGE=='zhCN' else '[b]SLAY THE STARCRAFT[/b]  [size=14]1.3.0[/size]'
    title.halign='left';title.valign='middle';title.font_size=dp(22);title.size_hint_y=None;title.height=dp(30)
    title.bind(size=lambda w, v: setattr(w, 'text_size', v))
    hero.add_widget(title)
    subtitle=Label(text='配置旅程 · 选择构筑 · 探索星区' if LANGUAGE=='zhCN' else 'Plan your journey · Build your forces · Explore the sector',font_size=dp(13),halign='left',valign='middle',size_hint_y=None,height=dp(20))
    subtitle.bind(size=lambda w,v:setattr(w,'text_size',v));themed_text(subtitle);hero.add_widget(subtitle)
    root.add_widget(hero)

    body = BoxLayout(spacing=dp(12))
    settings = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_x=1)
    panel(settings)
    settings.add_widget(section_heading('旅程配置' if LANGUAGE=='zhCN' else 'Journey Configuration'))
    from slay_zhcn import LANGUAGE

    credits_button = Button(text='感谢参与方' if LANGUAGE == 'zhCN' else 'Acknowledgements', size_hint_y=None, height=dp(40))
    button(credits_button)
    def show_contributors(*_):
        entries = (
            ('Wangfeng（王枫）' if LANGUAGE == 'zhCN' else 'Wangfeng', '简体中文本地化作者，与星际尖塔作者', 'Simplified Chinese localization author and Slay the StarCraft author.'),
            ('Lammy', 'SlayTheStarCraft Mod的作者，为本Mod提供了基底和技术支持', 'Author of the SlayTheStarCraft Mod, providing the foundation and technical support for this mod.'),
            ('fishmaster26', '斯托科夫之心的作者，给予了授权，为本Mod提供了被感染的人类的数据和部分模型，感谢它', "Author of Stukov's Heart; kindly granted permission and provided Infested Terran data and models."),
            ('HTXL', '给予了授权，并且以HTXL的Mod学习了部分灵感，感谢HTXL', 'Kindly granted permission and inspired parts of this mod.'),
            ('Innerdesert4346', '我从他那学习了很多创意和想法，感觉他真的是一个很有想法的创作者。', 'Inspired many creative ideas and concepts.'),
            ('塞恩' if LANGUAGE == 'zhCN' else 'Sion (塞恩)', '在本Mod初期提供了大量的平衡支持，尽管现在我自己也有点平衡不动了', 'Provided extensive early balance support for this mod.'),
            ('虾米，GAS，小杰，Miracleman，玉兽，豆泥，jdd，色批龙王等测试群群友' if LANGUAGE == 'zhCN' else 'Xiami, GAS, Xiaojie, Miracleman, Yushou, Douni, jdd, Sepilongwang & test group members', '为本Mod提供了大量的Bug修复方案，报错，以及测试结果，没有他们我完不成这个Mod', 'Provided countless bug fixes, reports, and playtest feedback.'),
            ('JJGG', '啊啊啊啊啊啊啊啊啊啊绝迹哥哥', 'Aaaaaaaaaa Jueji Gege!'),
            ('SC2 Mapster社区的所有人' if LANGUAGE == 'zhCN' else 'Everyone in the SC2 Mapster Community', '感谢你们提供了各种好看的模型，没有你们就没有当今星际2社区的发展。', 'Thank you for all the awesome models that keep the StarCraft II community thriving.'),
            ('SC2 Archipelago 团队' if LANGUAGE == 'zhCN' else 'SC2 Archipelago Team', '提供基础模组，以及种族替换战役、任务选择界面、特色单位和升级等内容。', 'Provided the base mod, race-swapped missions, mission selection UI, unique units and upgrades.'),
            ('Redfrog', '创作星际争霸Ⅱ Roguelike 模组，为本作的多项设计提供灵感。', 'Created SC2 Roguelike mods that inspired many of this mod’s design choices.'),
        )
        body = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(14))
        panel(body)
        scroll = ScrollView(do_scroll_x=False)
        content = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(20), padding=dp(12))
        content.bind(minimum_height=content.setter('height'))
        for name, chinese, english in entries:
            heading = Label(text=name, color=BLUE, font_size=dp(20), size_hint_y=None, height=dp(34), halign='left')
            heading.bind(size=lambda widget,value:setattr(widget,'text_size',value))
            content.add_widget(heading)
            description = Label(text=chinese if LANGUAGE == 'zhCN' else english, size_hint_y=None, halign='left', valign='top', font_size=dp(16))
            description.bind(width=lambda widget,value:setattr(widget,'text_size',(value,None)))
            description.bind(texture_size=lambda widget,value:setattr(widget,'height',value[1]+dp(8)))
            content.add_widget(description)
        scroll.add_widget(content)
        body.add_widget(scroll)
        close = Button(text='关闭' if LANGUAGE == 'zhCN' else 'Close', size_hint_y=None, height=dp(42))
        button(close)
        body.add_widget(close)
        popup = Popup(title='感谢参与方' if LANGUAGE == 'zhCN' else 'Acknowledgements', content=body, size_hint=(.78,.78))
        close.bind(on_release=lambda *_:popup.dismiss())
        popup.open()
    credits_button.bind(on_release=show_contributors)
    # Place acknowledgements in the briefing panel, above its heading.

    from slay_setup_layout import build_setup_modules
    scroll = ScrollView(do_scroll_x=False)
    scroll.bar_width=dp(5);scroll.bar_color=(*palette()['accent'][:3],.7);scroll.scroll_type=['bars','content']
    scroll.add_widget(build_setup_modules(manager, form))
    settings.add_widget(scroll)
    status.height = dp(26)
    status.font_size = dp(12)
    actions.height = dp(44)
    settings.add_widget(status)
    settings.add_widget(actions)
    body.add_widget(settings)

    guide = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_x=0.28)
    panel(guide, color=(0.035, 0.075, 0.115, 1))
    guide.add_widget(credits_button)
    guide.add_widget(Label(text='[b]指挥官简报[/b]', markup=True, color=BLUE, font_size=dp(21), size_hint_y=None, height=dp(32)))
    brief = instructions.children[0]
    instructions.remove_widget(brief)
    brief.markup = True
    brief.font_size = dp(13)
    brief.line_height = 1.2
    brief.valign = 'top'
    brief.size_hint_y = None
    brief.bind(texture_size=lambda w, v: setattr(w, 'height', v[1] + dp(16)))
    briefing_text = brief.text
    from slay_text import bind_wrap
    brief.bind(width=lambda w,v:setattr(w,'text_size',(v,None)))
    bind_wrap(brief)
    guide_scroll = ScrollView(do_scroll_x=False)
    guide_scroll.add_widget(brief)
    guide.add_widget(guide_scroll)
    manager.slay_briefing_text=briefing_text
    manager.slay_credits_callback=show_contributors
    root.add_widget(body)
    for w in root.walk():
        if isinstance(w, Button):
            button(w)
        elif isinstance(w, TextInput):
            text_field(w)
        elif isinstance(w, Label):
            themed_text(w)
            decorate_links(w)

    build_navigation(manager,container,actions)
    campaign = manager.slay_mission_tab.content
    panel(campaign,'ui_screens_zeratul_prologue_starfield_generic_diff.png',border=False)


def build_navigation(manager,container,actions):
    from slay_expedition import lang
    from slay_zhcn import tr
    from slay_display import open_settings,PREFERENCES
    from kivy.uix.gridlayout import GridLayout
    from kivy.uix.image import Image
    from kivy.uix.anchorlayout import AnchorLayout
    from kivy.core.window import Window
    from kivy.uix.screenmanager import NoTransition
    from types import MethodType
    manager.tabs.height=0;manager.tabs.opacity=0;manager.tabs.disabled=True
    parent=manager.tabs.parent
    def cmd(text,fn,height=36):
        w=CommandButton(text=text,size_hint_y=None,height=dp(max(40,height)));button(w);w.slay_sound='nav';w.bind(on_release=fn);return w
    native_generate=next(w for w in actions.children if w.text==tr('Generate Run'))
    native_load=next(w for w in actions.children if w.text==tr('Load Existing Run'))
    actions.remove_widget(native_generate)
    tabs={};manager.slay_settings_tabs=tabs
    page=BoxLayout(orientation='vertical',padding=dp(18),spacing=dp(12));panel(page,'ui_screens_zeratul_prologue_starfield_generic_diff.png',border=False)
    page.add_widget(section_heading(lang('Mission Parameters','任务参数'),lang('Presets and advanced configuration','预设与详细参数')))
    scroll=ScrollView(do_scroll_x=False)
    combined=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(14));combined.bind(minimum_height=combined.setter('height'))
    scroll.add_widget(combined);page.add_widget(scroll)
    combined.add_widget(manager.slay_settings_preset_module)
    for key,en,zh in [('difficulty','Difficulty Settings','难度设定'),('extra','Additional Settings','额外设置'),('developer','Developer Options','开发者选项')]:
        combined.add_widget(section_heading(lang(en,zh)))
        grid=manager.slay_settings_groups[key]
        if grid.parent:grid.parent.remove_widget(grid)
        grid.spacing=dp(14);grid.padding=dp(14);grid.row_default_height=dp(76);panel(grid);combined.add_widget(grid)
        for field_widget in grid.walk():
            if isinstance(field_widget,TextInput):text_field(field_widget)
        def reflow(w,*_,g=grid,max_cols=2 if key=='developer' else 3):g.cols=max_cols if w.width>=dp(1400) else 2 if w.width>=dp(720) else 1
        page.bind(width=reflow);reflow(page)
    footer=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(10));page.add_widget(footer)
    footer.add_widget(cmd(lang('Back','返回'),lambda _:manager.screens.switch_screens(manager.slay_setup_tab)))
    footer.add_widget(native_generate)
    unified=manager.add_client_tab('Slay Settings',page)
    tabs.update(difficulty=unified,extra=unified)
    def settings_accessible(tab):
        if tab not in (manager.slay_setup_tab,unified):return True
        if manager.ctx.slot:return False
        return tab is not unified or manager.slay_custom_difficulty.active
    def continue_setup(*_):
        if not settings_accessible(manager.slay_setup_tab):return
        if manager.slay_custom_difficulty.active and not getattr(manager,'slay_loaded_preset_name',None):manager.screens.switch_screens(tabs['difficulty'])
        else:native_generate.dispatch('on_release')
    next_button=cmd('',continue_setup)
    next_button.slay_primary=True;next_button._slay_button_paint()
    def flow_caption(*_):
        custom=manager.slay_custom_difficulty.active and not getattr(manager,'slay_loaded_preset_name',None)
        commander=manager.slay_mode_selector.slay_value=='expedition' and manager.slay_commander_mode.active
        next_button.text=lang('Next · Difficulty Settings','下一步 · 难度设定') if custom else lang('Next · Choose Commander','下一步 · 选择指挥官') if commander else lang('Start Journey','开始旅程')
    manager.slay_update_flow_caption=flow_caption
    manager.slay_custom_difficulty.bind(active=flow_caption);manager.slay_commander_mode.bind(active=flow_caption);manager.slay_mode_selector.bind(text=flow_caption);flow_caption();actions.add_widget(next_button)
    manager.slay_continue_setup=next_button
    # Home and the menu both retain the original save/load and generation handlers.
    from slay_home import build_home
    home=build_home(manager,native_load,open_settings)
    manager.slay_home_tab=manager.add_client_tab('Slay Home',home)
    # Keep the native load handler for Home; setup's first action only navigates.
    load_index=actions.children.index(native_load)
    actions.remove_widget(native_load)
    return_home=cmd(lang('Return to Main Menu','返回主菜单'),
                    lambda _:manager.screens.switch_screens(manager.slay_home_tab))
    actions.add_widget(return_home,index=load_index)
    native_load.bind(disabled=lambda _,value:setattr(return_home,'disabled',value))
    manager.slay_setup_return_button=return_home
    log_tab=next((t for t in manager.tabs.children if getattr(t,'text','')=='Archipelago'),None)
    destinations=[(manager.slay_home_tab,lang('Main Menu','主菜单')),(manager.slay_setup_tab,lang('Journey Setup','旅程设置')),(manager.slay_mission_tab,lang('Current Route','当前航线'))]
    destinations.insert(2,(unified,lang('Difficulty Settings','难度设置')))
    from slay_console import attach_console
    attach_console(manager,log_tab)
    from slay_display import attach_music
    attach_music(manager)
    if log_tab:destinations.append((log_tab,lang('Console & Run Log','控制台与运行日志')))
    top=BoxLayout(size_hint_y=None,height=dp(46),spacing=dp(10),padding=(dp(14),dp(5)));panel(top,border=False)
    crest=Image(size_hint_x=None,width=dp(30));top.add_widget(crest)
    register_paint(crest,lambda:setattr(crest,'source',str(ASSETS/f"ui_battlenet_glue_campaign_floatingraceicon_{palette()['icon']}.png")))
    menu_button=cmd(lang('Menu','菜单'),lambda _:open_menu());menu_button.size_hint_x=None;menu_button.width=dp(88);top.add_widget(menu_button)
    navigation_buttons=[]
    for tab,caption in destinations[1:]:
        link=cmd(lang('Run Log','运行日志') if tab is log_tab else lang('Difficulty','难度设置') if tab is unified else caption,lambda _,t=tab:screens.switch_screens(t));link.size_hint_x=None;link.width=dp(112)
        top.add_widget(link);navigation_buttons.append((tab,link))
    manager.slay_navigation_buttons=navigation_buttons
    page_label=Label(font_size=dp(14),halign='left');page_label.bind(size=lambda w,v:setattr(w,'text_size',v));themed_text(page_label);top.add_widget(page_label)
    top.add_widget(cmd(lang('Settings','设置'),lambda _:open_settings(manager)))
    top.children[0].size_hint_x=None;top.children[0].width=dp(80)
    parent.add_widget(top,index=len(parent.children));manager.slay_navigation=top
    def menu_key(_window,key,scancode,text,modifiers):
        from kivy.uix.modalview import ModalView
        if any(isinstance(w,ModalView) and getattr(w,'_is_open',False) for w in Window.children):return
        from slay_console import key_name
        from slay_display import PREFERENCES
        value='escape' if key==27 else key_name(key,modifiers)
        if value in ('escape',PREFERENCES['menu_hotkey']):open_menu();return True
        from kivy.uix.textinput import TextInput
        if any(isinstance(w,TextInput) and w.focus for w in manager.root.walk()):return
        if value in (PREFERENCES['inventory_hotkey'],PREFERENCES['shop_hotkey']):
            from worlds.sc2 import slay_the_starcraft as s
            if not s.state_ready(manager.ctx) or manager.launching:return
            from slay_expedition import enabled,merchant_open
            shop=value==PREFERENCES['shop_hotkey']
            if shop and enabled(manager.ctx) and not merchant_open(s,manager.ctx):return
            from slay_command_ui import open_console
            open_console(manager,shop);return True
    Window.bind(on_key_down=menu_key)
    screens=manager.screens;screens.transition=NoTransition()
    def sync_screen_geometry(*_):
        # Shader transitions inherit the outgoing screen's position. Normalize
        # after initial layout and resize, so its default (100,100) never leaks.
        if screens.transition.is_active:screens.transition.stop()
        if screens.current_screen:
            screens.current_screen.pos=screens.pos;screens.current_screen.size=screens.size
    screens.bind(pos=sync_screen_geometry,size=sync_screen_geometry)
    Clock.schedule_once(sync_screen_geometry,0)
    def switched(*_):
        for tab in (manager.slay_setup_tab,unified):
            tab.content.disabled=not settings_accessible(tab)
            if screens.current==tab.text and not settings_accessible(tab):
                screens.switch_screens(manager.slay_mission_tab if manager.ctx.slot else manager.slay_setup_tab);return
        manager.slay_home_commands['new'].disabled=bool(manager.ctx.slot)
        page_label.text=next((caption for tab,caption in destinations if tab.text==screens.current),'')
        manager.clear_tooltip()
        for tab,link in navigation_buttons:
            link.slay_active=tab.text==screens.current
            link.disabled=not settings_accessible(tab) or (tab is manager.slay_mission_tab and not manager.ctx.slot)
            link._slay_button_paint()
        on_home=screens.current==manager.slay_home_tab.text
        top.height=0 if on_home else dp(46);top.opacity=int(not on_home);top.disabled=on_home
        # Commands belong to the log; free this space on setup and route pages.
        bottom=manager.textinput.parent
        on_log=log_tab is not None and screens.current==log_tab.text
        bottom.height=dp(40) if on_log else 0;bottom.opacity=int(on_log);bottom.disabled=not on_log
        if not on_log:manager.textinput.focus=False
    screens.bind(current=switched)
    manager.slay_custom_difficulty.bind(active=switched)
    manager.slay_refresh_settings_access=switched
    def switch(screen_manager,target):
        if not settings_accessible(target):return False
        if screen_manager.current==target.text:switched();return
        if screen_manager.transition.is_active:screen_manager.transition.stop()
        screen_manager.transition.duration=0
        outgoing=screen_manager.current_screen
        if outgoing:
            outgoing.pos=screen_manager.pos
            for child in outgoing.children:
                Animation.cancel_all(child,'opacity');child.opacity=1
        incoming=screen_manager.get_screen(target.text)
        incoming.pos=screen_manager.pos;incoming.size=screen_manager.size
        screen_manager.current=target.text;screen_manager.current_tab=target
        Animation.cancel_all(target.content,'opacity');target.content.opacity=1
        if PREFERENCES['effects']:
            target.content.opacity=.72
            Animation(opacity=1,duration=.18,t='out_cubic').start(target.content)
    screens.switch_screens=MethodType(switch,screens)
    def open_menu():
        body=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(8));panel(body,border=False)
        pop=Popup(title=lang('Navigation','导航菜单'),content=body,size_hint=(None,None),size=(min(dp(440),Window.width*.88),min(dp(620),Window.height*.92)))
        for tab,caption in destinations:
            close_journey=tab is manager.slay_home_tab and bool(manager.ctx.slot)
            if close_journey:
                item=cmd(lang('Close Journey','关闭当前存档'),lambda _:(pop.dismiss(),manager.slay_close_run()),38)
            else:
                item=cmd(caption,lambda _,t=tab:(pop.dismiss(),screens.switch_screens(t)),38)
            item.disabled=not settings_accessible(tab) or (tab is manager.slay_mission_tab and not manager.ctx.slot)
            body.add_widget(item)
        def save_run(*_):
            from worlds.sc2 import slay_the_starcraft as s
            if s.enabled(manager.ctx) and s.state_ready(manager.ctx):
                s._persist_state(manager.ctx)
                try:
                    if json.loads(s._state_file(manager.ctx).read_text('utf-8'))!=s._sanitize_state(s.state(manager.ctx)):raise OSError('Save mismatch')
                    proc=getattr(manager.slay_launcher_server,'process',None)
                    if proc and proc.poll() is None and proc.stdin:proc.stdin.write('/save\n');proc.stdin.flush()
                    save_button.text=lang('Journey saved','旅程已保存')
                except (OSError,ValueError):save_button.text=lang('Save failed · see Run Log','保存失败 · 请查看日志')
            else:save_button.text=lang('No active journey','当前没有进行中的旅程')
        save_button=cmd(lang('Save Journey','保存旅程'),save_run,38);body.add_widget(save_button)
        body.add_widget(cmd(lang('Load Journey','读取存档'),lambda _:(pop.dismiss(),manager.slay_load_run()),38))
        body.add_widget(cmd(lang('Launcher Settings','启动器设置'),lambda _:(pop.dismiss(),open_settings(manager)),38))
        def briefing(*_):
            pop.dismiss();text=Label(text=manager.slay_briefing_text,markup=True,size_hint_y=None,halign='left',valign='top',font_size=dp(14));text.bind(width=lambda w,v:setattr(w,'text_size',(v,None)),texture_size=lambda w,v:setattr(w,'height',v[1]))
            sc=ScrollView(do_scroll_x=False);sc.add_widget(text);Popup(title=lang('Briefing','简报'),content=sc,size_hint=(.72,.8)).open()
        body.add_widget(cmd(lang('Briefing','简报'),briefing,38))
        body.add_widget(cmd(lang('Close','关闭'),lambda _:pop.dismiss(),36));pop.open()
    manager.slay_open_main_menu=open_menu
    if not manager.ctx.slot:screens.switch_screens(manager.slay_home_tab)
    switched()
    seen=set()
    for w in [w for root in [container,manager.slay_setup_tab.content,*[t.content for t in tabs.values()]] for w in root.walk()]:
        if id(w) in seen:continue
        seen.add(id(w))
        if isinstance(w,TextInput):
            def paint_input(w=w):
                w.background_normal=w.background_active=w.background_disabled_normal='';w.background_color=palette()['base'];w.foreground_color=palette()['text'];w.disabled_foreground_color=palette()['muted'];w.cursor_color=palette()['accent']
            register_paint(w,paint_input)
    switched()

def install(module):
    from slay_display import PREFERENCES,apply
    set_theme(PREFERENCES['theme'])
    from kivy.core.window import Window
    if not getattr(Popup,'_slay_modern_installed',False):
        native_open=Popup.open
        def open_popup(pop,*args,**kwargs):
            pop.background='';pop.background_color=(1,1,1,0);pop.separator_color=palette()['accent'];pop.separator_height=dp(1);pop.title_size=dp(17)
            if not getattr(pop,'_slay_panel',False):panel(pop)
            pop.overlay_color=(0,.015,.035,.78)
            Animation.cancel_all(pop,'opacity');pop.opacity=1
            result=native_open(pop,*args,**kwargs)
            if PREFERENCES['effects']:
                Animation.cancel_all(pop,'opacity');pop.opacity=.65;Animation(opacity=1,duration=.13,t='out_quad').start(pop)
            return result
        Popup.open=open_popup;Popup._slay_modern_installed=True
    original_start=module.SC2Manager.on_start
    def on_start(manager):
        original_start(manager)
        Clock.schedule_once(lambda _:apply(PREFERENCES,manager),0)
    module.SC2Manager.on_start=on_start
    from worlds.sc2 import slay_the_starcraft as slay
    original_icon = slay.shop_entry_icon
    def icon(item):
        remote = original_icon(item)
        if remote and not str(remote).startswith(('http:', 'https:')):
            candidate = Path(remote)
            if candidate.is_file():return str(candidate)
            if not candidate.is_absolute():
                candidate = ASSETS.parent / candidate
                if candidate.is_file():return str(candidate)
        local = ASSETS / 'icons' / Path(remote).name
        return str(local) if remote and local.is_file() else ''
    slay.shop_entry_icon = icon
    original = module.SC2Manager.build
    def build(manager):
        from slay_console import install_help
        install_help(manager.commandprocessor)
        container = original(manager)
        decorate(manager, container)
        return container
    module.SC2Manager.build = build
    import slay_command_ui
    slay_command_ui.install(module)
    import slay_protoss_presentation
    slay_protoss_presentation.install_ui(slay_command_ui)

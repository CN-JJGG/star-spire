"""Portable launcher preferences. Never changes StarCraft II game settings."""
import json, os, re, sys
from pathlib import Path

DEFAULTS=dict(resolution='1280x800',fps=60,window_mode='windowed',theme='terran',effects=True,sound=True,volume=32,bgm_volume=20,console_hotkey='f10',menu_hotkey='escape',inventory_hotkey='f2',shop_hotkey='f3')
RESOLUTIONS=('1024x768','1280x720','1280x800','1366x768','1600x900','1920x1080','2560x1440','3840x2160')

def config_path():
    root=Path(os.environ.get('SLAY_PORTABLE_ROOT',Path(__file__).parent))
    return root/'Config/slay_display.json'

def normalize(values):
    out=dict(DEFAULTS)
    if not isinstance(values,dict):return out
    out.update({k:v for k,v in values.items() if k in out})
    if out['resolution'] not in RESOLUTIONS:out['resolution']=DEFAULTS['resolution']
    if out['fps'] not in (30,60,90,120,144,165,240):out['fps']=60
    if out['window_mode'] not in ('windowed','fullscreen','borderless'):out['window_mode']='windowed'
    if out['theme'] not in ('terran','zerg','protoss'):out['theme']='terran'
    for k in ('volume','bgm_volume'):out[k]=max(0,min(100,int(out[k]))) if isinstance(out[k],(int,float)) else DEFAULTS[k]
    for k in ('effects','sound'):out[k]=out[k] if isinstance(out[k],bool) else True
    for field in ('console_hotkey','menu_hotkey','inventory_hotkey','shop_hotkey'):
        key=str(out[field]).lower()
        valid=re.fullmatch(r'(?:(?:ctrl|alt|shift)\+)*(?:f(?:[1-9]|1[0-2])|[a-z0-9]|backquote)',key)
        out[field]=key if valid and (key.startswith('f') or 'ctrl+' in key or 'alt+' in key) or field=='menu_hotkey' and key=='escape' else DEFAULTS[field]
    return out

def load():
    try:return normalize(json.loads(config_path().read_text('utf-8')))
    except (OSError,ValueError):return dict(DEFAULTS)

PREFERENCES=load()

_MUSIC=None
_MUSIC_THEME=None
_MUSIC_EVENT=None
_MUSIC_POSITION=0
_MUSIC_PAUSED=False
_MUSIC_FAILED=set()

def refresh_music(manager=None):
    """Run on the UI clock, independent of the StarCraft process/thread."""
    global _MUSIC,_MUSIC_THEME,_MUSIC_POSITION,_MUSIC_PAUSED
    if os.environ.get('SLAY_UI_TEST')=='1':return
    theme=PREFERENCES['theme']
    if theme!=_MUSIC_THEME:
        if _MUSIC:_MUSIC.stop();_MUSIC.unload()
        _MUSIC=None;_MUSIC_THEME=theme;_MUSIC_POSITION=0;_MUSIC_PAUSED=False
    if _MUSIC is None and theme not in _MUSIC_FAILED:
        from kivy.core.audio import SoundLoader
        path=Path(__file__).parent/'slay_assets/bgm'/f'{theme}.ogg'
        _MUSIC=SoundLoader.load(str(path)) if path.is_file() else None
        if _MUSIC:_MUSIC.loop=True
        else:_MUSIC_FAILED.add(theme)
    if not _MUSIC:return
    active=bool(manager and (getattr(manager,'launching',False) or getattr(manager.ctx,'slay_game_active',False)))
    muted=PREFERENCES['bgm_volume']==0
    _MUSIC.volume=PREFERENCES['bgm_volume']/100
    if active or muted:
        if _MUSIC.state=='play':
            _MUSIC_POSITION=_MUSIC.get_pos();_MUSIC.stop();_MUSIC_PAUSED=True
    elif _MUSIC.state!='play':
        _MUSIC.play()
        if _MUSIC_PAUSED and _MUSIC_POSITION>0:_MUSIC.seek(_MUSIC_POSITION)
        _MUSIC_PAUSED=False

def attach_music(manager):
    global _MUSIC_EVENT
    from kivy.clock import Clock
    if _MUSIC_EVENT:_MUSIC_EVENT.cancel()
    _MUSIC_EVENT=Clock.schedule_interval(lambda _:refresh_music(manager),.5)
    def stop_music(*_):
        _MUSIC_EVENT.cancel()
        if _MUSIC:_MUSIC.stop()
    manager.bind(on_stop=stop_music)

def save(values):
    path=config_path();path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(normalize(values),ensure_ascii=False,indent=2),'utf-8');tmp.replace(path)

def bootstrap():
    scale=1.
    # Render at physical monitor pixels. kvui's legacy DPI-unaware fallback
    # otherwise makes Windows bitmap-scale the entire launcher on HiDPI screens.
    # This must precede kvui and SDL; process DPI awareness is set only once.
    if sys.platform=='win32':
        import ctypes
        try:
            set_context=ctypes.windll.user32.SetProcessDpiAwarenessContext
            set_context.argtypes=[ctypes.c_void_p]
            set_context.restype=ctypes.c_bool
            if not set_context(ctypes.c_void_p(-4)):
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError,OSError):
            try:ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except (AttributeError,OSError):pass
        try:scale=max(1.,ctypes.windll.user32.GetDpiForSystem()/96.)
        except (AttributeError,OSError):pass
    # kvui must initialize Kivy first (DPI, logging, frozen paths and audio).
    # Kivy consumes these overrides when kvui later imports its Config module.
    # Importing kivy.config here breaks kvui's startup-order assertion.
    width,height=map(int,PREFERENCES['resolution'].split('x'))
    # SDL window sizes are logical units; preferences describe physical pixels.
    width,height=round(width/scale),round(height/scale)
    for key,value in [('width',width),('height',height),('maxfps',PREFERENCES['fps']),('resizable',1)]:
        os.environ['KCFG_GRAPHICS_'+key.upper()]=str(value)

def apply(values,manager=None,window=None):
    from kivy.core.window import Window
    from kivy.config import Config
    from kivy.clock import Clock
    window=window or Window
    settings=normalize(values)
    Config.set('graphics','maxfps',str(settings['fps']))
    Clock._max_fps=float(settings['fps'])
    if os.environ.get('SLAY_UI_TEST')!='1' or window is not Window:
        width,height=map(int,settings['resolution'].split('x'))
        window.fullscreen=False
        if hasattr(window,'restore'):window.restore()
        window.borderless=settings['window_mode']=='borderless'
        scale=max(1.,getattr(window,'_density',1.))
        if settings['window_mode']!='borderless':window.size=(round(width/scale),round(height/scale))
        window.fullscreen='auto' if settings['window_mode']=='borderless' else settings['window_mode']=='fullscreen'
        window.minimum_width=round(960/scale);window.minimum_height=round(640/scale)
    PREFERENCES.clear();PREFERENCES.update(settings)
    import slay_theme
    slay_theme.set_theme(settings['theme'],manager)
    for sound in slay_theme._SOUNDS.values():
        if sound:sound.volume=settings['volume']/100 if settings['sound'] else 0
    refresh_music(manager)
    return settings

def open_settings(manager):
    from slay_expedition import lang
    from slay_theme import button,panel,palette
    from kivy.metrics import dp
    from kivy.clock import Clock
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.gridlayout import GridLayout
    from kivy.uix.label import Label
    from kivy.uix.spinner import Spinner
    from kivy.uix.checkbox import CheckBox
    from kivy.uix.slider import Slider
    from kivy.uix.button import Button
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.popup import Popup
    from kivy.core.window import Window
    current=getattr(manager,'slay_display_popup',None)
    if current and current._is_open:return
    draft=dict(PREFERENCES)
    root=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(12));panel(root,border=False)
    intro=Label(text=lang('Launcher display, appearance and controls','启动器画面、外观与操作'),font_size=dp(19),size_hint_y=None,height=dp(30),halign='left')
    intro.bind(size=lambda w,v:setattr(w,'text_size',v));root.add_widget(intro)
    body=BoxLayout(spacing=dp(14));root.add_widget(body)
    sidebar=BoxLayout(orientation='vertical',spacing=dp(8),size_hint_x=None,width=dp(126));body.add_widget(sidebar)
    scroll=ScrollView(do_scroll_x=False);body.add_widget(scroll)
    pages={key:GridLayout(cols=1,size_hint_y=None,spacing=dp(12),row_default_height=dp(72),row_force_default=True) for key in ('video','audio','hotkeys','console')}
    for grid in pages.values():grid.bind(minimum_height=grid.setter('height'))
    tabs={}
    def show_page(key):
        scroll.clear_widgets();scroll.add_widget(pages[key])
        for code,tab in tabs.items():tab.slay_active=code==key;tab._slay_button_paint()
    for key,en,zh in [('video','Video','画面'),('audio','Audio','音量'),('hotkeys','Shortcuts','快捷键'),('console','Console','控制台')]:
        tab=Button(text=lang(en,zh),size_hint_y=None,height=dp(40));button(tab)
        tab.bind(on_release=lambda _,key=key:show_page(key));sidebar.add_widget(tab);tabs[key]=tab
    sidebar.add_widget(BoxLayout());manager.slay_display_pages=pages;manager.slay_display_tabs=tabs
    show_page('video')
    def field(caption,widget,page='video'):
        box=BoxLayout(orientation='vertical',spacing=dp(4))
        lab=Label(text=caption,font_size=dp(13),size_hint_y=None,height=dp(20),halign='left');lab.bind(size=lambda w,v:setattr(w,'text_size',v))
        box.add_widget(lab);box.add_widget(widget);pages[page].add_widget(box)
    def select(key,caption,choices):
        reverse={value:code for code,value in choices.items()}
        spinner=Spinner(text=choices[draft[key]],values=list(choices.values()),sync_height=True);button(spinner)
        spinner.bind(text=lambda w,v:draft.update({key:reverse[v]}))
        field(caption,spinner);return spinner
    resolution=select('resolution',lang('Window / fullscreen resolution','窗口／全屏分辨率'),{r:r.replace('x',' × ') for r in RESOLUTIONS})
    mode=select('window_mode',lang('Display mode','显示模式'),{'windowed':lang('Windowed','窗口'),'borderless':lang('Borderless fullscreen','无边框窗口全屏'),'fullscreen':lang('Fullscreen','全屏')})
    select('fps',lang('Frame rate limit','帧率上限'),{n:str(n)+' FPS' for n in (30,60,90,120,144,165,240)})
    select('theme',lang('UI theme','界面主题'),{'terran':lang('Terran · Operations','人类 · 战术指挥'),'zerg':lang('Zerg · Swarm','异虫 · 虫群意志'),'protoss':lang('Protoss · Conclave','星灵 · 星辉议会')})
    from slay_theme import installation_root,directory_picker
    path_label=Label(text=str(installation_root()),font_size=dp(12),halign='left');path_label.bind(size=lambda w,v:setattr(w,'text_size',v))
    field(lang('StarCraft II installation','星际2安装目录'),path_label)
    choose_path=Button(text=lang('Choose installation directory','选择星际2安装目录'));button(choose_path)
    choose_path.bind(on_release=lambda *_:directory_picker(path_label));field(lang('Game files','游戏文件'),choose_path)
    for key,en,zh,page in [('effects','Interface animations','界面动画','video'),('sound','Interface sounds','界面音效','audio')]:
        check=CheckBox(active=draft[key],size_hint_x=None,width=dp(36));check.bind(active=lambda w,v,k=key:draft.update({k:v}))
        field(lang(en,zh),check,page)
    volume=Slider(min=0,max=100,value=draft['volume'],step=1);volume.bind(value=lambda w,v:draft.update(volume=int(v)))
    field(lang('Interface volume','界面音量'),volume,'audio')
    bgm=Slider(min=0,max=100,value=draft['bgm_volume'],step=1);bgm.bind(value=lambda w,v:draft.update(bgm_volume=int(v)))
    field(lang('Background music volume','背景音乐音量'),bgm,'audio')
    music_note=Label(text=lang('Music pauses while StarCraft II is running and resumes when it closes.','启动星际2时暂停音乐，游戏关闭后继续播放。'),font_size=dp(13),halign='left')
    music_note.bind(size=lambda w,v:setattr(w,'text_size',v));field(lang('Battle music','战场音乐'),music_note,'audio')
    capturing=[None];hotkeys={}
    for key,en,zh in [('menu_hotkey','Menu · Esc always opens the menu','菜单 · Esc始终可用'),('inventory_hotkey','Inventory','背包'),('shop_hotkey','Shop','商店'),('console_hotkey','Console','控制台')]:
        hotkey=Button(text=draft[key].upper());button(hotkey);hotkeys[key]=hotkey
        field(lang(en,zh),hotkey,'hotkeys')
        def begin_capture(_,key=key):
            if capturing[0]:hotkeys[capturing[0]].text=draft[capturing[0]].upper()
            capturing[0]=key;hotkeys[key].text=lang('Press a shortcut…','请按快捷键…')
        hotkey.bind(on_release=begin_capture)
    def capture_key(_,key,scancode,text,modifiers):
        if not capturing[0]:return
        target=capturing[0]
        if key==27:
            if target=='menu_hotkey':draft[target]='escape'
            hotkeys[target].text=draft[target].upper();capturing[0]=None;return True
        from slay_console import key_name
        value=key_name(key,modifiers)
        if value:
            if value not in [draft[k] for k in hotkeys if k!=target]:
                draft[target]=value;hotkeys[target].text=value.upper();capturing[0]=None
            else:hotkeys[target].text=lang('Already assigned','此键已被占用')
        return True
    Window.bind(on_key_down=capture_key)
    help_button=Button(text=lang('Open Command Help','打开命令帮助'));button(help_button)
    help_button.bind(on_release=lambda *_:__import__('slay_console').open_help(manager))
    field(lang('Console documentation','控制台说明'),help_button,'console')
    console_button=Button(text=lang('Open Console','开启控制台'));button(console_button)
    def open_console(*_):
        pop.dismiss();Clock.schedule_once(lambda _:manager.slay_toggle_console(),0)
    console_button.bind(on_release=open_console);field(lang('Console & run log','控制台与运行日志'),console_button,'console')
    def mode_changed(*_):resolution.disabled=draft['window_mode']=='borderless'
    mode.bind(text=mode_changed);mode_changed()
    note=Label(text=lang('Borderless fullscreen uses your desktop resolution. These settings affect the launcher only.','无边框窗口全屏使用桌面分辨率；以上设置仅影响启动器。'),font_size=dp(12),size_hint_y=None,height=dp(42),halign='left')
    note.bind(size=lambda w,v:setattr(w,'text_size',v));root.add_widget(note)
    actions=BoxLayout(size_hint_y=None,height=dp(36),spacing=dp(8));root.add_widget(actions)
    pop=Popup(title=lang('Launcher Settings','启动器设置'),content=root,size_hint=(None,None));manager.slay_display_popup=pop
    def resize(*_):pop.size=(min(dp(900),Window.width*.92),min(dp(560),Window.height*.92))
    Window.bind(size=resize);resize()
    pop.bind(on_dismiss=lambda *_:Window.unbind(size=resize,on_key_down=capture_key))
    def action(text,callback):
        w=Button(text=text);button(w);w.bind(on_release=callback);actions.add_widget(w);return w
    def apply_draft(*_):
        before=dict(PREFERENCES)
        changed=any(before[k]!=draft[k] for k in ('resolution','window_mode'))
        try:apply(draft,manager)
        except Exception as exc:
            apply(before,manager)
            note.text=str(exc);return
        if not changed:save(PREFERENCES);pop.dismiss();return
        # A timed confirmation prevents an unsupported screen mode from trapping the user.
        confirm_body=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(10));panel(confirm_body,border=False)
        countdown=Label();confirm_body.add_widget(countdown)
        row=BoxLayout(size_hint_y=None,height=dp(36),spacing=dp(8));confirm_body.add_widget(row)
        confirm=Popup(title=lang('Keep display settings?','保留画面设置？'),content=confirm_body,size_hint=(.55,.3),auto_dismiss=False)
        remaining=[15];accepted=[False]
        def finish(keep):
            if keep:save(PREFERENCES);accepted[0]=True
            else:apply(before,manager)
            timer.cancel();confirm.dismiss()
            if keep:pop.dismiss()
        for en,zh,keep in [('Keep','保留',True),('Revert','恢复',False)]:
            w=Button(text=lang(en,zh));button(w);w.bind(on_release=lambda _,k=keep:finish(k));row.add_widget(w)
        def tick(_):
            countdown.text=lang('Reverting in %d seconds.','%d秒后恢复原设置。')%remaining[0]
            remaining[0]-=1
            if remaining[0]<0:finish(False)
        timer=Clock.schedule_interval(tick,1);tick(0);confirm.open()
        confirm.bind(on_dismiss=lambda *_:timer.cancel())
    action(lang('Apply','应用'),apply_draft)
    action(lang('Cancel','取消'),lambda *_:pop.dismiss())
    pop.open()

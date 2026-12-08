"""Space command menu, composed from original SC2 textures and live controls."""
from pathlib import Path
import os

from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, Ellipse, Line,RenderContext,BorderImage
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from slay_theme import ASSETS, palette, register_paint, installation_root
import json


def open_changelog(manager):
    from slay_expedition import lang
    from slay_theme import panel, button
    from slay_zhcn import LANGUAGE
    records = json.loads((ASSETS / 'changelog.json').read_text('utf-8'))
    body = BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(12))
    panel(body)
    scroll = ScrollView(do_scroll_x=False,bar_width=dp(4))
    content = BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(12),padding=dp(8))
    content.bind(minimum_height=content.setter('height'))
    sections = {}
    for record in records:
        version = record['version']
        section = BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(8))
        section.bind(minimum_height=section.setter('height'))
        heading = Button(text=version,size_hint_y=None,height=dp(48),font_size=dp(22),halign='left')
        button(heading)
        heading.font_size=dp(22)
        heading.bind(size=lambda w,v:setattr(w,'text_size',(v[0]-dp(20),v[1])))
        text = Label(text='\n'.join('• '+line for line in record['zh' if LANGUAGE=='zhCN' else 'en']),
                     size_hint_y=None,halign='left',valign='top',font_size=dp(16),line_height=1.2)
        text.bind(width=lambda w,v:setattr(w,'text_size',(v,None)),
                  texture_size=lambda w,v:setattr(w,'height',v[1]+dp(12)))
        section.add_widget(heading);content.add_widget(section)
        def toggle(_, section=section,heading=heading,text=text,version=version):
            if text.parent is section:
                section.remove_widget(text);heading.text='+  '+version
            else:
                section.add_widget(text);heading.text='−  '+version
        heading.bind(on_release=toggle);heading.text='+  '+version
        sections[version]=(heading,text,section)
    scroll.add_widget(content);body.add_widget(scroll)
    close=Button(text=lang('Close','关闭'),size_hint_y=None,height=dp(42));button(close);body.add_widget(close)
    popup=Popup(title=lang('Update History','更新日志'),content=body,size_hint=(.78,.78))
    close.bind(on_release=popup.dismiss)
    manager.slay_changelog_popup=popup;manager.slay_changelog_sections=sections
    popup.open()
    if records:sections[records[0]['version']][0].dispatch('on_release')
    return popup


def wiki_path():
    portable = Path(os.environ.get('SLAY_PORTABLE_ROOT', Path(__file__).parents[2]))
    candidates = (portable / 'Wiki/index.html',
                  installation_root() / 'Slay the StarCraft v1.3.0/Wiki/index.html')
    return next((p for p in candidates if p.is_file()), candidates[0])


def open_wiki(*_):
    from slay_expedition import lang
    path = wiki_path()
    if path.is_file():
        try:
            os.startfile(str(path))
            return
        except OSError:
            pass
    message = Label(text=lang('Place the offline Wiki folder beside the launcher.\n',
                             '请将离线 Wiki 文件夹放在启动器旁。\n') + str(path), halign='left')
    message.bind(size=lambda w, v: setattr(w, 'text_size', v))
    Popup(title='Wiki', content=message, size_hint=(.72, .32)).open()


def open_language(manager):
    from slay_expedition import lang
    from slay_zhcn import LANGUAGE, save_language
    from slay_theme import panel,button
    body=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(12));panel(body)
    status=Label(text=lang('Choose your language. Restart the launcher to apply.',
                           '选择界面语言，重启启动器后生效。'),font_size=dp(14),
                 size_hint_y=None,height=dp(52),halign='left',valign='middle')
    status.bind(width=lambda w,v:setattr(w,'text_size',(v,None)));body.add_widget(status)
    row=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(10));body.add_widget(row)
    pop=Popup(title=lang('Language / 语言','语言 / Language'),content=body,
              size_hint=(None,None),size=(min(dp(520),Window.width*.85),dp(250)))
    manager.slay_language_popup=pop
    selected=[LANGUAGE];buttons={}
    def choose(code):
        save_language(code);selected[0]=code
        for key,widget in buttons.items():widget.disabled=key==code
        status.text=lang('Saved. Restart the launcher to apply.','已保存，重启启动器后生效。')
    for code,caption in (('zhCN','简体中文'),('enUS','English')):
        widget=Button(text=caption,disabled=code==selected[0]);button(widget)
        widget.bind(on_release=lambda _,code=code:choose(code));row.add_widget(widget);buttons[code]=widget
    close=Button(text=lang('Close','关闭'),size_hint_y=None,height=dp(34));button(close)
    close.bind(on_release=pop.dismiss);body.add_widget(close);pop.open()


class MenuCommand(Button):
    """Floating menu text, with a small lit indicator instead of a large box."""
    def __init__(self, **kwargs):
        super().__init__(background_normal='', background_down='',
                         background_color=(0, 0, 0, 0), halign='left', **kwargs)
        self._slay_modern_button = True
        self.slay_sound = 'nav'
        self.hovered = False
        with self.canvas.before:
            self.light = Color(1, 1, 1, 1)
            self.marker = Rectangle()
            self.rule = Line(width=1)
        self.bind(pos=self.paint, size=self.paint, state=self.paint, disabled=self.paint)
        register_paint(self, self.paint)

    def paint(self, *_):
        active = self.hovered or self.state == 'down'
        p = palette()
        self.color = (1, 1, 1, 1) if active else p['accent']
        self.light.rgba = (*p['accent'][:3], .85 if active else .22)
        self.marker.pos = (self.x + dp(3), self.center_y - dp(3))
        self.marker.size = (dp(5), dp(5))
        self.rule.points = (self.x + dp(20), self.y + dp(3),
                            self.right - dp(12), self.y + dp(3))
        self.text_size = (self.width - dp(24), self.height)
        self.padding = (dp(20), 0)


def build_home(manager, native_load, open_settings):
    from slay_expedition import lang
    root = FloatLayout(pos_hint={'x': 0, 'y': 0})
    globe=RenderContext(use_parent_projection=True,use_parent_modelview=True)
    globe.shader.fs='''$HEADER$
uniform float rotation;
uniform vec3 atmosphere;
void main(void) {
    vec2 p=tex_coord0*2.0-1.0;
    float r2=dot(p,p);
    if(r2>=1.0){gl_FragColor=vec4(0.0);return;}
    vec3 normal=vec3(p,sqrt(1.0-r2));
    vec2 uv=vec2(fract(atan(normal.x,normal.z)/6.283185+rotation),0.5+asin(normal.y)/3.141593);
    vec3 surface=texture2D(texture0,uv).rgb;
    float daylight=max(0.0,dot(normal,normalize(vec3(-0.65,0.4,0.5))));
    float rim=pow(1.0-normal.z,4.0)*0.35;
    gl_FragColor=vec4(surface*(0.18+daylight*1.15)+atmosphere*rim,1.0-smoothstep(0.992,1.0,r2))*frag_color;
}'''
    globe['rotation']=.2;globe['atmosphere']=(.22,.48,.7)
    # Native planet portraits have transparent edges. Rotate sphere coordinates
    # within their circular surface instead of wrapping across those edges.
    portrait_shader=globe.shader.fs.replace(
        'vec2 uv=vec2(fract(atan(normal.x,normal.z)/6.283185+rotation),0.5+asin(normal.y)/3.141593);',
        'float angle=rotation*6.283185; float surface_x=normal.x*cos(angle)+normal.z*sin(angle); vec2 uv=vec2(0.5+surface_x*0.46,0.5+normal.y*0.46);')
    bodies=[]
    for filename,cx,cy,scale,speed,tint in (
        ('planetviewagria_diff.png',.455,.70,.085,.012,(.25,.58,.72)),
        ('planetviewredstone_diffuse.png',.505,.39,.13,.007,(.85,.38,.17)),
        ('planetviewkaldr_diffuse.png',.515,.89,.060,.010,(.38,.65,.9)),
        ('planetviewmonlyth_diffuse.png',.94,.145,.115,.005,(.7,.57,.34)),
        ('planetviewzerusgrass_diff.png',.75,.945,.067,.009,(.25,.62,.39)),
    ):
        context=RenderContext(use_parent_projection=True,use_parent_modelview=True)
        context.shader.fs=portrait_shader
        context['rotation']=len(bodies)*.19;context['atmosphere']=tint
        with context:
            Color(1,1,1,.80)
            surface=Rectangle(texture=CoreImage(str(ASSETS/'planets'/filename)).texture)
        bodies.append(dict(context=context,surface=surface,cx=cx,cy=cy,scale=scale,speed=speed))
    stars = CoreImage(str(ASSETS / 'mainmenustars.png')).texture
    dust = CoreImage(str(ASSETS / 'mainmenustardust.png')).texture
    with root.canvas.before:
        base = Color(1, 1, 1, 1); background = Rectangle()
        Color(.7, .79, 1, .9); starfield = Rectangle(texture=stars)
        haze_color = Color(.3, .45, .65, .38); haze = Rectangle(texture=dust)
        Color(1,1,1,1);root.canvas.before.add(globe)
        with globe:planet=Rectangle(texture=CoreImage(str(ASSETS/'planets/ui_screens_multiplayer_bg_planet_diff.png')).texture)
        rim_color = Color(.3, .7, 1, .18); rim = Line(width=dp(2))
        Color(.35,.6,.8,.055);orbits=[Line(width=dp(.6)),Line(width=dp(.6))]
        Color(1,1,1,1)
        for body in bodies:root.canvas.before.add(body['context'])

    logo_path = ASSETS / 'slay-starcraft-title-v1.png'
    if not logo_path.is_file():
        portable = Path(os.environ.get('SLAY_PORTABLE_ROOT', ASSETS.parent))
        logo_path = portable / 'Payload/slay_assets/slay-starcraft-title-v1.png'
    if logo_path.is_file():
        name = Image(source=str(logo_path),size_hint=(None,None),fit_mode='contain')
    else:
        name = Label(text=lang('StarCraft: Slay the StarCraft', '星际争霸：杀戮之星际尖塔'),
                     size_hint=(None,None),font_size=dp(26),halign='center')
    manager.slay_home_logo=name
    subtitle = Label(text=lang('A new frontier awaits', '向新的星区进发'), font_size=dp(13),
                     halign='center', size_hint=(None, None))
    root.add_widget(name); root.add_widget(subtitle)
    commands = {}
    callbacks = (
        ('new', lang('Start Adventure', '开始冒险'), lambda *_: manager.screens.switch_screens(manager.slay_setup_tab)),
        ('load', lang('Load Journey', '读取旅程'), lambda *_: native_load.dispatch('on_release')),
        ('changelog',lang('Update History','更新日志'),lambda *_:open_changelog(manager)),
        ('language', lang('Language / 语言', '语言 / Language'), lambda *_:open_language(manager)),
        ('credits', lang('Credits', '制作'), manager.slay_credits_callback),
        ('options', lang('Options', '设置 / 选项'), lambda *_: open_settings(manager)),
        ('wiki', 'Wiki', open_wiki),
        ('exit', lang('Exit', '退出'), lambda *_: manager.stop()),
    )
    for key, text, callback in callbacks:
        command = MenuCommand(text=text, size_hint=(None, None), font_size=dp(20 if key in ('new', 'exit') else 16))
        command.bind(on_release=callback); root.add_widget(command); commands[key] = command
    manager.slay_home_commands = commands

    frame = BoxLayout(orientation='vertical', padding=dp(22), spacing=dp(12), size_hint=(None, None))
    with frame.canvas.before:
        frame_fill = Color(.01, .025, .04, .88); frame_bg = Rectangle()
        bevel_color = Color(1, 1, 1, 1); bevel = Line(width=dp(4), close=True)
        edge_color = Color(1, 1, 1, 1); edge = Line(width=dp(1), close=True)
        rail = Line(width=dp(2))
        mechanical_color=Color(1,1,1,1)
        mechanical=BorderImage(texture=CoreImage(str(ASSETS/'ui_battlenet_glues_pageassets_dialogstandardborder_noglow.png')).texture,border=(20,24,20,24))
    heading = Label(text=lang('PREFACE', '前言'), size_hint_y=None, height=dp(28),
                    font_size=dp(19), halign='left')
    heading.bind(size=lambda w, v: setattr(w, 'text_size', v)); frame.add_widget(heading)
    scroll = ScrollView(do_scroll_x=False, bar_width=dp(3), scroll_type=['bars', 'content'],size_hint_y=1)
    preface = Label(text=manager.slay_briefing_text, markup=True, size_hint_y=None,
                    halign='left', valign='top', font_size=dp(13), line_height=1.22)
    preface.bind(width=lambda w,v:setattr(w,'text_size',(v,None)), texture_size=lambda w,v:setattr(w,'height',v[1]+dp(12)))
    from slay_text import bind_wrap
    bind_wrap(preface)
    scroll.add_widget(preface); frame.add_widget(scroll); root.add_widget(frame)
    manager.slay_home_preface = preface

    def cover(rect, texture):
        scale = max(root.width / texture.width, root.height / texture.height)
        rect.size = (texture.width * scale, texture.height * scale)
        rect.pos = (root.center_x - rect.size[0] / 2, root.center_y - rect.size[1] / 2)

    def layout(*_):
        x, y, w, h = *root.pos, *root.size
        background.pos = root.pos; background.size = root.size
        cover(starfield, stars); cover(haze, dust)
        diameter = max(h * 1.25, w * .62)
        planet.pos = (x - diameter * .26, y - diameter * .57); planet.size = (diameter, diameter)
        rim.circle = (planet.pos[0] + diameter / 2, planet.pos[1] + diameter / 2, diameter / 2)
        for body in bodies:
            side=h*body['scale'];body['surface'].size=(side,side)
            body['surface'].pos=(x+w*body['cx']-side/2,y+h*body['cy']-side/2)
        orbits[0].ellipse=(x+w*.27,y+h*.19,w*.72,h*.65)
        orbits[1].ellipse=(x+w*.38,y+h*.11,w*.58,h*.81)
        left = x + max(dp(28), w * .09)
        axis=left+w*.18+dp(4)
        name.size=(w*.40,h*.28);name.pos=(axis-name.width/2,y+h*.84-name.height/2)
        subtitle.size=(w*.36,dp(26));subtitle.center_x=name.center_x;subtitle.y=y+h*.665;subtitle.text_size=subtitle.size
        for key, level in (('new', .60), ('load', .51)):
            commands[key].pos = (left, y + h * level); commands[key].size = (w * .36, dp(48))
        for index, key in enumerate(('changelog','language', 'credits', 'options', 'wiki')):
            commands[key].pos = (left, y + dp(38) + (4 - index) * dp(40))
            commands[key].size = (w * .36, dp(36))
        frame.pos = (x + w * .57, y + h * .23); frame.size = (w * .37, h * .64)
        fx, fy, fw, fh = *frame.pos, *frame.size
        points = (fx, fy, fx + fw - dp(15), fy, fx + fw, fy + dp(15),
                  fx + fw, fy + fh, fx + dp(15), fy + fh, fx, fy + fh - dp(15))
        frame_bg.pos = (fx + dp(3), fy + dp(3)); frame_bg.size = (fw - dp(6), fh - dp(6))
        bevel.points = points; edge.points = points
        mechanical.pos=frame.pos;mechanical.size=frame.size
        rail.points = (fx + dp(18), fy + fh + dp(9), fx + fw * .63, fy + fh + dp(9))
        commands['exit'].pos = (x + w * .67, y + h * .10)
        commands['exit'].size = (w * .26, dp(44))

    def paint():
        p = palette(); base.rgba = p['base']; haze_color.rgba = (*p['accent'][:3], .32)
        rim_color.rgba = (*p['accent'][:3], .20)
        frame_fill.rgba = (*p['base'][:3], .94)
        bevel_color.rgba = (0,0,0,0); edge_color.rgba = (0,0,0,0)
        mechanical_color.rgba=(*p['accent'][:3],1)
        heading.color=p['accent'];name.color=(1,1,1,1);subtitle.color=preface.color=p['text']
        scroll.bar_color=p['accent']
        globe['atmosphere']=tuple(p['accent'][:3])
        rim_color.rgba=(0,0,0,0)
    register_paint(root, paint)
    root.bind(pos=layout, size=layout); frame.bind(pos=layout, size=layout); layout()

    def hover(_, pos):
        visible = root.get_root_window() is not None and manager.screens.current == getattr(getattr(manager, 'slay_home_tab', None), 'text', '')
        for command in commands.values():
            active = visible and command.collide_point(*command.to_widget(*pos))
            if active != command.hovered: command.hovered = active; command.paint()
    Window.bind(mouse_pos=hover)
    def rotate(dt):
        from slay_display import PREFERENCES
        if PREFERENCES['effects'] and root.get_root_window() is not None and manager.screens.current==getattr(getattr(manager,'slay_home_tab',None),'text',''):
            globe['rotation']=(globe['rotation']+dt*.006)%1
            for body in bodies:body['context']['rotation']=(body['context']['rotation']+dt*body['speed'])%1
    animation=Clock.schedule_interval(rotate,1/30)
    manager.bind(on_stop=lambda *_:animation.cancel())
    manager.slay_home_globe=globe
    manager.slay_home_planets=bodies
    return root

"""Read-only battle briefing. The existing launch callback remains authoritative."""
from collections import Counter
import time
import re


def battle_events(s, ctx, mid):
    from slay_events import effect_history
    result = []
    for row in effect_history(s, ctx):
        life = row.get('lifetime')
        if life not in ('permanent', 'temporary'):
            continue
        if life == 'temporary' and int(row.get('remaining', 0)) <= 0:
            continue
        if row.get('mission_id') is not None and int(row['mission_id']) != mid:
            continue
        effect = row.get('effect', row.get('id', ''))
        if effect not in s.EFFECT_BANK_BITS and row.get('affects_battle') is not True:
            continue
        result.append(dict(row))
    return result


def checkpoint_rows(s, ctx, mid):
    from worlds.sc2.locations import DEFAULT_LOCATION_LIST, LocationType
    from slay_zhcn import tr
    lookup = {loc.code: loc for loc in DEFAULT_LOCATION_LIST if loc.code is not None}
    groups = [[], [], []]
    try:
        ids = list(ctx.locations_for_mission_id(mid))
    except KeyError:
        return groups
    for ident in sorted(set(ids)):
        data = lookup.get(ident)
        if data is None:
            name = ctx.location_names.lookup_in_game(ident)
            kind = LocationType.EXTRA
        else:
            name, kind = data.name, data.type
        group = 0 if kind in (LocationType.VICTORY, LocationType.VICTORY_CACHE) else 2 if kind in (LocationType.CHALLENGE, LocationType.MASTERY) else 1
        objective = name.split(': ', 1)[-1]
        reward = s.exact_item_for_location(ctx, ident)
        if reward in s._item_table() or str(reward).startswith('PROGRESSION::'):
            reward = s.shop_entry_display_name(reward)
        groups[group].append(dict(id=ident, objective=tr(objective), reward=tr(str(reward)),
                                  checked=ident in ctx.checked_locations, type=kind.name))
    return groups


def mission_model(ctx, mid):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_zhcn import tr
    from slay_expedition import records, lang
    import slay_adventure_gear as gear
    from slay_gear_rules import sources, mission_snapshot
    from slay_battle_potions import is_combat
    from slay_performance import read_scope
    with read_scope(ctx):
        data = dict(s.node(ctx, mid) or {})
        inventory = records(s, ctx).get('gear', {})
        snapshot = mission_snapshot(s, ctx, mid)
        active = snapshot['sources'] if snapshot is not None else sources(s, ctx, mid)
        active_names = {entry['name'] for entry in active}
        disabled = set(__import__('slay_run_options').disabled_items(s, ctx))
        equipment = []
        for prefix, effects in ((gear.RELIC, inventory.get('relics', [])),
                                (gear.POTION, list(inventory.get('pending', [])) + list(inventory.get('potions', [])) +
                                 [gear.split(entry['name'])[1] for entry in active if entry['name'].startswith(gear.POTION) and gear.split(entry['name'])[1] not in inventory.get('pending', [])])):
            for effect, count in Counter(effects).items():
                if prefix == gear.POTION and is_combat(effect):
                    continue
                name = prefix + effect
                entry = gear.catalog_entry(name)
                if not entry:
                    continue
                status = lang('Active this battle', '本关生效') if name in active_names else lang('Disabled', '本关停用') if name in disabled else lang('Not prepared', '未准备') if prefix == gear.POTION and effect not in inventory.get('pending', []) else lang('Not applicable', '不适用于本关')
                equipment.append(dict(name=tr(s.shop_entry_display_name(name)), description=tr(gear.effect_description(s, name)),
                                      icon=entry.get('icon', ''), status=status, count=count, kind=prefix))
        from slay_gear_rules import economy_relic_mask
        economy=economy_relic_mask(s,ctx,mid,active)
        def effects(names):
            return [dict(id=name, name=tr(s.EFFECT_DISPLAY_NAMES.get(name, name)),
                         description=(lang(*gear.ECONOMY_DESCRIPTIONS[name]) if economy & gear.ECONOMY_RELIC_BITS.get(name,0)
                                      else tr(s.EFFECT_DESCRIPTIONS.get(name, ''))),
                         severity=int(s.GOLDEN_GOOSE_MUTATIONS.get(name, 0)),
                         icon=__import__('slay_assets_resolver').effect_icon(name)) for name in names]
        base=(300,300,400,500,500)[max(0,min(4,int(data.get('mission_pool',0))))]
        severity=int(data.get('mutation_value',sum(s.GOLDEN_GOOSE_MUTATIONS.get(e,0) for e in data.get('mutators',[]))))
        factor=25*severity
        name=re.sub(r'\s*[（(](?:Terran|Zerg|Protoss|人类|异虫|星灵)[)）]\s*$','',tr(data.get('mission_name','')),flags=re.IGNORECASE)
        return dict(mid=mid, node=data, name=name,
                    credits=dict(base=base,severity=severity,factor=factor,adjustment=int(data.get('credit_reward',0))-base-factor),
                    mutations=effects(s._effective_mutations(ctx, mid)),
                    blessings=effects(s._effective_blessings(ctx, mid)), equipment=equipment,
                    events=battle_events(s, ctx, mid), checkpoints=checkpoint_rows(s, ctx, mid))


def rotating_planet(source):
    from kivy.uix.widget import Widget
    from kivy.graphics import RenderContext, Rectangle, Color, Line
    from kivy.clock import Clock
    from kivy.metrics import dp
    from slay_theme import effects_enabled
    from slay_command_ui import texture

    class Planet(Widget):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.canvas = RenderContext(use_parent_projection=True, use_parent_modelview=True)
            self.canvas.shader.fs = '''$HEADER$
uniform float spinAngle;
void main(void) {
    vec2 p=vec2(tex_coord0.x*2.0-1.0,1.0-tex_coord0.y*2.0);
    float rr=dot(p,p);
    if(rr>1.0){gl_FragColor=vec4(0.0);return;}
    vec3 n=vec3(p,sqrt(max(0.0,1.0-rr)));
    float c=cos(spinAngle),s=sin(spinAngle);
    vec3 turning=vec3(c*n.x+s*n.z,n.y,-s*n.x+c*n.z);
    vec2 uv=vec2(.5+.34*turning.x,.5-.39*turning.y);
    vec3 rock=texture2D(texture0,uv).rgb;
    float light=max(0.0,dot(n,normalize(vec3(-.8,.4,1.0))));
    float rim=pow(1.0-n.z,3.5);
    vec3 color=rock*(.40+.70*light)+vec3(.04,.13,.20)*rim;
    float edge=1.0-smoothstep(.982,1.0,rr);
    gl_FragColor=vec4(color,edge)*frag_color;
}'''
            self.shader_ok = bool(self.canvas.shader.success)
            if not self.shader_ok:
                self.canvas.shader.fs = '$HEADER$\nvoid main(void){gl_FragColor=frag_color*texture2D(texture0,tex_coord0);}'
            with self.canvas:
                Color(1, 1, 1, 1)
                self.disc = Rectangle(texture=texture(source))
            with self.canvas.before:
                self.orbits = []
                for scale, alpha in ((1.12, .40), (1.25, .18)):
                    Color(.30, .55, .69, alpha)
                    self.orbits.append((scale, Line(width=.7)))
            self.canvas['spinAngle'] = 0.0
            self.started = time.monotonic()
            self.bind(pos=self.layout, size=self.layout)
            self.layout()
            self.animation = Clock.schedule_interval(self.tick, 1 / 30) if effects_enabled() and self.shader_ok else None

        def layout(self, *_):
            side = max(1, min((self.width - dp(48)) * .82, self.height - dp(55), dp(310)))
            self.disc.pos = (self.center_x - side / 2, self.center_y - side / 2)
            self.disc.size = (side, side)
            import math
            for scale, line in self.orbits:
                points = []
                for i in range(97):
                    a = i * math.tau / 96
                    x, y = math.cos(a)*side*scale/2, math.sin(a)*side*scale*.68/2
                    points.extend((self.center_x+x*.906-y*.423, self.center_y+x*.423+y*.906))
                line.points = points

        def tick(self, _):
            self.canvas['spinAngle'] = (time.monotonic() - self.started) / 22

        def stop(self):
            if self.animation:
                self.animation.cancel()
                self.animation = None

    return Planet()


def open_briefing(manager, mid, launch):
    from worlds.sc2 import slay_the_starcraft as s
    from worlds.sc2.mission_tables import lookup_id_to_mission
    from slay_expedition import lang
    from slay_zhcn import tr
    from slay_command_ui import label, control, texture, planet_source
    from slay_theme import panel, palette, ASSETS
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.modalview import ModalView
    from kivy.graphics import Color, Rectangle, Line
    from kivy.uix.image import Image
    from kivy.metrics import dp
    from kivy.utils import escape_markup
    from kivy.core.window import Window
    from kivy.clock import Clock
    current = getattr(manager, 'slay_briefing_popup', None)
    if current is not None and current._is_open:
        return current
    model = mission_model(manager.ctx, mid)
    ink=(.87,.93,.97,1);muted=(.64,.74,.80,1);cyan=(.45,.85,1,1);gold=(.94,.75,.45,1)
    def flat(widget, fill=(.04,.10,.15,.96), edge=None, rail=None):
        with widget.canvas.before:
            Color(*fill);rect=Rectangle(pos=widget.pos,size=widget.size)
            Color(*(edge or (0,0,0,0)));border=Line(rectangle=(*widget.pos,*widget.size),width=.7)
            Color(*(rail or (0,0,0,0)));stripe=Rectangle(pos=widget.pos,size=(dp(2),widget.height))
        def update(*_):
            rect.pos=widget.pos;rect.size=widget.size;border.rectangle=(*widget.pos,*widget.size)
            stripe.pos=widget.pos;stripe.size=(dp(2),widget.height)
        widget.bind(pos=update,size=update);return widget
    def rule():
        return flat(BoxLayout(size_hint_y=None,height=dp(1)),(.18,.31,.39,1))
    def action(text,callback,variant='normal',**kw):
        b=control(text,callback,**kw);b.canvas.before.clear()
        b.slay_variant='brief-'+variant
        with b.canvas.before:
            fill=Color(0,0,0,0);rect=Rectangle(pos=b.pos,size=b.size)
            border=Color(0,0,0,0);edge=Line(rectangle=(*b.pos,*b.size),width=.8)
            accent=Color(0,0,0,0);underline=Rectangle(pos=b.pos,size=(b.width,dp(2)))
        def paint(*_):
            active=getattr(b,'slay_active',False);hot=getattr(b,'_slay_hover',False) or getattr(b,'focus',False) or b.state=='down'
            rect.pos=b.pos;rect.size=b.size;edge.rectangle=(*b.pos,*b.size);underline.pos=b.pos;underline.size=(b.width,dp(2))
            if variant=='tab':
                fill.rgba=(0,0,0,0);border.rgba=(0,0,0,0);accent.rgba=cyan if active or hot else (0,0,0,0);b.color=cyan if active else muted
            else:
                fill.rgba=(.29,.20,.10,1) if variant=='primary' else (.06,.12,.18,1)
                border.rgba=gold if variant=='primary' else cyan if hot else (.29,.43,.52,1)
                accent.rgba=(0,0,0,0);b.color=(1,.94,.80,1) if variant=='primary' else ink
            if b.disabled:b.color=(*b.color[:3],.4)
        b._slay_button_paint=paint;b.bind(pos=paint,size=paint,state=paint,disabled=paint,focus=paint);paint()
        return b
    root=BoxLayout(orientation='vertical')
    panel(root,'ui_screens_zeratul_prologue_starfield_generic_diff.png',border=False)
    header=flat(BoxLayout(padding=[dp(26),dp(10)],size_hint_y=None,height=dp(62)),(.027,.065,.10,.98))
    brand=BoxLayout(orientation='vertical')
    brand.add_widget(label(lang('Slay the StarCraft','星际尖塔'),font_size=dp(19),halign='left'))
    brand_en=label('',font_name='SC2Display',font_size=dp(10),halign='left',color=muted)
    brand_en.text='Slay the StarCraft';brand.add_widget(brand_en)
    header.add_widget(brand);root.add_widget(header);root.add_widget(rule())
    body=BoxLayout();root.add_widget(body)
    left=BoxLayout(orientation='vertical',padding=[dp(28),dp(24)],spacing=dp(9),size_hint_x=.45)
    body.add_widget(left);node=model['node'];mission=lookup_id_to_mission[mid]
    from slay_gear_rules import launch_mission
    race=launch_mission(manager.ctx,mid).race.name.lower()
    from slay_expedition import DIFFICULTY_ACT_TITLES
    act=int(node.get('act',0));actname=lang(*DIFFICULTY_ACT_TITLES[act-1]) if 1<=act<=len(DIFFICULTY_ACT_TITLES) else lang('Mission route','任务航线')
    location=label(actname+' / '+lang('Layer ','第')+str(node.get('act_floor',node.get('layer',0)))+lang('','层'),font_size=dp(12),size_hint_y=None,height=dp(24),halign='left',color=muted)
    left.add_widget(location)
    planet=rotating_planet(planet_source(mission.mission_name));left.add_widget(planet)
    left.add_widget(rule())
    mission_label=label(escape_markup(model['name']),font_size=dp(27),size_hint_y=None,height=dp(45),halign='left');left.add_widget(mission_label)
    english=label(escape_markup(mission.get_short_name()),font_name='SC2Display',font_size=dp(12),color=muted,size_hint_y=None,height=dp(20),halign='left');english.text=escape_markup(mission.get_short_name()) if model['name']!=mission.get_short_name() else '';left.add_widget(english)
    kind=lang('Boss battle','BOSS战斗') if node.get('boss') or node.get('act')==4 else lang('High-risk battle','高危战斗') if node.get('high_risk') else lang('Battle','普通战斗')
    chips=BoxLayout(size_hint_y=None,height=dp(58),spacing=dp(10));left.add_widget(chips)
    for title,value in ((lang('Playable race','我方种族'),tr(race.title())),(lang('Mission type','任务类型'),kind)):
        chip=flat(BoxLayout(orientation='vertical',padding=dp(9)),(.035,.09,.14,.9),(.19,.32,.40,1))
        chip.add_widget(label(value,font_size=dp(14),halign='left'));chip.add_widget(label(title,font_size=dp(11),color=muted,halign='left'));chips.add_widget(chip)
    right=flat(BoxLayout(orientation='vertical',spacing=dp(10),padding=[dp(25),dp(24)],size_hint_x=.55),(.025,.065,.10,.97),rail=(.16,.28,.36,1));body.add_widget(right)
    difficulty=node.get('mission_difficulty','')
    difficulty={'starter':lang('Starter','入门'),'easy':lang('Easy','简单'),'medium':lang('Medium','中等'),'hard':lang('Hard','困难'),'very_hard':lang('Very Hard','极难')}.get(difficulty,tr(str(difficulty)))
    right.add_widget(label(lang('Mission difficulty: ','关卡难度：')+difficulty,font_size=dp(12),size_hint_y=None,height=dp(24),halign='left',color=muted))
    right.add_widget(rule())
    reward=BoxLayout(size_hint_y=None,height=dp(48),spacing=dp(14));right.add_widget(reward)
    money=BoxLayout(orientation='vertical',size_hint_x=.55)
    money.add_widget(label(str(node.get('credit_reward',0)),font_name='SC2Display',font_size=dp(25),color=(.96,.86,.63,1),halign='left'))
    money.add_widget(label(lang('Victory credits','胜利军费'),font_size=dp(11),color=muted,halign='left'));reward.add_widget(money)
    breakdown=model['credits']
    details=lang('Base credits: ','基础军费：')+str(breakdown['base'])+'\n'+lang('Mutation severity bonus: ','因子严重度军费：')+str(breakdown['severity'])+' × 25 = '+str(breakdown['factor'])
    if breakdown['adjustment']:
        details+='\n'+lang('Other adjustments: ','其他加成/调整：')+f"{breakdown['adjustment']:+d}"
        reward.height=dp(66)
    reward.add_widget(label(details,font_size=dp(12),color=muted,halign='right'))
    right.add_widget(rule())
    tabs=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(14));right.add_widget(tabs)
    right.add_widget(rule())
    scroll=ScrollView(do_scroll_x=False,bar_width=dp(3))
    content=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(9));content.bind(minimum_height=content.setter('height'));scroll.add_widget(content);right.add_widget(scroll)
    footer=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(10));right.add_widget(footer)
    pop=ModalView(size_hint=(None,None),size=(min(Window.width*.96,dp(1320)),min(Window.height*.94,dp(900))),auto_dismiss=False,background='',background_color=(0,0,0,0),overlay_color=(0,0,0,.65));pop.add_widget(root)
    pop.slay_briefing_model = model
    pop.slay_planet = planet
    pop.slay_tab_buttons = {}
    pop.slay_launch_requested = False

    def heading(text):
        content.add_widget(label(text, font_size=dp(16), size_hint_y=None, height=dp(30), halign='left', color=palette()['accent']))

    def row(title, description='', status='', icon='', tone=None):
        card = BoxLayout(orientation='horizontal', padding=dp(11), spacing=dp(10), size_hint_y=None)
        flat(card,(.065,.15,.215,.56),rail=tone or (.34,.50,.60,1))
        if icon:
            image = Image(texture=texture(ASSETS / icon), size_hint=(None, None), size=(dp(34), dp(34)),pos_hint={'top':1})
            card.add_widget(image)
        lines = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(5))
        lines.bind(minimum_height=lines.setter('height'))
        line = label('[b]' + escape_markup(str(title)) + '[/b]' + ('\n[color=86B3C9]' + escape_markup(str(status)) + '[/color]' if status else ''), auto_height=True, size_hint_y=None, halign='left', valign='top', font_size=dp(13))
        line.bind(texture_size=lambda w, v: setattr(w, 'height', v[1] + dp(4)))
        lines.add_widget(line)
        if description:
            detail = label(escape_markup(str(description)), auto_height=True, size_hint_y=None, halign='left', valign='top', font_size=dp(12),color=(.68,.78,.84,1))
            detail.bind(texture_size=lambda w, v: setattr(w, 'height', v[1] + dp(4)))
            lines.add_widget(detail)
        lines.bind(height=lambda w, v: setattr(card, 'height', v + dp(22)))
        card.add_widget(lines)
        content.add_widget(card)

    def show(tab):
        content.clear_widgets()
        for key, button in pop.slay_tab_buttons.items():
            button.slay_active = key == tab
            button._slay_button_paint()
        if tab == 'intel':
            for key, title in (('mutations', lang('Mutations', '本关因子')), ('blessings', lang('Blessings', '本关祝福'))):
                heading(title + '  ' + str(len(model[key])))
                for item in model[key]:
                    row(item['name'], item['description'], lang('Severity ', '严重度 ') + str(item['severity']) if key == 'mutations' else lang('Blessing','祝福'),item['icon'],(.96,.60,.50,1) if key=='mutations' else (.54,.86,.68,1))
                if not model[key]:
                    row(lang('None', '无'))
        elif tab == 'equipment':
            from slay_adventure_gear import RELIC, POTION
            for prefix, title in ((RELIC, lang('Owned relics', '已拥有遗物')), (POTION, lang('Supplies', '物资'))):
                items = [item for item in model['equipment'] if item['kind'] == prefix]
                heading(title + '  ' + str(len(items)))
                for item in items:
                    row(item['name'], item['description'], item['status'] + (' ×' + str(item['count']) if item['count'] > 1 else ''), item['icon'])
                if not items:
                    row(lang('None', '无'))
        elif tab == 'events':
            heading(lang('Effects affecting this battle', '影响本关战斗的事件效果'))
            for item in model['events']:
                description = item.get('description') or s.EFFECT_DESCRIPTIONS.get(item.get('effect', item.get('id')), '')
                if isinstance(description, dict):
                    description = lang(description.get('enUS', description.get('en', '')), description.get('zhCN', description.get('zh', '')))
                row(item.get('event', ''), tr(str(description)), lang('Remaining battles: ', '剩余战斗：') + str(item['remaining']) if item.get('lifetime') == 'temporary' else lang('Permanent', '持续生效'))
            if not model['events']:
                row(lang('No event effects affect this battle.', '当前没有影响本关战斗的事件效果。'))
        else:
            for title, checks in zip((lang('Main objectives', '主要目标'), lang('Secondary objectives', '次要目标'), lang('Mastery / Challenge objectives', '精通/挑战目标')), model['checkpoints']):
                heading(title + '  ' + str(len(checks)))
                for check in checks:
                    row(check['objective'], lang('Checkpoint reward: ', '检查点奖励：') + check['reward'], lang('Completed', '已完成') if check['checked'] else lang('Uncompleted', '未完成'))
                if not checks:
                    row(lang('No checkpoints in this category.', '此类没有检查点。'))
        scroll.scroll_y = 1
        from slay_theme import effects_enabled
        from kivy.animation import Animation
        Animation.cancel_all(content,'opacity')
        content.opacity=.55 if effects_enabled() else 1
        if effects_enabled():Animation(opacity=1,duration=.12).start(content)

    for key, title in (('intel', lang('Intel', '任务情报')), ('equipment', lang('Equipment', '遗物与物资')), ('events', lang('Events', '事件效果')), ('checkpoints', lang('Checkpoints', '检查点奖励'))):
        button = action(title, lambda _, key=key: show(key), 'tab')
        pop.slay_tab_buttons[key] = button
        tabs.add_widget(button)
    footer.add_widget(action(lang('Back', '返回航线'), lambda *_: pop.dismiss(),size_hint_x=.3))

    def start(*_):
        if pop.slay_launch_requested:
            return
        if manager.launching or not s.can_launch(manager.ctx, mid):
            pop.dismiss()
            from slay_command_ui import route_notice
            Clock.schedule_once(lambda _: route_notice(manager, mid), .25)
            return
        pop.slay_launch_requested = True
        pop.slay_launch_button.disabled = True
        def removed(*_):
            if pop in Window.children:
                return
            Window.unbind(children=removed)
            if not manager.launching and s.can_launch(manager.ctx, mid):
                launch()
        Window.bind(children=removed)
        pop.dismiss()
        removed()

    pop.slay_launch_button = action(lang('Start Mission', '开始任务'), start,'primary',size_hint_x=.7)
    pop.slay_launch_button.slay_primary = True
    pop.slay_launch_button._slay_button_paint()
    footer.add_widget(pop.slay_launch_button)
    def layout(*_):
        narrow=root.width<dp(850)
        body.orientation='vertical' if narrow else 'horizontal'
        left.size_hint_x=1 if narrow else .45;right.size_hint_x=1 if narrow else .55
        left.size_hint_y=None if narrow else 1
        left.height=dp(170) if narrow else left.height
        for w,height in ((location,24),(mission_label,45),(english,20 if english.text else 0),(chips,58)):
            w.height=0 if narrow else dp(height);w.opacity=0 if narrow else 1
        left.spacing=0 if narrow else dp(9)
        left.padding=[dp(20),dp(5)] if narrow else [dp(28),dp(24)]
    root.bind(width=layout);layout()
    def window_size(window=None,size=None):
        width,height=size if isinstance(size,(tuple,list)) else Window.size
        pop.size=(min(width*.96,dp(1320)),min(height*.94,dp(900)))
    def resized(window,width,height):
        window_size(window,(width,height))
    Window.bind(size=window_size,on_resize=resized)
    def dismissed(*_):
        Window.unbind(size=window_size,on_resize=resized)
        planet.stop()
        if getattr(manager, 'slay_briefing_popup', None) is pop:
            manager.slay_briefing_popup = None
        manager._slay_end_modal()
    pop.bind(on_dismiss=dismissed)
    manager.slay_briefing_popup = pop
    manager._slay_begin_modal()
    show('intel')
    pop.open()
    return pop

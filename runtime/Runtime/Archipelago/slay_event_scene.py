"""Illustrated encounter scenes with keyboard choices and isolated text links."""
import copy
from pathlib import Path
from kivy.metrics import dp
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.graphics import Color,Mesh,Line
from kivy.uix.behaviors import FocusBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget
from kivy.core.window import Window
from kivy.utils import escape_markup

GOLD=(.88,.76,.47,1);INK=(.89,.89,.85,1);MUTED=(.65,.72,.73,1)
GREEN='94D8B6';RED='EE9E94';COST='E9C987';BLUE='7ACEEA';LIME='C4D96C'

def link(text,key,color=GREEN):return '[ref='+key+'][color='+color+'][u]'+escape_markup(text)+'[/u][/color][/ref]'

def _item_link(s,name,default_color=GREEN):
    from slay_zhcn import tr
    title=tr(s.shop_entry_display_name(name))
    color=LIME if str(name).startswith('relic::') else GREEN if str(name).startswith('potion::') else default_color
    return link(title,'item:'+name,color)

def option_markup(option,ctx=None):
    from slay_events import lang,effect
    from worlds.sc2 import slay_the_starcraft as s
    from slay_zhcn import tr
    if option.get('reward_items'):
        def item(n):return link(tr(s.shop_entry_display_name(n)),'item:'+n,BLUE if n in option.get('units',[]) or n in option.get('requires_units',[]) else GREEN)
        units=option.get('units',[]);techs=[n for n in option['reward_items'] if n not in units]
        lines=[lang('Units: ','获得单位：')+'，'.join(item(n) for n in units)]
        if techs:lines.append(lang('Technologies: ','单位科技：')+'，'.join(item(n) for n in techs))
        if option.get('requires_units'):lines.append(lang('Requires: ','需要：')+'，'.join(item(n) for n in option['requires_units']))
        if ctx is not None:
            _,duplicates,credits=__import__('slay_event_rewards').preview(s,ctx,option)
            if duplicates:lines.append('[color='+COST+']'+lang('Owned rewards: +','已有奖励折算：+')+str(credits)+lang(' credits','军费')+'[/color]')
        return '\n'.join(lines)
    if any(e.get('id')=='snake_enemy' for e in option.get('effects',[])) and int(option.get('gain',0))==1000:
        return '[color='+COST+']'+lang('Gain 1000 credits','获得 1000 军费')+'[/color]\n'+lang('Enemies: ','敌人：')+'[color='+RED+']'+lang('permanent +5% life, damage and armor.','生命值、伤害、护甲永久+5%。')+'[/color]'
    if option.get('event_relic')=='snake_bite':
        return lang('Gain event relic: ','获得事件遗物：')+link(lang('Snake Bite!?','蛇咬!?'),'item:relic::snake_bite',LIME)+'\n'+lang('Select All Army also selects workers.','选择所有部队也会选中工人。')+'\n[color='+GREEN+']'+lang('Your units: +5% attack speed, +15% damage.','你的单位：攻击速度+5%，伤害+15%。')+'[/color]'
    lines=[]
    cost=int(option.get('cost',0))
    if cost:lines.append(lang('Pay ','支付 ')+'[color='+COST+']'+str(cost)+lang(' credits',' 军费')+'[/color]')
    if option.get('optional_cost'):
        lines.append(lang(f"Pay {option['optional_cost']} credits (or enemy mutation if short)","支付 ")+'[color='+COST+']'+str(option['optional_cost'])+lang(' credits',' 军费')+'[/color]'+lang(' (else enemy mutation next battle)','（不足则下场战斗敌方附加 1 个突变）'))
    if option.get('debt'):
        lines.append('[color='+RED+']'+lang(f"Debt: forfeit {option['debt']} future credits",f"背负债务：后续收入扣还 {option['debt']} 军费")+'[/color]')
    if option.get('discard_locked_unit'):
        t=option.get('discard_target')
        unit_str=_item_link(s,t,BLUE) if t else lang('1 random unit','1 个随机单位')
        lines.append('[color='+RED+']'+lang('Remove unit: ','从你的部队中移除：')+'[/color]'+unit_str)
    if option.get('discard'):
        names={'unit':('unit','单位'),'upgrade':('technology','科技'),'potion':('consumable','消耗品'),'relic':('relic','遗物')}
        en,zh=names[option['discard']]
        lines.append('[color='+RED+']'+lang('Lose 1 random '+en,'随机失去 1 项'+zh)+'[/color]')
        if option.get('lost_name'):
            from slay_adventure_gear import POTION,RELIC
            nm=({'potion':POTION,'relic':RELIC}.get(option['discard'],'')+option['lost_name'])
            lines.append(lang('Lost: ','已失去：')+_item_link(s,nm,RED))
    if option.get('discard_any'):
        lines.append('[color='+RED+']'+lang('Lose 1 random technology or consumable','随机失去 1 项科技或消耗品')+'[/color]')
        if option.get('lost_name'):
            from slay_adventure_gear import POTION,RELIC
            nm=({'potion':POTION,'relic':RELIC}.get(option.get('lost_kind'),'')+option['lost_name'])
            lines.append(lang('Lost: ','已失去：')+_item_link(s,nm,RED))
    if option.get('reroll_option'):
        lines.append('[color='+GREEN+']'+lang('Rerolls the target unit in Sprint Across','重新随机上方【跨越】锁定的单位')+'[/color]')
    gain=int(option.get('actual_gain',option.get('gain',0)) if option.get('resolved') else option.get('gain',0))
    if gain:lines.append('[color='+COST+']'+lang(f'Gain {gain} credits',f'获得 {gain} 军费')+'[/color]')
    if option.get('event_relic'):
        rkey='relic::'+option['event_relic']
        lines.append(lang('Gain event relic: ','获得事件遗物：')+_item_link(s,rkey,LIME))
        desc=tr(s.shop_entry_description(rkey))
        if desc:lines.append('[color='+GREEN+']'+escape_markup(desc.splitlines()[0])+'[/color]')
    elif option.get('event_relic_pool'):
        lines.append('[color='+GREEN+']'+lang('Gain 1 exclusive Doll Relic','获得 1 件随机玩偶室专属遗物')+'[/color]')
    if option.get('items'):
        lines.append(lang('Gain consumables: ','获得消耗品：')+'，'.join(_item_link(s,x,GREEN) for x in option['items']))
    elif option.get('item'):
        lbl=lang('Gain unit: ','获得单位：') if option.get('reward')=='unit' else lang('Gain: ','获得：')
        col=BLUE if option.get('reward')=='unit' else GREEN
        lines.append(lbl+_item_link(s,option['item'],col))
    if option.get('unit_fallback_item'):
        lines.append('[color='+COST+']'+lang('Unit pool exhausted → Tech: ','单位池已抽空 → 改发科技：')+'[/color]'+_item_link(s,option['unit_fallback_item'],GREEN))
    elif option.get('unit_fallback_bonuses'):
        lines.append('[color='+COST+']'+lang('Unit pool exhausted → Owned unit +20% damage & life','单位池已抽空 → 随机已拥有单位永久 +20% 伤害与生命')+'[/color]')
    elif option.get('unit_fallback_credits'):
        lines.append('[color='+COST+']'+lang(f"Unit pool exhausted → +{option['unit_fallback_credits']} credits",f"单位池已抽空 → 改发 +{option['unit_fallback_credits']} 军费")+'[/color]')
    if option.get('reward_fallback_credits'):
        lines.append('[color='+COST+']'+lang(f"Fallback: +{option['reward_fallback_credits']} credits",f"折算军费：+{option['reward_fallback_credits']} 军费")+'[/color]')
    elif option.get('potion_overflow_credits'):
        lines.append('[color='+COST+']'+lang(f"If 6 slots full: +{option['potion_overflow_credits']} credits each",f"（若 6 格已满，每罐折算 +{option['potion_overflow_credits']} 军费）")+'[/color]')
    for ex in option.get('resolved_extra_rewards',()):
        if ex.get('item'):lines.append(lang('Also gain: ','额外获得：')+_item_link(s,ex['item'],GREEN))
        elif ex.get('credits'):lines.append('[color='+COST+']'+lang(f"Also +{ex['credits']} credits",f"额外获得 +{ex['credits']} 军费")+'[/color]')
    if option.get('unit_bonus') or option.get('unit_bonuses'):
        from slay_self_help import STATS,name,reference
        stats=([option['unit_bonus']] if option.get('unit_bonus') else [])+list(option.get('unit_bonuses',()))
        target=option.get('bonus_target')
        subject=link(name(s,target),'item:'+reference(s,target),BLUE) if target else lang('One random owned unit/hero','随机一个已拥有单位／英雄')
        stat_en=' & '.join(STATS[st][1] for st in stats if st in STATS)
        stat_zh='与'.join(STATS[st][2] for st in stats if st in STATS)
        lines.append(subject+' · [color='+GREEN+']'+lang('Permanent +20% '+stat_en,'永久 +20% '+stat_zh)+'[/color]')
    for entry in option.get('effects',[]):
        eid=entry.get('id');dur=int(entry.get('duration',1))
        if eid=='tea_arms':
            span=lang(f'next {dur} battles',f'下 {dur} 场战斗')
            lines.append(lang('Start of '+span+': gain ',span+'开始时获得所有类型的')+link(lang('+1 weapons & defenses','一攻一防一盾升级'),'tea-arms'))
        elif eid=='tea_bitter':
            lines.append('[color='+RED+']'+lang('Next battle: your units deal 8% less damage','下一场战斗：我方所有单位伤害 -8%')+'[/color]')
        elif eid=='event_mutations' or eid=='snake_enemy':
            desc=entry.get('description',{});txt=lang(desc.get('enUS',''),desc.get('zhCN','')) if isinstance(desc,dict) else str(desc)
            lines.append('[color='+RED+']'+escape_markup(txt)+'[/color]')
        else:
            desc=entry.get('description',{});txt=lang(desc.get('enUS',''),desc.get('zhCN','')) if isinstance(desc,dict) else str(desc)
            lines.append('[color='+GREEN+']'+escape_markup(txt)+'[/color]')
    if not lines:return escape_markup(effect(option))
    return '\n'.join(lines)

class Choice(FocusBehavior,FloatLayout):
    """Text refs consume their own touch before a choice can be committed."""
    def __init__(self,title,description,callback,ref_callback,available=True,**kwargs):
        super().__init__(**kwargs)
        from slay_command_ui import label
        self.available=available;self.callback=callback;self.hovered=False;self.is_focusable=available;self.focus=False
        self.size_hint_y=None;self.height=dp(108)
        self.title_label=label('[b]'+escape_markup(title)+'[/b]',font_size=dp(18),color=GOLD,halign='left',valign='middle',size_hint=(None,None))
        self.detail_label=label(description,font_size=dp(15),color=INK,halign='left',valign='top',size_hint=(None,None),auto_height=True)
        self.detail_label.bind(on_ref_press=lambda _,ref:ref_callback(ref))
        self.detail_label.bind(texture_size=lambda *_:setattr(self,'height',max(dp(88),self.detail_label.texture_size[1]+dp(49))))
        self.add_widget(self.title_label);self.add_widget(self.detail_label)
        with self.canvas.before:
            self.fill=Color(.07,.17,.19,.94);self.mesh=Mesh(mode='triangle_fan')
            self.edge_color=Color(.27,.43,.45,.9);self.edge=Line(width=1)
        self.bind(pos=self.layout,size=self.layout,focus=lambda *_:self.paint())
        Window.bind(mouse_pos=self.mouse);self.layout()
    def layout(self,*_):
        x,y=self.pos;w,h=self.size;k=dp(13)
        pts=[x+k,y,x+w-k,y,x+w,y+k,x+w,y+h-k,x+w-k,y+h,x+k,y+h,x,y+h-k,x,y+k]
        self.mesh.vertices=[v for i in range(0,len(pts),2) for v in (pts[i],pts[i+1],0,0)];self.mesh.indices=list(range(8));self.edge.points=pts;self.edge.close=True
        self.title_label.pos=(x+dp(22),y+h-dp(33));self.title_label.size=(max(0,w-dp(44)),dp(26))
        self.detail_label.pos=(x+dp(22),y+dp(10));self.detail_label.size=(max(0,w-dp(44)),max(0,h-dp(43)))
        self.paint()
    def paint(self):
        active=self.available and (self.hovered or self.focus)
        self.fill.rgba=(.105,.245,.26,.98) if active else (.065,.155,.175,.94) if self.available else (.055,.085,.10,.88)
        self.edge_color.rgba=GOLD if active else (.29,.46,.48,1) if self.available else (.23,.29,.31,.9)
        self.edge.width=1.5 if active else 1
        self.title_label.color=GOLD if self.available else MUTED
    def mouse(self,window,pos):
        if not self.get_root_window():return
        self.hovered=self.collide_point(*self.to_widget(*pos,relative=False));self.paint()
    def on_touch_down(self,touch):
        if super().on_touch_down(touch):return True
        if self.collide_point(*touch.pos):
            if self.available:self.focus=True;touch.grab(self)
            return True
        return False
    def on_touch_up(self,touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            if self.available and self.collide_point(*touch.pos):self.callback()
            return True
        return super().on_touch_up(touch)
    def keyboard_on_key_down(self,window,keycode,text,modifiers):
        if keycode[1] in ('enter','numpadenter','spacebar'):
            if self.available:self.callback()
            return True
        return super().keyboard_on_key_down(window,keycode,text,modifiers)
    def dispose(self):Window.unbind(mouse_pos=self.mouse);self.focus=False

def open_link(manager,key):
    from slay_command_ui import label,control
    from slay_events import lang
    from worlds.sc2 import slay_the_starcraft as s
    from slay_zhcn import tr
    from slay_theme import panel
    body=BoxLayout(orientation='vertical',padding=dp(20),spacing=dp(12));panel(body)
    if key.startswith('item:'):
        name=key[5:]
        valid_gear=name.startswith(('relic::','potion::')) and __import__('slay_adventure_gear').catalog_entry(name)
        if name not in s._item_table() and name not in s.POTION_CATALOG and name not in (s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,s.NOVA_BOYFRIEND,s.SPEAR_UNLOCK,*s.KERRIGAN_CUSTOM_ITEMS,*s.SPEAR_CUSTOM_ITEMS) and not valid_gear:return
        title=tr(s.shop_entry_display_name(name))
        detail=label(tr(s.shop_entry_description(name)),halign='left',valign='top',size_hint_y=None,auto_height=True,color=INK)
        detail.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(12)))
        column=BoxLayout(orientation='vertical',spacing=dp(14),size_hint_y=None)
        column.bind(minimum_height=column.setter('height'));column.add_widget(detail)
        # Unit hyperlinks use the same technology catalog as shop/inventory.
        # The grid's icons open technology details and preserve owned status.
        from slay_command_ui import technology_grid
        grid=technology_grid(manager.ctx,name)
        if grid:
            column.add_widget(label(lang('Related Technology','关联科技'),halign='left',font_size=dp(18),size_hint_y=None,height=dp(30)))
            column.add_widget(grid)
        scroll=ScrollView(do_scroll_x=False);scroll.add_widget(column);body.add_widget(scroll)
        pop=Popup(title=title,content=body,size_hint=(.64,.68))
        pop.slay_technology_grid=grid
        if name.startswith('potion::'):
            from slay_consumable_ui import discard_control
            def discarded():
                pop.dismiss()
                refresh=getattr(manager,'build_mission_table',None)
                if refresh:refresh(0)
            discard=discard_control(manager,name,on_success=discarded)
            if discard:
                discard.size_hint_y=None;discard.height=dp(40);body.add_widget(discard)
            pop.slay_discard_button=discard
        body.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(40)))
        manager.slay_event_link_popup=pop;pop.slay_related_items=[name];pop.open();return pop
    title=lang('Weapons and defenses','一攻一防升级')
    text=lang('Weapons, armor and shields each gain one additional level for the specified battles. The bonus is added to your starting upgrades and does not enter your inventory.','指定战斗中，所有类型的武器、护甲与护盾升级各额外提高1级，在开局已有等级上叠加。效果仅限指定战斗，不进入背包。')
    top=label(text,halign='left',valign='top',size_hint_y=None,auto_height=True,color=INK);top.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(8)));body.add_widget(top)
    scroll=ScrollView(do_scroll_x=False);rows=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(8));rows.bind(minimum_height=rows.setter('height'));scroll.add_widget(rows);body.add_widget(scroll)
    from worlds.sc2.item import item_names as item_names
    keys=('TERRAN_INFANTRY_WEAPON','TERRAN_INFANTRY_ARMOR','TERRAN_VEHICLE_WEAPON','TERRAN_VEHICLE_ARMOR','TERRAN_SHIP_WEAPON','TERRAN_SHIP_ARMOR','ZERG_MELEE_ATTACK','ZERG_MISSILE_ATTACK','ZERG_GROUND_CARAPACE','ZERG_FLYER_ATTACK','ZERG_FLYER_CARAPACE','PROTOSS_GROUND_WEAPON','PROTOSS_GROUND_ARMOR','PROTOSS_SHIELDS','PROTOSS_AIR_WEAPON','PROTOSS_AIR_ARMOR')
    table=s._item_table();names=[getattr(item_names,'PROGRESSIVE_'+key) for key in keys if getattr(item_names,'PROGRESSIVE_'+key,'') in table]

    if not names:
        for name in (lang('Ground and air weapons','地面与空中武器'),lang('Infantry, vehicle and ship armor','步兵、载具与舰船护甲'),lang('Ground/flyer carapace and protoss shields','地面／空中甲壳与星灵护盾')):rows.add_widget(label(name,size_hint_y=None,height=dp(32),halign='left',color=GOLD))
    for name in names:
        b=control(tr(s.shop_entry_display_name(name)),size_hint_y=None,height=dp(38))
        def item_detail(*_,name=name):
            content=BoxLayout(orientation='vertical',padding=dp(18),spacing=dp(12));panel(content)
            desc=label(tr(s.shop_entry_description(name)),halign='left',valign='top');content.add_widget(desc)
            pop=Popup(title=tr(s.shop_entry_display_name(name)),content=content,size_hint=(.58,.55));content.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(38)));pop.open();manager.slay_event_item_popup=pop
        b.bind(on_release=item_detail);rows.add_widget(b)
    pop=Popup(title=title,title_color=GOLD,content=body,size_hint=(.64,.7));body.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(40)));manager.slay_event_link_popup=pop;pop.slay_related_items=names;pop.open();return pop

def open_scene(manager,mid,record):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_events import lang,saved_event_definition,option_available,resolve
    from slay_command_ui import label,control,texture,refresh_route
    from slay_theme import ASSETS,effects_enabled
    if getattr(manager,'slay_modal_open',False):return
    definition=saved_event_definition(record)[1];manager._slay_begin_modal()
    root=FloatLayout();background=Image(texture=texture(ASSETS/definition['scene_art']),fit_mode='contain',size_hint=(1,1),pos_hint={'x':0,'y':0});root.add_widget(background)
    # A soft veil keeps the artwork's bright sparks away from narrative text.
    from kivy.graphics.texture import Texture
    from kivy.graphics import Rectangle
    veil_texture=Texture.create(size=(64,1),colorfmt='rgba')
    veil_texture.blit_buffer(bytes(v for i in range(64) for v in (0,0,0,round(155*min(1,i/12)))),colorfmt='rgba',bufferfmt='ubyte')
    veil=Widget(size_hint=(.5,1),pos_hint={'x':.5,'y':0})
    with veil.canvas:
        Color(1,1,1,1);veil_rect=Rectangle(texture=veil_texture,pos=veil.pos,size=veil.size)
    def update_veil(*_):veil_rect.pos=veil.pos;veil_rect.size=veil.size
    veil.bind(pos=update_veil,size=update_veil);root.add_widget(veil)
    column=BoxLayout(orientation='vertical',spacing=dp(7),size_hint=(None,None));root.add_widget(column)
    heading=label(lang(record['title'],record['title_zh']),font_size=dp(30),color=GOLD,size_hint_y=None,height=dp(46),halign='center');column.add_widget(heading)
    status=label('',font_size=dp(13),color=MUTED,size_hint_y=None,height=dp(22),halign='right');column.add_widget(status)
    scroll=ScrollView(do_scroll_x=False,bar_width=dp(2));content=BoxLayout(orientation='vertical',spacing=dp(12),size_hint_y=None);content.bind(minimum_height=content.setter('height'));scroll.add_widget(content);column.add_widget(scroll)
    footer=control('',size_hint_y=None,height=dp(38));column.add_widget(footer)
    pop=ModalView(background='',background_color=(0,0,0,0),size_hint=(None,None),auto_dismiss=False,overlay_color=(0,0,0,.76));pop.add_widget(root)
    pop.event_record=record;pop.event_options=[];pop.slay_scene_background=background;pop.slay_scene_column=column;pop.slay_scene_content=content;manager.slay_event_popup=pop
    pending=[False];choices=[];paragraphs=[];motions=[]
    def prose(text,color=INK,size=16,narrative_text=False):
        glyphs={}
        if narrative_text:text,glyphs=__import__('slay_event_text').narrative(text,event_id=record.get('event_id'))
        w=label(text,size_hint_y=None,auto_height=True,font_size=dp(size),halign='left',valign='top',color=color,line_height=1.32)
        w.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(10)));content.add_widget(w);paragraphs.append(w)
        w.bind(on_ref_press=lambda _,key:open_link(manager,key))
        if glyphs:motions.append(__import__('slay_event_text').GlyphMotion(w,glyphs))
        return w
    def render():
        for motion in motions:motion.dispose()
        motions.clear()
        for c in choices:c.dispose()
        choices.clear();paragraphs.clear();content.clear_widgets();pop.event_options=[]
        resolved=bool(record.get('selected'));status.text=lang('Credits: ','军费：')+str(s.credits(manager.ctx))
        base_title=lang(record['title'],record['title_zh'])
        heading.text=base_title+(lang(f" · Hold On {record['hold_on_count']}",f" · 再撑一会 {record['hold_on_count']}") if record.get('hold_on_count') and not resolved else '')
        if resolved:
            option=next(o for o in record['options'] if o['id']==record['selected'])
            prose('[color=E9C987]'+escape_markup(lang(option['title'],option['title_zh']))+'[/color]',GOLD,18)
            result=lang(option['outcome'],option['outcome_zh']).replace('*砰咚*','砰咚');prose(result,INK,18,narrative_text=True)
            prose(option_markup(option,manager.ctx),MUTED,15)
        else:
            if record.get('last_outcome_zh') or record.get('last_outcome'):
                prose('[color=E9C987]'+lang(f"Hold On #{record.get('hold_on_count',1)}",f"第 {record.get('hold_on_count',1)} 次再撑一会")+'[/color]',GOLD,15)
                prose(lang(record.get('last_outcome',''),record.get('last_outcome_zh','')),INK,16,narrative_text=True)
                if record.get('last_lost_name'):
                    from slay_zhcn import tr
                    prose('[color='+RED+']'+lang('Lost tech: ','已失去科技：')+escape_markup(tr(s.shop_entry_display_name(record['last_lost_name'])))+'[/color]',RED,14)
            prose(lang(*definition['description']),narrative_text=True)
            from slay_events import loss_pool
            for option in record['options']:
                available=option_available(s,manager.ctx,option);desc=option_markup(option,manager.ctx)
                if not available:
                    missing=__import__('slay_event_rewards').missing_requirements(s,manager.ctx,option)
                    disc=option.get('discard')
                    reason=(lang('Relic already owned or relics disabled','已拥有该遗物或未启用遗物') if option.get('event_relic') or option.get('event_relic_pool') else
                            lang('No technology to lose','暂无可失去科技') if disc=='upgrade' and not loss_pool(s,manager.ctx,'upgrade') else
                            lang('No consumable to lose','暂无可用消耗品') if disc=='potion' and not loss_pool(s,manager.ctx,'potion') else
                            lang('No relic to trade','暂无可交换遗物') if disc=='relic' and not loss_pool(s,manager.ctx,'relic') else
                            lang('No unit to remove','暂无可移除单位') if (disc=='unit' or option.get('discard_locked_unit')) and not loss_pool(s,manager.ctx,'unit') else
                            lang('No owned unit or hero','暂无已拥有单位或英雄') if (option.get('unit_bonus') or option.get('unit_bonuses')) else
                            lang('Required unit not owned','未拥有所需单位') if missing else lang('Not enough credits','军费不足'))
                    desc+='\n[color='+RED+']'+reason+'[/color]'
                c=Choice(lang(option['title'],option['title_zh']),desc,lambda key=option['id']:choose(key),lambda key:open_link(manager,key),available=available)
                choices.append(c);content.add_widget(c);pop.event_options.append(c)
            for i,c in enumerate(choices):c.focus_next=choices[(i+1)%len(choices)];c.focus_previous=choices[(i-1)%len(choices)]
        footer.text=lang('Continue Journey','继续航行') if resolved else lang('Return to Route','返回航线')
        resize();scroll.scroll_y=1
    def choose(key):
        nonlocal record
        if pending[0] or record.get('selected'):return
        pending[0]=True
        if resolve(manager.ctx,mid,key):
            record=copy.deepcopy(s.state(manager.ctx)['rooms']['events'][record['key']]);pop.event_record=record
            pending[0]=False
            manager._slay_invalidate_shop_cache();render()
            if effects_enabled():content.opacity=0;Animation(opacity=1,duration=.2).start(content)
        else:pending[0]=False;render()
    def resize(*_):
        ratio=background.texture.width/background.texture.height if background.texture else 3004/1408;screen_w,screen_h=Window.size;w=min(dp(1740),screen_w*.96,screen_h*.94*ratio);pop.size=(w,w/ratio);pop.slay_viewport=(screen_w,screen_h,w)
        column.pos=(root.x+root.width*.535,root.y+root.height*.065);column.size=(root.width*.425,root.height*.87)
        font=max(dp(13),min(dp(16),w/104));heading.font_size=max(dp(22),min(dp(32),w/47))
        for p in paragraphs:p.font_size=font
        for c in choices:
            c.title_label.font_size=font+dp(2);c.detail_label.font_size=font-dp(1);c.height=max(dp(88),font*5.7,c.detail_label.texture_size[1]+dp(49))
    def keypress(window,key,*_):
        if not pop._is_open:return False
        # A link detail popup owns its keyboard; never select through it.
        if next((w for w in Window.children if isinstance(w,ModalView)),None) is not pop:return False
        if key in (49,50,51) and not record.get('selected'):
            index=key-49
            if index<len(choices) and choices[index].available:choose(record['options'][index]['id'])
            return True
        if key==27:pop.dismiss();return True
        return False
    def dismissed(*_):
        viewport_timer.cancel()
        for motion in motions:motion.dispose()
        motions.clear()
        Window.unbind(size=resize,on_resize=resize,on_key_down=keypress)
        for c in choices:c.dispose()
        manager.slay_event_popup=None;manager._slay_end_modal()
        if record.get('selected'):manager.slay_chart_buttons=();manager.first_check=True;refresh_route(manager)
    root.bind(size=resize,pos=resize);Window.bind(size=resize,on_resize=resize,on_key_down=keypress)
    footer.bind(on_release=lambda *_:pop.dismiss());pop.bind(on_dismiss=dismissed)
    pop.slay_choose=choose;pop.slay_scene_render=render;pop.slay_scene_footer=footer
    # Keep layout valid even when another modal consumes a native resize event.
    last_viewport=[None]
    def viewport_tick(dt):
        current=tuple(Window.size)
        if current!=last_viewport[0]:last_viewport[0]=current;resize()
    viewport_timer=Clock.schedule_interval(viewport_tick,.1)
    pop.slay_scene_resize=resize;pop.slay_motions=motions
    render();pop.open();Clock.schedule_once(resize,0)
    return pop





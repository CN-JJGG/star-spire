"""Shared SC2 presentation for route rooms and expedition equipment."""
from pathlib import Path
from kivy.metrics import dp
from kivy.graphics import Color,Ellipse,Line,RoundedRectangle,Rectangle,InstructionGroup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from slay_theme import ASSETS,panel,palette,register_paint

ROOMS={
    'gift':('Initial Gift','初始馈赠','btn-ability-spearofadun-warpharmonization.png',(.93,.75,.37,1)),
    'chest':('Supply Cache','军需补给点','btn-ability-hornerhan-salvagebonus.png',(.36,.84,.66,1)),
    'event':('Unknown Signal','未知信号点','btn-ability-terran-scannersweep-color.png',(.51,.69,1,1)),
    'mystery':('Unknown Encounter','随机事件','btn-ability-terran-scannersweep.png',(.5,.7,1,1)),
    'merchant':('Mysterious Merchant','神秘小贩站','btn-tips-mercenary.png',(.9,.62,.34,1)),
}

def room_icon(kind):return ASSETS/'icons'/ROOMS.get(kind,ROOMS['event'])[2]

def display_filter(illustration,popup):
    """A restrained CRT overlay, confined to the illustration's inner frame."""
    from kivy.clock import Clock
    layer=InstructionGroup();illustration.canvas.after.add(layer)
    moving=[];phase=[.72];timer=[None]
    def animate(dt):
        phase[0]=(phase[0]-dt*.10)%1
        x=illustration.x+dp(8);y=illustration.y+dp(8)
        width=max(0,illustration.width-dp(16));height=max(0,illustration.height-dp(16))
        center=y+height*phase[0]
        # Each strip is clipped explicitly, so no glow reaches the narrative.
        for rect,offset,thickness in moving:
            bottom=max(y,center+dp(offset));top=min(y+height,center+dp(offset+thickness))
            rect.pos=(x,bottom);rect.size=(width,max(0,top-bottom))
    def layout(*_):
        layer.clear();moving.clear()
        x=illustration.x+dp(8);y=illustration.y+dp(8)
        width=max(0,illustration.width-dp(16));height=max(0,illustration.height-dp(16))
        layer.add(Color(0,0,0,.19))
        for i in range(int(height/dp(4))):
            layer.add(Rectangle(pos=(x,y+i*dp(4)),size=(width,dp(1))))
        # Soft horizontal refresh band and its narrow bright leading edge.
        for rgba,offset,thickness in (((.35,.75,.8,.025),-16,32),((.35,.75,.8,.04),-6,12),((.55,.85,.88,.08),0,1)):
            layer.add(Color(*rgba));rect=Rectangle();layer.add(rect);moving.append((rect,offset,thickness))
        animate(0)
    def start(*_):
        if timer[0] is None:timer[0]=Clock.schedule_interval(animate,1/12)
    def stop(*_):
        if timer[0] is not None:timer[0].cancel();timer[0]=None
    illustration.bind(pos=layout,size=layout)
    popup.bind(on_open=start,on_dismiss=stop);layout()
    popup.slay_display_filter=(start,stop)

def event_shell(title,story=''):
    """Portrait event window: title, landscape illustration, narrative, choices."""
    from slay_command_ui import label,control
    from slay_expedition import lang
    from kivy.core.window import Window
    from kivy.utils import escape_markup
    root=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(9));panel(root)
    header=BoxLayout(size_hint_y=None,height=dp(34),spacing=dp(8))
    header.add_widget(label(escape_markup(title),font_size=dp(20),halign='left',color=palette()['accent']))
    status=label('',font_size=dp(11),halign='right',size_hint_x=None,width=dp(145));header.add_widget(status);root.add_widget(header)
    illustration=BoxLayout(size_hint_y=None,height=dp(160),padding=dp(8));panel(illustration)
    illustration.add_widget(label('占位符',font_size=dp(42),halign='center',valign='middle',color=palette()['accent']));root.add_widget(illustration)
    scroll=ScrollView(do_scroll_x=False,bar_width=dp(3))
    content=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(8),padding=(dp(3),dp(4)))
    content.bind(minimum_height=content.setter('height'));scroll.add_widget(content);root.add_widget(scroll)
    if story:
        prose=label(escape_markup(story),size_hint_y=None,auto_height=True,halign='left',valign='top',font_size=dp(15))
        prose.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(14)));content.add_widget(prose)
    footer=control(lang('Return to Route','返回航线'),size_hint_y=None,height=dp(34));root.add_widget(footer)
    popup=Popup(title='',separator_height=0,title_size=0,background='',background_color=palette()['base'],content=root,size_hint=(None,None),auto_dismiss=False)
    popup.slay_illustration=illustration
    def resize(*_):
        popup.size=(min(dp(670),Window.width*.92),min(dp(820),Window.height*.92))
        illustration.height=min(dp(155),max(dp(80),popup.height*.15))
    Window.bind(size=resize);resize()
    display_filter(illustration,popup)
    popup.bind(on_dismiss=lambda *_:Window.unbind(size=resize))
    return popup,content,footer,status

def event_option(content,title,description,icon,callback,badge=''):
    from slay_command_ui import label,control,texture
    from kivy.utils import escape_markup
    button=control('',callback,size_hint_y=None,height=dp(90))
    row=BoxLayout(padding=dp(10),spacing=dp(10),size_hint=(None,None))
    row.add_widget(Image(texture=texture(icon),fit_mode='contain',size_hint_x=None,width=dp(45)))
    text=label('[b]'+escape_markup(title)+'[/b]'+(' · [color=EBC477]'+escape_markup(badge)+'[/color]' if badge else '')+'\n'+escape_markup(description),
               halign='left',valign='middle',size_hint_y=None,auto_height=True,font_size=dp(14))
    row.add_widget(text);button.add_widget(row)
    def layout(*_):
        button.height=max(dp(60),text.texture_size[1]+dp(24));row.pos=button.pos;row.size=button.size
        text.height=max(dp(48),text.texture_size[1]+dp(4))
    button.bind(pos=layout,size=layout);text.bind(texture_size=layout);layout()
    content.add_widget(button);return button

def heading(root,kind,title=None,subtitle=''):
    from slay_command_ui import label,texture
    from slay_expedition import lang
    en,zh,_,accent=ROOMS[kind]
    row=BoxLayout(size_hint_y=None,height=dp(70),padding=dp(8),spacing=dp(14));panel(row)
    row.add_widget(Image(texture=texture(room_icon(kind)),size_hint_x=None,width=dp(52)))
    text=BoxLayout(orientation='vertical',spacing=dp(3))
    text.add_widget(label(title or lang(en,zh),font_size=dp(20),halign='left'))
    text.add_widget(label(subtitle,font_size=dp(12),halign='left',color=(*accent[:3],.85)))
    row.add_widget(text);root.add_widget(row);return row

def choices(root,minimum=300,height=310,max_columns=4):
    scroll=ScrollView(do_scroll_x=False,bar_width=dp(3))
    grid=GridLayout(cols=2,size_hint_y=None,spacing=dp(12),row_default_height=dp(height),row_force_default=True)
    grid.bind(minimum_height=grid.setter('height'))
    def reflow(*_):
        cols=max(1,min(max_columns,int(scroll.width/dp(minimum))))
        if height>=300 and cols==3:cols=2
        grid.cols=cols
        rows=(len(grid.children)+cols-1)//cols
        grid.row_default_height=min(dp(height),max(dp(195),(scroll.height-dp(12))/2)) if height>=300 and rows==2 else dp(height)
    scroll.bind(size=reflow);grid.bind(children=reflow);reflow()
    scroll.add_widget(grid);root.add_widget(scroll);return grid

def reward_card(grid,title,description,icon,caption,callback,badge='',height=310,related=None,ctx=None,counter=None,item_name=None):
    from slay_command_ui import label,control,texture
    if item_name and item_name.startswith('relic::'):
        from worlds.sc2 import slay_the_starcraft as s
        description=__import__('slay_adventure_gear').effect_description(s,item_name)
    card=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(8),size_hint_y=1,height=dp(height));panel(card)
    top=BoxLayout(size_hint_y=None,height=dp(50),spacing=dp(10))
    image=Image(texture=texture(icon),size_hint_x=None,width=dp(46));top.add_widget(image)
    if counter is not None:counter_badge(image,counter)
    text=BoxLayout(orientation='vertical')
    if badge:text.add_widget(label(badge,font_size=dp(11),halign='left'))
    title_options={}
    if item_name:
        from worlds.sc2 import slay_the_starcraft as s
        from slay_item_quality import item_color
        title_options['color']=item_color(s,item_name)
    text.add_widget(label(title,font_size=dp(15),halign='left',valign='middle',**title_options));top.add_widget(text);card.add_widget(top)
    scroll=ScrollView(do_scroll_x=False,bar_width=dp(2))
    detail=label(description,auto_height=True,size_hint_y=None,halign='left',valign='top',font_size=dp(13))
    detail.bind(texture_size=lambda w,v:setattr(w,'height',max(dp(36),v[1]+dp(6))))
    scroll.add_widget(detail);card.add_widget(scroll)
    if related and ctx:
        from slay_command_ui import technology_grid
        diagram=technology_grid(ctx,'',items=related)
        if diagram:
            sc=ScrollView(do_scroll_x=False,size_hint_y=None,height=dp(102));sc.add_widget(diagram);card.add_widget(sc)
    choose=control(caption,callback,size_hint_y=None,height=dp(34));card.add_widget(choose)
    grid.add_widget(card);return choose

def counter_badge(widget,value):
    from slay_command_ui import label
    count=label(str(value),font_size=dp(11),bold=True,size_hint=(None,None),halign='center',valign='middle',color=(1,1,1,1))
    with count.canvas.before:
        Color(.02,.04,.05,.9);background=RoundedRectangle(radius=[dp(3)])
    def layout(*_):
        count.size=(min(max(dp(24),count.texture_size[0]+dp(6)),widget.width-dp(2)),dp(16))
        count.pos=(widget.right-count.width-dp(1),widget.y+dp(1))
        background.pos=count.pos;background.size=count.size
    widget.add_widget(count);widget.bind(pos=layout,size=layout);count.bind(texture_size=layout);layout()
    widget.slay_slot_counter=count
    return count

def slot(button,source=None,index=None,relic=False,empty=False,counter=None):
    """Replaces the gray native button with a compact framed local icon."""
    from slay_command_ui import texture,label
    button.background_normal=button.background_down='';button.background_color=(0,0,0,0)
    button._slay_modern_button=True
    with button.canvas.before:
        fill=Color(1,1,1,1)
        bg=Ellipse() if relic else RoundedRectangle(radius=[dp(8)])
        stroke=Color(1,1,1,1);edge=Line(width=dp(1))
    image=Image(texture=texture(source),fit_mode='contain',size_hint=(None,None)) if source else label('+',font_size=dp(19),color=(.4,.47,.53,.5))
    button.add_widget(image)
    button.slay_slot_bg=bg;button.slay_slot_icon=image
    num=label(str(index),font_size=dp(9),halign='right',valign='bottom') if index is not None else None
    if num:button.add_widget(num)
    def layout(*_):
        side=min(button.size)
        bg.size=(side,side);bg.pos=(button.center_x-side/2,button.center_y-side/2)
        image.size=(max(0,side-dp(14)),max(0,side-dp(14)))
        image.pos=(button.center_x-image.width/2,button.center_y-image.height/2)
        if relic:edge.circle=(*button.center,min(button.size)/2-dp(1))
        else:edge.rounded_rectangle=(*bg.pos,*bg.size,dp(8))
        if num:num.pos=(button.right-dp(16),button.y+dp(1));num.size=(dp(12),dp(12))
    def paint(*_):
        p=palette();fill.rgba=p['base'];stroke.rgba=(*p['accent'][:3],.2 if empty else .65)
    button.bind(pos=layout,size=layout,state=paint);register_paint(button,paint);layout()
    if counter is not None:counter_badge(button,counter)

def gear_details(manager,name,index=None,storage=None):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_adventure_gear import title,description,icon_path,use_potion,POTION,split
    from slay_command_ui import label,control,texture
    from slay_expedition import lang
    root=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(12));panel(root)
    row=BoxLayout(size_hint_y=None,height=dp(82),spacing=dp(16))
    image=Image(texture=texture(icon_path(name)),size_hint_x=None,width=dp(76));row.add_widget(image)
    from slay_initial_relics import relic_counter
    count=relic_counter(s,manager.ctx,split(name)[1]) if split(name)[0]!=POTION else None
    if count is not None:counter_badge(image,count)
    from slay_item_quality import item_color
    row.add_widget(label(title(s,name),color=item_color(s,name),font_size=dp(20),halign='left'));root.add_widget(row)
    sc=ScrollView(do_scroll_x=False);text=label(description(s,name),auto_height=True,size_hint_y=None,halign='left',valign='top')
    text.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(10)));sc.add_widget(text);root.add_widget(sc)
    row=BoxLayout(size_hint_y=None,height=dp(36),spacing=dp(8));root.add_widget(row)
    pop=Popup(title=lang('Consumable','消耗品') if split(name)[0]==POTION else lang('Relic','遗物'),content=root,size_hint=(.70,.62))
    if index is not None and storage in (None,'potions') and not __import__('slay_battle_potions').is_combat(split(name)[1]):
        status=label('',size_hint_y=None,height=dp(25));root.add_widget(status,index=1)
        def use(*_):
            from slay_battle_potions import is_combat,select_combat
            action=select_combat if is_combat(split(name)[1]) else use_potion
            if action(manager.ctx,index):
                pop.dismiss();manager.slay_gear_signature=None;manager.slay_chart_buttons=();manager.build_mission_table(0)
            else:status.text=lang('Cannot use during an unfinished battle.','未完成当前战斗时无法使用。')
        from slay_battle_potions import is_combat
        from slay_gear_rules import mechanics,race_change_blocked
        blocked=bool(mechanics(split(name)[1]).get('race_override') and race_change_blocked(s,manager.ctx))
        prepare=control(lang('Cannot use in finale','终章不可使用') if blocked else lang('Prepare for next battle','为下一战准备'),use)
        prepare.disabled=blocked
        row.add_widget(prepare)
    elif name.startswith('relic::'):
        from slay_run_options import disabled_items,toggle_disabled
        def toggle(widget):
            toggle_disabled(s,manager.ctx,name);manager.slay_gear_signature=None
            widget.text=lang('Restore for next battle','下关恢复启用') if name in disabled_items(s,manager.ctx) else lang('Disable for next battle','临时禁用（下关生效）')
        row.add_widget(control(lang('Restore for next battle','下关恢复启用') if name in disabled_items(s,manager.ctx) else lang('Disable for next battle','临时禁用（下关生效）'),toggle))
    if split(name)[0]==POTION:
        from slay_consumable_ui import discard_control
        def discarded():
            pop.dismiss();manager.slay_chart_buttons=();manager.build_mission_table(0)
        discard=discard_control(manager,name,index=index,storage=storage,on_success=discarded)
        if discard:row.add_widget(discard)
        pop.slay_discard_button=discard
    row.add_widget(control(lang('Close','关闭'),pop.dismiss));pop.open();return pop

def gear_collection(manager,kind='pending'):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_adventure_gear import gear,title,description,icon_path,POTION,RELIC
    from slay_command_ui import control,label
    from slay_expedition import lang
    data=gear(s,manager.ctx);root=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(10));panel(root)
    entries=data[kind];prefix=RELIC if kind=='relics' else POTION
    root.add_widget(label(lang('Permanent relics','永久遗物') if kind=='relics' else lang('Prepared for the next compatible battle','已准备 · 下一场兼容战斗生效'),size_hint_y=None,height=dp(32),halign='left'))
    grid=choices(root,minimum=310,height=220)
    pop=Popup(title=lang('Equipment Archive','装备档案'),content=root,size_hint=(.86,.78))
    def render(group='all'):
        from slay_adventure_gear import catalog_entry
        grid.clear_widgets();shown=[]
        for index,effect in enumerate(entries):
            n=prefix+effect;row=catalog_entry(n)
            if group=='unit' and not row.get('unit_relic'):continue
            if group=='initial' and not row.get('initial_only'):continue
            if group=='general' and (row.get('unit_relic') or row.get('initial_only')):continue
            shown.append(n)
            count=__import__('slay_initial_relics').relic_counter(s,manager.ctx,effect) if kind=='relics' else None
            reward_card(grid,title(s,n),description(s,n),icon_path(n),lang('Details','详情'),lambda _,n=n,index=index:gear_details(manager,n,index=index if kind!='relics' else None,storage=kind),height=220,counter=count,item_name=n)
        if not shown:grid.add_widget(label(lang('No items in this category.','当前分类暂无物品。'),size_hint_y=None,height=dp(120)))
    if kind=='relics':
        filters=BoxLayout(size_hint_y=None,height=dp(34),spacing=dp(6))
        for key,en,zh in [('all','All','全部'),('general','General Relics','普通遗物'),('unit','Unit Relics','单位遗物'),('initial','Initial Relics','初始遗物')]:
            filters.add_widget(control(lang(en,zh),lambda _,key=key:render(key)))
        root.add_widget(filters,index=1)
    render()
    root.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(34)));pop.open()

from slay_performance import ui_read,console_read
from slay_item_quality import entry_color,item_color,quality_line
"""SC2 star chart and card consoles. All gameplay identities/callbacks remain original."""
from pathlib import Path
from collections import defaultdict, OrderedDict
import math,re
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle, Line, Ellipse, Mesh
from kivy.graphics.instructions import InstructionGroup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scatter import Scatter
from kivy.uix.slider import Slider
import json
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from slay_zhcn import tr
from slay_theme import ASSETS,button,panel,themed_text,palette,register_paint

ICON_MAP=json.loads((ASSETS/'item_btn_icons.json').read_text(encoding='utf-8'))
TEXTURES=OrderedDict()
CYAN=(.28,.78,1,1)
SECTIONS=('Terran Units','Terran Upgrades','Zerg Units','Zerg Upgrades','Protoss Units','Protoss Upgrades',
          'Defensive Structures & Detectors','General Upgrades','Mercenary Contracts','Mercenaries','Kerrigan','Spear of Adun','Boons','Blessings','Mutations')
STATUS={'available':('可选',CYAN),'selected':('当前任务',(.3,1,.64,1)),'completed':('已完成',(.3,.85,.52,1)),
        'future':('未解锁',(.3,.47,.61,1)),'abandoned':('不可达',(.48,.38,.43,1)),'loading':('读取中',(.52,.63,.7,1))}

def texture(source):
    source=str(source)
    if source in TEXTURES:
        TEXTURES.move_to_end(source);return TEXTURES[source]
    if not source or source.startswith(('http:','https:')) or not Path(source).is_file():return None
    tex=CoreImage(source,nocache=True).texture
    TEXTURES[source]=tex
    while len(TEXTURES)>320:TEXTURES.popitem(last=False)
    return tex

def label(text,**kwargs):
    auto_height=kwargs.pop('auto_height',False)
    options=dict(markup=True,font_size=dp(14),color=(.83,.93,1,1));options.update(kwargs)
    w=Label(text=tr(text),**options)
    from slay_theme import decorate_links
    decorate_links(w)
    if auto_height:w.bind(width=lambda obj,width:setattr(obj,'text_size',(width,None)))
    else:w.bind(size=lambda obj,size:setattr(obj,'text_size',size))
    from slay_text import bind_wrap
    bind_wrap(w)
    return w

def control(text,callback=None,**kwargs):
    from slay_theme import CommandButton
    link=tr(text) in ('详情','查看详情','Details','View details')
    if link:kwargs['markup']=True
    if link:text='[u]'+tr(text)+'[/u]'
    b=CommandButton(text=tr(text),**kwargs);button(b)
    if link:b.slay_variant='link';b._slay_button_paint()
    b.slay_sound='nav'
    if callback:b.bind(on_release=callback)
    return b

def race_icon(category):
    race='zerg' if ('Zerg' in category or category in ('Kerrigan','Mutations')) else 'prot' if ('Protoss' in category or category in ('Spear of Adun','Boons','Blessings')) else 'terr'
    return ASSETS/f'ui_battlenet_glue_campaign_floatingraceicon_{race}.png'

def local_icon(item,source='',category=''):
    from slay_adventure_gear import split, icon_path
    if split(str(item))[0]:return str(icon_path(str(item)))
    # Every card uses a local, semantic SC2 command-button asset.
    if source and not str(source).startswith(('http:','https:')):
        candidate=Path(source)
        if candidate.is_file():return str(candidate)
        if not candidate.is_absolute():
            relative=ASSETS.parent/candidate
            if relative.is_file():return str(relative)
        candidate=ASSETS/'icons'/candidate.name
        if candidate.is_file():return str(candidate)
    mapped=ICON_MAP.get(str(item))
    if mapped and (ASSETS/'icons'/mapped).is_file():return str(ASSETS/'icons'/mapped)
    from slay_assets_resolver import fallback_btn
    return str(ASSETS/'icons'/fallback_btn(str(item),category,ICON_MAP))

def room_art(kind):
    from slay_room_ui import room_icon
    return room_icon(kind)

def technology_grid(ctx,unit,items=None):
    from slay_features import display_related_tech as related_tech
    from worlds.sc2 import slay_the_starcraft as slay
    from worlds.sc2.client_gui import HoverableButton
    from kivymd.uix.tooltip import MDTooltip
    from kivy.graphics import RenderContext
    from kivy.properties import StringProperty
    from kvui import ServerToolTip
    class TechButton(HoverableButton,MDTooltip):
        tooltip_text=StringProperty('')
        def __init__(self,**kwargs):
            super().__init__(**kwargs)
            self._tooltip=ServerToolTip(text=self.tooltip_text,markup=True)
            self._tooltip.padding=[5,2,5,2]
        def on_enter(self):
            self._tooltip.text=self.tooltip_text
            self.display_tooltip()
        def on_leave(self):self.remove_tooltip()
    if items is None and unit.startswith('bundle:'):
        from slay_features import BUNDLES
        package=BUNDLES.get(unit[7:])
        items=[package[1]]+list(package[2]) if package else []
    counts=slay._logic_owned_item_counts(ctx)
    technologies=[(n,counts.get(n,0)) for n in items if n in slay._item_table() and not slay._is_general_upgrade_item(n) and not slay._is_explicit_race_global_upgrade(n)] if items is not None else related_tech(ctx,unit)
    if not technologies:return None
    grid=GridLayout(cols=min(4,len(technologies)),size_hint_y=None,spacing=dp(5),
                    row_default_height=dp(46),row_force_default=True,
                    col_default_width=dp(46),col_force_default=True)
    grid.bind(width=lambda w,v:setattr(w,'cols',max(1,min(4,len(technologies),int((v+dp(5))/dp(51))))))
    grid.bind(minimum_height=grid.setter('height'))
    for name,count in technologies:
        title=tr(slay.shop_entry_display_name(name));description=tr(slay.shop_entry_description(name))
        status=holding_text({'id':name,'total':count}) if leveled({'id':name}) else tr('Owned' if count else 'Not Owned')
        b=TechButton(text='',size_hint=(None,None),size=(dp(46),dp(46)),background_normal='',background_color=(.03,.12,.2,1),tooltip_text=title+'\n'+status+'\n'+description)
        icon=Image(texture=texture(local_icon(name,slay.shop_entry_icon(name))),fit_mode='contain')
        if not count:
            icon.canvas=RenderContext(use_parent_projection=True,use_parent_modelview=True)
            # Use the native BTN texture; desaturate on the GPU, with no duplicate image files.
            icon.canvas.shader.fs='''$HEADER$
void main(void) {
    vec4 pixel=texture2D(texture0,tex_coord0)*frag_color;
    float grey=dot(pixel.rgb,vec3(0.299,0.587,0.114));
    gl_FragColor=vec4(vec3(grey)*0.60,pixel.a);
}'''
            # Image canvas instructions are built during construction, so add the textured quad explicitly.
            with icon.canvas:
                Color(1,1,1,1)
                quad=Rectangle(texture=icon.texture,pos=icon.pos,size=icon.size)
            def contain(w,*_,q=quad):
                tw,th=w.texture.size;scale=min(w.width/tw,w.height/th)
                q.size=(tw*scale,th*scale);q.pos=(w.center_x-q.size[0]/2,w.center_y-q.size[1]/2)
            icon.bind(pos=contain,size=contain);contain(icon)
            icon.slay_tech_quad=quad
        b.add_widget(icon)
        def size_icon(w,*_,image=icon):
            side=max(0,min(w.width,w.height)-dp(6))
            image.size=(side,side);image.pos=(w.center_x-side/2,w.center_y-side/2)
        b.bind(pos=size_icon,size=size_icon);size_icon(b)
        def detail(*_,item=name):
            body=BoxLayout(orientation='vertical',padding=dp(15),spacing=dp(8));panel(body,border=False)
            body.add_widget(Image(texture=texture(local_icon(item,slay.shop_entry_icon(item))),size_hint_y=None,height=dp(80)))
            text=label(tr(slay.shop_entry_description(item)),halign='left',valign='top',auto_height=True,size_hint_y=None)
            text.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(12)))
            scroll=ScrollView(do_scroll_x=False);scroll.add_widget(text);body.add_widget(scroll)
            pop=Popup(title=tr(slay.shop_entry_display_name(item)),title_color=item_color(slay,item),content=body,size_hint=(.48,.55))
            body.add_widget(control('关闭',pop.dismiss,size_hint_y=None,height=dp(35)));pop.open()
        b.bind(on_release=detail);grid.add_widget(b)
    return grid

def unit_technology_popup(entry):
    from kivy.app import App
    body=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(10));panel(body,border=False)
    grid=technology_grid(App.get_running_app().ctx,entry.get('canonical_name',entry['id']))
    scroll=ScrollView(do_scroll_x=False)
    if grid:scroll.add_widget(grid)
    body.add_widget(scroll)
    pop=Popup(title=entry['name']+' · '+tr('Related Technology'),title_color=entry_color(entry),content=body,size_hint=(.5,.65))
    body.add_widget(control('关闭',pop.dismiss,size_hint_y=None,height=dp(36)));pop.open()

def open_treasure(manager,mid):
    from slay_adventure_gear import open_supply
    return open_supply(manager,mid)


_WIRE_TEXTURE=None

def stroke_mesh(points,width,mesh=None):
    # A feathered alpha texture smooths the strip without nesting stencil
    # instructions inside the route ScrollView's own clipping stencil.
    global _WIRE_TEXTURE
    if _WIRE_TEXTURE is None:
        from kivy.graphics.texture import Texture
        _WIRE_TEXTURE=Texture.create(size=(1,16),colorfmt='rgba')
        alpha=(0,32,96,180,240,255,255,255,255,255,255,240,180,96,32,0)
        _WIRE_TEXTURE.blit_buffer(bytes(c for a in alpha for c in (255,255,255,a)),colorfmt='rgba',bufferfmt='ubyte')
        _WIRE_TEXTURE.min_filter=_WIRE_TEXTURE.mag_filter='linear'
    if mesh is None:mesh=Mesh(vertices=[],indices=[],mode='triangle_strip',texture=_WIRE_TEXTURE)
    vertices=[]
    for index,(x,y) in enumerate(points):
        previous=points[max(0,index-1)];following=points[min(len(points)-1,index+1)]
        dx=following[0]-previous[0];dy=following[1]-previous[1];length=max(.001,math.hypot(dx,dy))
        nx=-dy/length*width/2;ny=dx/length*width/2
        vertices.extend((x+nx,y+ny,.5,0,x-nx,y-ny,.5,1))
    mesh.vertices=vertices;mesh.indices=list(range(len(points)*2));return mesh


def frame(widget,accent=None):
    panel(widget,border_color=accent if accent and accent[1]>.9 else None)

def stackable(entry):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_adventure_gear import split,POTION,RELIC
    name=entry.get('canonical_name',entry['id']);prefix,_=split(name)
    if prefix:return prefix==POTION
    data=s._item_table().get(name)
    return data is not None and getattr(data,'quantity',1)!=1

def leveled(entry):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_adventure_gear import split
    name=entry.get('canonical_name',entry['id'])
    if split(name)[0]:return False
    if name ==s.NOVA_BOYFRIEND or s._is_stackable_progressive_item(name):return True
    if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS+s.KERRIGAN_CUSTOM_ITEMS+s.SPEAR_CUSTOM_ITEMS:return True
    data=s._item_table().get(name)
    return data is not None and getattr(data,'quantity',1)>1

def holding_text(entry):
    from slay_expedition import lang
    if leveled(entry):return lang('Level: ','等级：')+str(entry.get('total',1))
    return lang('Owned ×','持有 ×')+str(entry.get('total',1)) if stackable(entry) else lang('Owned','已获得')

def origin_text(entry):
    from slay_expedition import lang
    origins=[]
    if str(entry.get('canonical_name','')).startswith(('relic::','boon:','blessing:')):return ''
    for key,en,zh in (('ap_count','Supplies','军需品'),('shop_count','Shop','商店')):
        if entry.get(key):origins.append(lang(en,zh)+(' '+str(entry[key]) if stackable(entry) else ''))
    return lang('Source: ','来源：')+' · '.join(origins) if origins else ''


class RelicCard(BoxLayout):
    def __init__(self,entry,category,select,shop=False,purchase=None,**kwargs):
        super().__init__(orientation='vertical',spacing=dp(5),padding=dp(10),**kwargs)
        self.entry=entry
        category=entry.get('section',category)
        self.category=category
        self.select_entry=select
        accent=(.4,.72,1,1) if not entry.get('sale') else (.4,.95,.61,1)
        frame(self,accent)
        head=BoxLayout(size_hint_y=None,height=dp(42),spacing=dp(8))
        icon=Image(texture=texture(local_icon(entry.get('canonical_name',entry['id']),entry.get('icon',''),category)),size_hint_x=None,width=dp(38))
        head.add_widget(icon)
        title=label('[b]'+entry['name']+'[/b]',color=entry_color(entry),halign='left',valign='middle',font_size=dp(15),auto_height=True,size_hint_y=None)
        self.name_label=title
        def title_size(w,size):
            w.height=max(dp(28),size[1]);head.height=max(dp(42),size[1]+dp(8))
        title.bind(texture_size=title_size)
        head.add_widget(title)
        self.add_widget(head)
        desc=tr(entry.get('preview',entry.get('description','')))
        # Full text remains available in the right-side inspector on selection.
        preview=desc[:80]+('…' if len(desc)>80 else '')
        self.add_widget(label(preview,halign='left',valign='top',font_size=dp(13)))
        if shop:
            metadata=BoxLayout(size_hint_y=None,height=dp(24),spacing=dp(6))
            metadata.add_widget(label(tr(category),color=(.44,.78,1,1),halign='left'))
            if entry.get('sale'):
                metadata.add_widget(label('限时折扣',color=(.4,.95,.61,1),halign='right',size_hint_x=None,width=dp(76)))
            self.add_widget(metadata)
        else:
            self.add_widget(label(holding_text(entry),color=(.44,.78,1,1),size_hint_y=None,height=dp(24),halign='left'))
        actions=BoxLayout(size_hint_y=None,height=dp(35),spacing=dp(5))
        detail=control('详情',lambda *_:select(entry),size_hint_x=.24)
        actions.add_widget(detail)
        if shop:
            buy=control('',lambda *_:purchase(entry['id']),font_size=dp(13))
            buy.slay_sound='command'
            buy.slay_item_id=entry['id'];self.purchase_button=buy;actions.add_widget(buy)
        else:
            actions.add_widget(label(origin_text(entry),font_size=dp(12)))
        self.add_widget(actions)

    def on_touch_up(self,touch):
        if super().on_touch_up(touch):return True
        if self.collide_point(*touch.pos):
            self.select_entry(self.entry);return True
        return False

class RelicRow(BoxLayout):
    def __init__(self,entry,category,select,shop=False,purchase=None,compact=False,**kwargs):
        super().__init__(orientation='horizontal',spacing=dp(6 if compact else 12),padding=dp(6 if compact else 10),**kwargs)
        self.entry=entry
        category=entry.get('section',category)
        panel(self,color=(.025,.065,.105,1),border_color=(.4,.95,.61,1) if entry.get('sale') else None)
        self.add_widget(Image(texture=texture(local_icon(entry.get('canonical_name',entry['id']),entry.get('icon',''),category)),size_hint_x=None,width=dp(38 if compact else 48)))
        text=BoxLayout(orientation='vertical',spacing=dp(4))
        title=label('[b]'+entry['name']+'[/b]',color=entry_color(entry),halign='left',valign='top',auto_height=True,size_hint_y=None,height=dp(26),font_size=dp(13 if compact else 15))
        self.name_label=title
        title.bind(texture_size=lambda w,s:setattr(w,'height',max(dp(26),s[1])))
        text.add_widget(title)
        description=label(entry.get('preview',entry.get('description','')),halign='left',valign='top',auto_height=True,size_hint_y=None,font_size=dp(12 if compact else 14))
        description.bind(texture_size=lambda w,s:setattr(w,'height',max(dp(28),s[1])))
        text.add_widget(description)
        text.bind(minimum_height=lambda w,h:setattr(self,'height',max(dp(108),h+dp(20))))
        self.add_widget(text)
        actions=BoxLayout(orientation='vertical',spacing=dp(6),size_hint_x=None,width=dp(118 if compact else 150))
        if not compact:actions.add_widget(control('详情',lambda *_:select(entry),size_hint_y=None,height=dp(32)))
        if shop:
            metadata=BoxLayout(size_hint_y=None,height=dp(22))
            metadata.add_widget(label(tr(category),halign='left',font_size=dp(12)))
            if entry.get('sale'):metadata.add_widget(label('限时折扣',halign='right',color=(.4,.95,.61,1),font_size=dp(12)))
            text.add_widget(metadata)
            self.purchase_button=control('',lambda *_:purchase(entry['id']),font_size=dp(12),size_hint_y=None,height=dp(46),halign='center',valign='middle')
            self.purchase_button.bind(size=lambda w,s:setattr(w,'text_size',(max(dp(1),s[0]-dp(10)),s[1])))
            self.purchase_button.slay_sound='command'
            self.purchase_button.slay_item_id=entry['id']
            actions.add_widget(self.purchase_button)
        else:
            actions.add_widget(label(holding_text(entry),size_hint_y=None,height=dp(24)))
            actions.add_widget(label(origin_text(entry),size_hint_y=None,height=dp(24),font_size=dp(12)))
        if entry.get('canonical_name'):
            from slay_features import display_related_tech as related_tech
            if related_tech(__import__('kivy.app',fromlist=['App']).App.get_running_app().ctx,entry['canonical_name']):
                actions.add_widget(control('Technology',lambda *_:unit_technology_popup(entry),size_hint_y=None,height=dp(28),font_size=dp(12)))
        self.add_widget(actions)

class CardConsole:
    def __init__(self,manager,shop,sections,entries,sale_items=(),sale=False):
        self.manager=manager;self.shop=shop or sale;self.sale=sale;self.sections=sections;self.entries=entries
        self.category=getattr(manager,'slay_card_shop_category' if shop else 'slay_card_inventory_category',None)
        self.page=0;self.page_size=8;self.card_widgets={};self.sale_items=set(sale_items)
        self.view_key='slay_shop_view_mode' if shop else 'slay_inventory_view_mode'
        self.view_mode=getattr(manager,self.view_key,'cards')
        self.page_size=16 if self.view_mode=='list' else 8
        self.popup=Popup(title='星际尖塔商店' if shop else '星际尖塔背包',size_hint=(.98,.94),separator_color=CYAN,
                         background=str(ASSETS/'sc2_ui_glues_bluebuttons_taskbarbuttonup.png'))
        root=BoxLayout(orientation='vertical',spacing=dp(8),padding=dp(8));panel(root,border=False)
        top=BoxLayout(size_hint_y=None,height=dp(40),spacing=dp(10))
        from slay_expedition import enabled as adventure_mode,lang
        if shop and adventure_mode(manager.ctx):
            from slay_room_ui import room_icon
            top.add_widget(Image(texture=texture(room_icon('merchant')),size_hint_x=None,width=dp(38)))
        top.add_widget(label(lang('Shop','商店') if shop and adventure_mode(manager.ctx) else '[b]军需补给[/b]' if shop else '[b]军需品档案[/b]',font_size=dp(20),halign='left'))
        self.credit=label('',halign='right');top.add_widget(self.credit)
        self.view_button=control('',lambda *_:self.toggle_view(),size_hint_x=None,width=dp(145))
        top.add_widget(self.view_button)
        root.add_widget(top)
        from kivy.uix.textinput import TextInput
        self.search=TextInput(multiline=False,hint_text=lang('Search name or effect…','搜索名称或效果…'),size_hint_y=None,height=dp(40))
        self.search.background_normal=self.search.background_active='';self.search.background_color=palette()['base'];self.search.foreground_color=palette()['text'];self.search.cursor_color=palette()['accent']
        from slay_theme import text_field
        text_field(self.search);root.add_widget(self.search)
        body=BoxLayout(spacing=dp(14))
        sidebar_scroll=ScrollView(size_hint_x=None,width=dp(170),do_scroll_x=False)
        self.sidebar=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(6))
        self.sidebar.bind(minimum_height=self.sidebar.setter('height'))
        self.category_buttons={}
        for category,names in sections:
            b=control(f'{tr(category)}  {len(names)}',lambda _,c=category:self.change_category(c),size_hint_y=None,height=dp(42))
            self.category_buttons[category]=b;self.sidebar.add_widget(b)
        sidebar_scroll.add_widget(self.sidebar);body.add_widget(sidebar_scroll)
        center=BoxLayout(orientation='vertical',spacing=dp(10))
        self.heading=label('',size_hint_y=None,height=dp(29),halign='left',font_size=dp(18));center.add_widget(self.heading)
        self.scroll=ScrollView(do_scroll_x=False)
        self.grid=GridLayout(cols=4,size_hint_y=None,spacing=dp(10),padding=dp(4),row_default_height=dp(255),row_force_default=True)
        self.grid.bind(minimum_height=self.grid.setter('height'))
        self.scroll.add_widget(self.grid);center.add_widget(self.scroll)
        pages=BoxLayout(size_hint_y=None,height=dp(37),spacing=dp(10))
        self.prev=control('上一页',lambda *_:self.change_page(-1));self.counter=label('');self.next=control('下一页',lambda *_:self.change_page(1))
        for w in (self.prev,self.counter,self.next):pages.add_widget(w)
        self.pages=pages;self.sidebar_scroll=sidebar_scroll
        center.add_widget(pages);body.add_widget(center)
        inspect=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(10),size_hint_x=None,width=dp(240));frame(inspect)
        self.inspect_icon=Image(size_hint_y=None,height=dp(72))
        self.inspect_title=label('选择卡牌查看详情',size_hint_y=None,height=dp(48),font_size=dp(16),halign='left')
        self.inspect_text=label('左侧切换分类，卡牌下方查看价格或持有数量。',halign='left',valign='top',size_hint_y=None,auto_height=True)
        self.inspect_text.bind(texture_size=lambda w,s:setattr(w,'height',max(dp(100),s[1]+dp(8))))
        self.inspect_text.bind(width=lambda w,v:setattr(w,'text_size',(v,None)))
        detail_scroll=ScrollView(do_scroll_x=False);detail_scroll.add_widget(self.inspect_text)
        for w in (self.inspect_icon,self.inspect_title,detail_scroll):inspect.add_widget(w)
        self.tech_panel=BoxLayout(orientation='vertical',size_hint_y=None,height=0)
        inspect.add_widget(self.tech_panel)
        body.add_widget(inspect);self.inspector=inspect;self.body=body;self.center=center;root.add_widget(body)
        footer=BoxLayout(size_hint_y=None,height=dp(42),spacing=dp(10))
        footer.add_widget(label('' if shop else '查看已获得的军需品、单位、升级与永久效果',halign='left',font_size=dp(13)))
        footer.add_widget(control('返回航线',lambda *_:self.popup.dismiss(),size_hint_x=None,width=dp(170)));root.add_widget(footer)
        self.popup.content=root;self.popup.slay_scroll=self.scroll;self.popup.slay_purchase_buttons={}
        self.popup.slay_credit_label=self.credit;self.popup.slay_console=self
        self._reflow=Clock.create_trigger(lambda _:self.render(),.05)
        self.popup.bind(size=self.resize)
        if not self.category or self.category not in dict(sections):self.category=sections[0][0] if sections else ''
        self.search.bind(text=self.search_changed)
        self.render()
        self.resize()

    def search_changed(self,*_):
        self.page=0
        if not self.filtered(dict(self.sections).get(self.category,[])):
            self.category=next((c for c,n in self.sections if self.filtered(n)),self.category)
        self.render()

    def filtered(self,names):
        query=self.search.text.strip().casefold()
        return [n for n in names if not query or query in (self.entries[n]['name']+' '+self.entries[n].get('description','')+' '+self.entries[n].get('canonical_name','')).casefold()]

    def buy(self,item):
        if not self.sale and item==__import__('slay_unit_removal').ITEM:return open_unit_removal(self)
        if not self.sale:return self.manager._slay_buy(item,self.popup)
        from slay_expedition import sell
        if sell(self.manager.ctx,item):
            from worlds.sc2 import slay_the_starcraft as s
            from slay_expedition import sellable
            # Keep the popup, category and scroll position alive after a sale.
            self.manager._slay_invalidate_shop_cache()
            available=set(sellable(s,self.manager.ctx))
            if item not in available:
                self.entries.pop(item,None)
                self.sections=[(c,[n for n in names if n in available]) for c,names in self.sections]
                for c,names in self.sections:
                    button=self.category_buttons.get(c)
                    if button:button.text=f'{tr(c)}  {len(names)}'
                scroll_y=self.scroll.scroll_y
                self.render()
                Clock.schedule_once(lambda _:setattr(self.scroll,'scroll_y',scroll_y),0)
                if not self.entries:
                    self.inspect_title.text='';self.inspect_text.text='';self.inspect_icon.texture=None
                    self.tech_panel.clear_widgets();self.tech_panel.height=0
            self.refresh_controls()

    def refresh_controls(self):
        if not self.sale:return self.manager._slay_refresh_shop_controls(self.popup)
        from worlds.sc2 import slay_the_starcraft as s
        from slay_expedition import lang
        for n,card in self.card_widgets.items():
            card.purchase_button.text=lang('Sell · ','出售 · ')+str(s.slay_scaled_base_price(n,self.manager.ctx)//2)+lang(' credits',' 军费')
        self.credit.text=lang('Credits: ','军费：')+str(s.credits(self.manager.ctx))

    def resize(self,*_):
        width=self.popup.width
        overview=self.view_mode=='list'
        show_inspector=not overview and width>=dp(1500)
        if show_inspector and self.inspector.parent is None:self.body.add_widget(self.inspector)
        elif not show_inspector and self.inspector.parent:self.body.remove_widget(self.inspector)
        self.inspector.width=dp(230)
        if overview and self.sidebar_scroll.parent:self.body.remove_widget(self.sidebar_scroll)
        elif not overview and self.sidebar_scroll.parent is None:self.body.add_widget(self.sidebar_scroll,index=len(self.body.children))
        self.sidebar_scroll.width=dp(150) if width>=dp(1200) else dp(128)
        self.pages.height=dp(32)
        self.pages.opacity=1;self.pages.disabled=False
        available=width-dp(52)-(0 if overview else self.sidebar_scroll.width)-(dp(244) if show_inspector else 0)
        cols=max(1,min(6,int(available/dp(390)))) if overview else max(2,min(6,int(available/dp(240))))
        row=dp(205)
        rows=max(1,min(4,int((self.popup.height-dp(180))/(row+dp(10)))))
        signature=(overview,cols,rows)
        changed=getattr(self,'_layout_signature',None)!=signature
        self._layout_signature=signature
        self.grid.cols=cols
        self.page_size=36 if overview else cols*rows
        self.grid.row_force_default=not overview
        self.grid.row_default_height=0 if overview else row
        if changed and hasattr(self,'_reflow'):self._reflow()

    def select_entry(self,entry):
        for card in self.card_widgets.values():
            data=getattr(card,'_slay_panel',None)
            if data:
                data['border_color']=(.4,.95,.61,1) if card.entry.get('sale') else palette()['accent'] if card.entry['id']==entry['id'] else None
                data['paint']()
        self.inspect(entry)
        if self.inspector.parent is None:
            # Narrow layouts keep the full description and related technology one click away.
            body=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(8));panel(body)
            sc=ScrollView(do_scroll_x=False)
            content=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(10))
            content.bind(minimum_height=content.setter('height'))
            desc=label(entry.get('description',''),auto_height=True,size_hint_y=None,halign='left',valign='top')
            desc.bind(texture_size=lambda w,v:setattr(w,'height',max(dp(40),v[1]+dp(8))))
            content.add_widget(desc)
            tech=technology_grid(self.manager.ctx,entry.get('canonical_name',entry['id']))
            if tech:content.add_widget(tech)
            actions=self.inventory_actions(entry)
            if actions:content.add_widget(actions)
            sc.add_widget(content);body.add_widget(sc)
            pop=Popup(title=entry['name'],title_color=entry_color(entry),content=body,size_hint=(.76,.72))
            self.detail_popup=pop
            body.add_widget(control('关闭',pop.dismiss,size_hint_y=None,height=dp(34)));pop.open()

    def toggle_view(self):
        self.view_mode='list' if self.view_mode=='cards' else 'cards'
        setattr(self.manager,self.view_key,self.view_mode)
        self.page_size=16 if self.view_mode=='list' else 8
        self.page=0
        self.resize()
        self.render()

    def change_category(self,category):
        self.category=category;self.page=0;self.render()

    def change_page(self,delta):
        self.page+=delta;self.render()

    @console_read
    def inspect(self,entry):
        from worlds.sc2 import slay_the_starcraft as s
        from slay_run_options import disabled_items,disable_key,toggle_disabled
        from slay_expedition import lang,UNIT_CATEGORIES
        self.inspect_icon.texture=texture(local_icon(entry.get('canonical_name',entry['id']),entry.get('icon',''),self.category))
        self.inspect_title.text=entry['name']
        canonical=entry.get('canonical_name',entry['id'])
        self.inspect_title.color=item_color(s,canonical)
        desc=entry.get('description','') or '该军需品的效果已生效。'
        grade_line=quality_line(s,canonical)
        self.inspect_text.text=desc if canonical.startswith('relic::') or desc.startswith(grade_line) else grade_line+'\n\n'+desc
        self.tech_panel.clear_widgets()
        grid=technology_grid(self.manager.ctx,entry.get('canonical_name',entry['id']))
        self.tech_panel.height=dp(180) if grid else 0
        if grid:
            self.tech_panel.add_widget(label('Related Technology',size_hint_y=None,height=dp(22),font_size=dp(12),halign='left'))
            scroll=ScrollView(do_scroll_x=False);scroll.add_widget(grid);self.tech_panel.add_widget(scroll)
        actions=self.inventory_actions(entry)
        if actions:
            self.tech_panel.height+=dp(44);self.tech_panel.add_widget(actions)

    def inventory_actions(self,entry):
        if self.shop or self.sale:return None
        from worlds.sc2 import slay_the_starcraft as s
        from slay_run_options import disabled_items,disable_key,toggle_disabled
        from slay_expedition import lang,UNIT_CATEGORIES
        from slay_adventure_gear import gear,use_potion
        name=disable_key(s,entry.get('canonical_name',entry['id']))
        category=entry.get('section',self.category)
        if name.startswith('potion::'):
            effect=name.split('::',1)[1]
            def refresh():
                detail=getattr(self,'detail_popup',None)
                if detail:detail.dismiss()
                self.manager._slay_invalidate_shop_cache();self.popup.dismiss()
                open_console(self.manager,False)
            actions=BoxLayout(size_hint_y=None,height=dp(36),spacing=dp(8))
            def use(_):
                data=gear(s,self.manager.ctx)
                key='support' if __import__('slay_battle_potions').is_combat(effect) else 'potions'
                use_item=__import__('slay_battle_potions').select_combat if key=='support' else use_potion
                if effect in data[key] and use_item(self.manager.ctx,data[key].index(effect)):
                    refresh()
            from slay_gear_rules import mechanics
            from slay_battle_potions import is_combat
            caption=lang('Use consumable now','立即使用消耗品') if mechanics(effect).get('shop_refreshes') else lang('Prepare for next battle','为下一关准备消耗品')
            if not is_combat(effect):actions.add_widget(control(caption,use,size_hint_y=None,height=dp(36)))
            from slay_consumable_ui import discard_control
            discard=discard_control(self.manager,name,on_success=refresh)
            if discard:actions.add_widget(discard)
            return actions if actions.children else None
        import slay_dehaka_genetics as genetics
        if genetics.enabled(self.manager.ctx) and name in genetics.salvage_choices(s,self.manager.ctx):
            return control('分解',lambda *_:self.salvage_card(name,entry['name']),font_name=str(Path('C:/Windows/Fonts/msyh.ttc')),size_hint_y=None,height=dp(36))
        if category not in UNIT_CATEGORIES:
            disabled=name in disabled_items(s,self.manager.ctx)
            def toggle(_):
                toggle_disabled(s,self.manager.ctx,name)
                self.manager._slay_invalidate_shop_cache()
                _.text=lang('Enable for next battle','下关恢复启用') if name in disabled_items(s,self.manager.ctx) else lang('Disable for next battle','临时禁用（下关生效）')
            return control(lang('Enable for next battle','下关恢复启用') if disabled else lang('Disable for next battle','临时禁用（下关生效）'),toggle,size_hint_y=None,height=dp(36))
        return None

    def salvage_card(self,name,display_name):
        from worlds.sc2 import slay_the_starcraft as s
        from kivy.core.window import Window
        import slay_dehaka_genetics as genetics
        font=str(Path('C:/Windows/Fonts/msyh.ttc'))
        body=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(12))
        panel(body)
        message=label('分解1张'+display_name+'，获得1件器官，20%概率额外获得1条基因。\n保留科技升级。',halign='left',font_name=font)
        body.add_widget(message)
        actions=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(12))
        popup=Popup(title='分解普通异虫',title_font=font,content=body,size_hint=(None,None),size=(min(dp(510),Window.width*.9),dp(260)),auto_dismiss=False)
        cancel=control('取消',lambda *_:popup.dismiss(),font_name=font);actions.add_widget(cancel)
        def confirm(_):
            ok,text,reward=genetics.salvage(s,self.manager.ctx,name)
            message.text=text
            if not ok:return
            actions.clear_widgets()
            def finish(*_):
                popup.dismiss()
                detail=getattr(self,'detail_popup',None)
                if detail:detail.dismiss()
                self.manager._slay_invalidate_shop_cache();self.popup.dismiss()
                open_console(self.manager,False)
            actions.add_widget(control('收下',finish,font_name=font))
        actions.add_widget(control('确认分解1张',confirm,font_name=font))
        body.add_widget(actions);popup.open()
        return popup


    @console_read
    def render(self):
        from worlds.sc2 import slay_the_starcraft as slay
        from slay_zhcn import LANGUAGE
        self.view_button.text=('切换为卡牌' if self.view_mode=='list' else '切换为列表') if LANGUAGE=='zhCN' else ('Show Cards' if self.view_mode=='list' else 'Show List')
        self.resize()
        if self.view_mode=='list':
            self.render_overview()
            return
        names=self.filtered(dict(self.sections).get(self.category,[]));pages=max(1,math.ceil(len(names)/self.page_size));self.page=max(0,min(self.page,pages-1))
        setattr(self.manager,'slay_card_shop_category' if self.shop else 'slay_card_inventory_category',self.category)
        self.heading.text='[b]'+tr(self.category or '军需品')+'[/b]'
        self.counter.text=f'{self.page+1} / {pages}';self.prev.disabled=self.page==0;self.next.disabled=self.page>=pages-1
        for c,b in self.category_buttons.items():
            b.slay_active=c==self.category;b._slay_button_paint()
        page_names=names[self.page*self.page_size:(self.page+1)*self.page_size]
        # Decode every image first, then replace the entire card page in one event.
        for name in page_names:texture(local_icon(name,self.entries[name].get('icon',''),self.category))
        self.grid.clear_widgets();self.popup.slay_purchase_buttons={};self.card_widgets={}
        for name in page_names:
            entry=self.entries[name]
            widget_class=RelicRow if self.view_mode=='list' else RelicCard
            card=widget_class(entry,self.category,self.select_entry,self.shop,self.buy,size_hint_y=None,height=dp(108 if self.view_mode=='list' else 205))
            self.grid.add_widget(card);self.card_widgets[name]=card
            if self.shop:self.popup.slay_purchase_buttons[name]=card.purchase_button
        if not page_names:self.grid.add_widget(label('当前分类暂无军需品。',size_hint_y=None,height=dp(180)))
        if page_names:self.inspect(self.entries[page_names[0]])
        self.scroll.scroll_y=1
        if self.shop:self.refresh_controls()
        else:self.credit.text=f'已收录 {len(self.entries)} 种军需品'

    @console_read
    def render_overview(self):
        from slay_zhcn import LANGUAGE
        all_names=list(dict.fromkeys(n for category,names in self.sections if category!='Current Discounts' for n in self.filtered(names)))
        pages=max(1,math.ceil(len(all_names)/self.page_size));self.page=max(0,min(self.page,pages-1))
        self.counter.text=f'{self.page+1} / {pages}';self.prev.disabled=self.page==0;self.next.disabled=self.page>=pages-1
        page_names=set(all_names[self.page*self.page_size:(self.page+1)*self.page_size])
        for name in page_names:texture(local_icon(name,self.entries[name].get('icon','')))
        self.grid.clear_widgets();self.popup.slay_purchase_buttons={};self.card_widgets={}
        self.heading.text='全部分类' if LANGUAGE=='zhCN' else 'All Categories'
        columns=[];holders=[]
        for _ in range(self.grid.cols):
            holder=FloatLayout(size_hint_y=None,height=dp(1))
            column=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(10),pos_hint={'x':0,'top':1})
            column.bind(minimum_height=column.setter('height'))
            holder.add_widget(column);self.grid.add_widget(holder)
            holders.append(holder);columns.append(column)
        def align_columns(*_):
            height=max(dp(1),*(column.height for column in columns))
            for holder in holders:holder.height=height
        for column in columns:column.bind(height=align_columns)
        counts=[0]*len(columns)
        for category,names in self.sections:
            names=[n for n in self.filtered(names) if n in page_names]
            if category=='Current Discounts' or not names:continue
            index=0 if category.startswith('Terran') else 1 if category.startswith('Zerg') else 2 if category.startswith('Protoss') else counts.index(min(counts))
            index=min(index,len(columns)-1)
            group=BoxLayout(orientation='vertical',size_hint_y=None,padding=dp(6),spacing=dp(4))
            group.bind(minimum_height=group.setter('height'))
            panel(group,color=(.025,.065,.105,1))
            group.add_widget(label('[b]'+tr(category)+'[/b]',size_hint_y=None,height=dp(30)))
            for name in names:
                entry=self.entries[name]
                row=RelicRow(entry,category,self.select_entry,self.shop,self.buy,compact=True,size_hint_y=None,height=dp(108))
                group.add_widget(row);self.card_widgets[name]=row
                if self.shop:self.popup.slay_purchase_buttons[name]=row.purchase_button
            columns[index].add_widget(group);counts[index]+=len(names)
        align_columns()
        self.scroll.scroll_y=1
        if self.shop:self.refresh_controls()
        else:self.credit.text=f'已收录 {len(self.entries)} 种军需品'

@console_read
def open_unit_removal(console):
    from worlds.sc2 import slay_the_starcraft as s
    from slay_expedition import lang
    from slay_unit_removal import choices,price,remove
    manager=console.manager;ctx=manager.ctx
    body=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(10));panel(body)
    heading=label('',size_hint_y=None,height=dp(46),halign='left')
    body.add_widget(heading)
    body.add_widget(label(lang('Remove one owned unit type. Purchased technologies are retained.',
                               '移除一种背包兵种，保留已购买的相关科技。'),size_hint_y=None,height=dp(32),halign='left'))
    message=label('',size_hint_y=None,height=dp(36),halign='left');body.add_widget(message)
    scroll=ScrollView(do_scroll_x=False)
    rows=BoxLayout(orientation='vertical',spacing=dp(8),size_hint_y=None)
    rows.bind(minimum_height=rows.setter('height'));scroll.add_widget(rows);body.add_widget(scroll)
    popup=Popup(title=lang('Remove unit type','移除背包兵种'),content=body,size_hint=(.72,.78))
    changed=[False]
    def refresh():
        cost=price(s,ctx)
        heading.text=lang('Credits: ','军费：')+str(s.credits(ctx))+lang(' · Removal cost: ',' · 移除费用：')+str(cost)
        rows.clear_widgets();names=choices(s,ctx)
        if not names:rows.add_widget(label(lang('No removable unit types in the backpack.','背包中没有可以移除的兵种。'),size_hint_y=None,height=dp(56)))
        for name in names:
            row=BoxLayout(size_hint_y=None,height=dp(64),spacing=dp(12));panel(row)
            source=local_icon(name,s.shop_entry_icon(name),s.shop_category_for_item(name,ctx))
            row.add_widget(Image(source=source,size_hint=(None,None),size=(dp(56),dp(56))))
            row.add_widget(label(s.shop_entry_display_name(name),halign='left'))
            button=control(lang('Remove · ','移除 · ')+str(cost),lambda _,n=name:perform(n),size_hint_x=None,width=dp(160))
            button.disabled=__import__("slay_mengsk_statecraft").spending_power(s, ctx) < cost;row.add_widget(button);rows.add_widget(row)
    def perform(name):
        ok,text=remove(s,ctx,name);message.text=text
        if ok:
            changed[0]=True;manager._slay_invalidate_shop_cache()
        refresh()
    def closed(*_):
        if changed[0]:open_console(manager,True,refresh=True)
    popup.bind(on_dismiss=closed)
    body.add_widget(control(lang('Back','返回'),lambda *_:popup.dismiss(),size_hint_y=None,height=dp(38)))
    refresh();popup.open()
    return popup


@ui_read
def open_console(manager,shop,sale=False,refresh=False):
    from worlds.sc2 import slay_the_starcraft as slay
    if not slay.enabled(manager.ctx):return
    from slay_expedition import enabled as adventure_mode, merchant_open, lang
    if (shop or sale) and adventure_mode(manager.ctx) and not merchant_open(slay, manager.ctx):
        manager.ctx.gui_error(lang('Merchant unavailable','商店尚未开放'),lang('Select an available merchant node on the route.','请点击航线中可用的神秘小贩站。'));return
    if sale and not adventure_mode(manager.ctx):return
    attr='slay_sale_popup' if sale else 'slay_shop_popup' if shop else 'slay_inventory_popup'
    current=getattr(manager,attr,None)
    replacing=bool(refresh and shop and current and getattr(current,'_is_open',False))
    from kivy.core.window import Window
    attached=bool(current and current in Window.children)
    if current and getattr(current,'_is_open',False) and attached and not replacing:return
    if current and not attached:
        current._is_open=False
        setattr(manager,attr,None);current=None;replacing=False
    if current and not replacing:setattr(manager,attr,None)
    recover_route_modal(manager)
    if not slay.state_ready(manager.ctx):
        pop=Popup(title='正在读取冒险',content=label('冒险数据正在载入，请稍后再试。'),size_hint=(.55,.35));pop.open();return
    entries={}
    if shop:
        sales=set(slay.shop_sale_items(manager.ctx,preserve=True))
        signature=manager._slay_shop_cache_signature();cache=getattr(manager,'slay_shop_cache',None)
        if not cache or cache.get('signature')!=signature or set(cache.get('sale_items',()))!=sales:
            manager._slay_prewarm_shop();cache=getattr(manager,'slay_shop_cache',None)
        sections=cache['sections'] if cache else slay.shop_sections(manager.ctx)
        for category,names in sections:
            for name in names:
                desc,display,icon=cache['entry_data'][name] if cache and name in cache['entry_data'] else (slay.shop_entry_description(name),slay.shop_entry_display_name(name),slay.shop_entry_icon(name))
                entries[name]={'id':name,'canonical_name':name,'name':tr(display),'description':tr(desc),'icon':icon,'sale':name in sales,'section':category}
    elif not sale:
        sales=set();by_section=defaultdict(list)
        cache=getattr(manager,'slay_shop_cache',None)
        rows=cache['inventory_rows'] if cache and cache.get('signature')==manager._slay_shop_cache_signature() and 'inventory_rows' in cache else slay.inventory_rows(manager.ctx)
        for i,row in enumerate(rows):
            name='inventory:'+str(i);category=row.get('section','General Upgrades')
            canonical=row.get('canonical_name',row['name'])
            entry=dict(row,id=name,canonical_name=canonical,name=tr(row.get('display_name',row['name'])),description=tr(row.get('description','')),icon=local_icon(canonical,row.get('icon',''),category))
            entries[name]=entry;by_section[category].append(name)
        sections=[(c,by_section[c]) for c in SECTIONS if c in by_section]
        sections += [(c,n) for c,n in by_section.items() if c not in SECTIONS]
    if shop:
        # Add a second view, never move or remove a unit from its normal category.
        discounted=[name for _,names in sections for name in names if name in sales]
        sections=list(sections)+[('Current Discounts',list(dict.fromkeys(discounted)))]
    if sale:
        from slay_expedition import sellable
        sales=set()
        available=set(sellable(slay,manager.ctx));entries={};by_section=defaultdict(list)
        for n in sorted(available):
            category=slay.shop_category_for_item(n,manager.ctx)
            if n.startswith('potion::'):category=lang('Support','支援') if __import__('slay_battle_potions').is_combat(n.split('::',1)[1]) else lang('Supplies','物资')
            elif n.startswith('relic::'):category='遗物' if __import__('slay_zhcn').LANGUAGE=='zhCN' else 'Relics'
            entries[n]=dict(id=n,canonical_name=n,name=tr(slay.shop_entry_display_name(n)),description=tr(slay.shop_entry_description(n)),icon=slay.shop_entry_icon(n))
            by_section[category].append(n)
        sections=list(by_section.items())
    from slay_adventure_gear import effect_description
    for entry in entries.values():
        canonical=entry.get('canonical_name','')
        if canonical.startswith('relic::'):entry['preview']=effect_description(slay,canonical)
    console=CardConsole(manager,shop,sections,entries,sales,sale=sale)
    if replacing:
        previous=current.slay_console
        current.unbind(size=previous.resize)
        replacement=console.popup.content
        if replacement.parent:replacement.parent.remove_widget(replacement)
        current.content=replacement
        for key in ('slay_scroll','slay_purchase_buttons','slay_credit_label','slay_console'):
            setattr(current,key,getattr(console.popup,key))
        console.popup=current;current.bind(size=console.resize);console.resize()
        from slay_expedition import merchant_actions
        merchant_actions(manager,current)
        return
    if shop and adventure_mode(manager.ctx) and not manager.ctx.slay_config.get('developer_mode'):
        from slay_expedition import merchant_actions
        merchant_actions(manager,console.popup)
    if sale:console.popup.title=__import__('slay_expedition').lang('Sell Supplies','出售军需品')
    if shop:
        manager.slay_shop_popup=console.popup
        console.popup.bind(on_dismiss=lambda pop:manager._slay_shop_dismissed(pop))
    else:
        setattr(manager,attr,console.popup)
        def dismissed(*_):
            setattr(manager,attr,None)
            if sale:
                shop_popup=getattr(manager,'slay_shop_popup',None)
                if shop_popup and getattr(shop_popup,'_is_open',False):
                    manager._slay_refresh_shop_controls(shop_popup)
                    return
            manager._slay_end_modal()
        console.popup.bind(on_dismiss=dismissed)
    manager._slay_begin_modal()
    try:console.popup.open()
    except Exception:
        setattr(manager,attr,None);manager._slay_end_modal();raise

# Mission locations refer to the campaign setting even when its playable race changes.
PLANET_GROUPS={
 'aiur':('For Aiur!','The Growing Shadow','The Spear of Adun','Echoes of the Future','Templar\'s Return','The Host','Salvation'),
 'korhal':('Media Blitz','Planetfall','Death From Above','The Reckoning','Sky Shield','Brothers in Arms'),
 'shakuras':('Amon\'s Reach','Last Stand'),
 'slayn':('Rak\'Shir','Steps of the Rite'),
 'glacious':('Forbidden Weapon',),
 'trion':(),
}

WORLD_TEXTURES={
 'planetviewagria_diff.png':('Evacuation','The Evacuation'),
 'planetviewhaven_diffuse2.png':('Safe Haven',"Haven's Fall"),
 'planetviewmeinhoff_diffuse.png':('Outbreak',),
 'planetviewmonlyth_diffuse.png':('Smash and Grab',),
 'planetview_marsaradiffuse2.png':('Liberation Day','The Outlaws','Zero Hour'),
 'planetview_belshirdiffuse.png':('Welcome to the Jungle',),
 'planetview_newfolsomdiffuse.png':('Breakout','Ghost of a Chance'),
 'planetview_valhalla_diffuse.png':('Engine of Destruction',),
 'planetview_xildiffuse.png':('The Dig',),
 'planetviewportzion_diffuse.png':('Cutthroat',),
 'planetviewredstone_diffuse.png':('Devil\'s Playground',),
 'planetviewtarsonis.png':('The Great Train Robbery',),
 'planetviewtyradordiffuse.png':('The Moebius Factor','Trouble In Paradise'),
 'planetviewulaan_diffuse.png':('Maw of the Void','Whispers of Doom'),
 'planetviewzhakuldas_diffuse.png':('A Sinister Turn',),
 'planetviewkaldr_diffuse.png':('Harvest of Screams','Shoot the Messenger','Enemy Within'),
 'planetviewzerusgrass_diff.png':('Waking the Ancient','The Crucible','Supreme'),
 'charplanetviewex1_diffuse.png':('Gates of Hell','Belly of the Beast','Shatter the Sky','All-In','Domination','Fire in the Sky','Old Soldiers'),
 'planetviewcastanar_herodiffuse2.png':('Piercing the Shroud',),
 'smx2_starmap_ui_mission_ulnarplanet_top_diff.png':('Temple of Unification','The Infinite Cycle','Harbinger of Oblivion'),
 'smx2_desertplanet_dif.png':('The Silent Scream','A Sudden Strike'),
}

def planet_source(name):
    name=re.sub(r' \((Terran|Zerg|Protoss)\)$','',name)
    for source,missions in WORLD_TEXTURES.items():
        if name in missions:return ASSETS/'planets'/source
    for planet,missions in PLANET_GROUPS.items():
        if name in missions:
            p=ASSETS/'planets'/f'smx2_starmap_ui_mission_{planet}planet_dif.png'
            if planet=='korhal':p=ASSETS/'planets/smx2_starmap_ui_mission_korhalplanet_diff.png'
            return p
    # Remaining missions use an SC2 surface matching the world environment.
    if name in ('Harvest of Screams','Shoot the Messenger','Enemy Within','Cold Void'):
        return ASSETS/'planets/smx2_starmap_ui_mission_glaciousplanet_icecap_dif.png'
    return ASSETS/'planets/planet_trev.png'

def decorate_node(manager,b):
    from worlds.sc2 import slay_the_starcraft as slay
    from worlds.sc2.mission_tables import lookup_id_to_mission
    b.slay_sound='command'
    data=slay.node(manager.ctx,int(b.mission_id)) or {}
    name=str(data.get('mission_name') or lookup_id_to_mission[int(b.mission_id)].mission_name)
    status=str(data.get('_display_status') or slay.node_status(manager.ctx,int(b.mission_id)))
    caption,accent=STATUS.get(status,STATUS['future'])
    from slay_zhcn import LANGUAGE
    if LANGUAGE!='zhCN':caption={'available':'Available','selected':'Current','completed':'Completed','future':'Locked','abandoned':'Unreachable','loading':'Loading'}.get(status,'Locked')
    kind=data.get('room_type')
    from slay_expedition import hidden, ROOM_NAMES, lang
    if kind in ROOM_NAMES: name=lang(*ROOM_NAMES[kind]) if kind!='event' or not data.get('event_record') else name
    if hidden(slay,manager.ctx,int(b.mission_id)):
        name=lang(*ROOM_NAMES[kind]) if kind in ROOM_NAMES else lang('Uncharted Battle','未知战斗')
        b.tooltip_text=name
        danger=False
    danger=False if kind else slay.mission_is_difficulty_outlier(manager.ctx,int(b.mission_id))
    if kind:
        b.tooltip_text=tr('Choose one of three non-Legendary relics. One reroll is available.' if kind=='chest' else 'Event Room (Coming Soon)')
        if kind=='event':
            from slay_events import record_text
            record=data.get('event_record')
            b.tooltip_text=record_text(record) if record else tr('Unknown Signal')
            if record and status=='completed':b.disabled=False
    if kind=='mystery':b.tooltip_text=lang('Unknown encounter: enter to reveal a signal or supply cache.','随机事件：进入后揭晓为情报点或军需点。')
    if kind in ('gift','merchant'): b.tooltip_text=name
    if kind in ('gift','chest','merchant'):
        hints={'gift':('Choose one gift for this act.','选择本大层的一项初始馈赠。'),'chest':('',''),'merchant':('Buy supplies or sell units and technologies for 50% of their base price.','购买军需品，或按原价50%出售单位和科技。')}
        hint=lang(*hints[kind])
        b.tooltip_text=name+('\n'+hint if hint else '')
    if hidden(slay,manager.ctx,int(b.mission_id)):
        b.tooltip_text=name;danger=False
    b._slay_latest_route_tooltip=b.tooltip_text
    b.text='';b.background_normal='';b.background_down='';b.background_color=(0,0,0,0)
    from slay_zhcn import LANGUAGE
    visual_key=(name,status,kind,danger,LANGUAGE,tuple(palette()['accent']))
    if getattr(b,'_slay_visual_key',None)==visual_key:
        b._slay_node_update();return
    b._slay_visual_key=visual_key
    old_update=getattr(b,'_slay_node_update',None)
    if old_update:b.unbind(pos=old_update,size=old_update)
    old_paint=getattr(b,'_slay_button_paint',None)
    if old_paint:b.unbind(state=old_paint)
    b.clear_widgets()
    b.canvas.before.clear();b.canvas.after.clear()
    # Route captions omit the race suffix; preserve node identity and briefing data.
    caption_name=re.sub(r'\s*[（(](?:Terran|Zerg|Protoss|人类|异虫|星灵)[）)]\s*$', '', tr(name), flags=re.IGNORECASE)
    title=label('[b]'+caption_name+'[/b]',font_size=dp(14),halign='center',valign='top',size_hint=(None,None))
    b.add_widget(title)
    status_label=label(caption+(lang(' · High Risk',' · 高危') if danger else ''),font_size=dp(11),color=accent,halign='center',size_hint=(None,None))
    b.add_widget(status_label)
    with b.canvas.before:
        plate_color=Color(.014,.041,.067,.98);nameplate=Rectangle(pos=(0,0),size=(0,0))
        frame_color=Color(*accent[:3],.6 if status=='available' else .2)
        from kivy.graphics import BorderImage
        from slay_theme import COMMAND
        nameframe=BorderImage(source=str(COMMAND/'ui_battlenet_glue_campaign_subselectionbutton_normal.png'),border=(8,8,8,8),pos=(0,0),size=(0,0))
        Color(.05,.18,.28,.55);halo=Ellipse(pos=(0,0),size=(0,0))
        Color(1,1,1,.42 if status=='abandoned' else 1)
        if kind:
            planet=Ellipse(texture=texture(room_art(kind)),pos=(0,0),size=(0,0))
        else:planet=Rectangle(texture=texture(room_art(kind) if kind else planet_source(name)),pos=(0,0),size=(0,0))
        ring_color=Color(*accent);ring=Line(circle=(0,0,1),width=dp(1.2))
        Color(.25,.6,.8,.28);orbit=Line(circle=(0,0,1),width=dp(.7))
        Color(.95,.29,.24,1 if danger else 0);warning=Line(circle=(0,0,1,25,155),width=dp(2))
        Color(*accent);marker=Line(points=[],width=dp(2))
        Color(*accent[:3],.45);bridge=Rectangle(pos=(0,0),size=(dp(1),dp(5)))
    def update(*_):
        cx=b.center_x;cy=b.y+dp(107);radius=dp(39)
        bridge.pos=(cx-dp(.5),b.y+dp(58));bridge.size=(dp(1),dp(5))
        halo.pos=(cx-radius-dp(6),cy-radius-dp(6));halo.size=(2*(radius+dp(6)),)*2
        planet.pos=(cx-dp(44),cy-dp(44));planet.size=(dp(88),dp(88))
        ring.circle=(cx,cy,radius+dp(5));orbit.circle=(cx,cy,radius+dp(11));warning.circle=(cx,cy,radius+dp(11),25,155)
        title.pos=(b.x,b.y+dp(2));title.size=(b.width,dp(34))
        status_label.pos=(b.x,b.y+dp(38));status_label.size=(b.width,dp(16))
        nameplate.pos=(b.x+dp(6),b.y+dp(2));nameplate.size=(b.width-dp(12),dp(53))
        nameframe.pos=(b.x+dp(3),b.y);nameframe.size=(b.width-dp(6),dp(58))
        marker.points=[cx-7,cy-2,cx-1,cy-8,cx+10,cy+7] if status=='completed' else [cx-7,cy-7,cx+7,cy+7,cx-7,cy+7,cx+7,cy-7] if status=='abandoned' else []
        if kind=='event':marker.points=[]
    b._slay_node_update=update
    def paint_node(*_):
        hover=bool(getattr(b,'_slay_hover',False));down=b.state=='down'
        frame_color.a=.95 if hover or down else .6 if status=='available' else .2
        plate_color.rgba=(*palette()['surface'][:3],.98)
        ring.width=dp(2.1 if hover or down else 1.2);ring_color.a=1 if status in ('available','completed') or hover else .55
    from slay_theme import _BUTTONS
    _BUTTONS.add(b);b._slay_button_paint=paint_node;b.bind(state=paint_node);paint_node()
    b.slay_room_icon=str(room_art(kind)) if kind else ''
    b.bind(pos=update,size=update);update()
    b.slay_planet_source=str(planet_source(name));b.slay_node_caption=title
    if getattr(b,'_tooltip',None) is not None:
        b._tooltip.md_bg_color=(.014,.041,.067,.98)

def refresh_route(manager):
    """Coalesce reward updates after dismissal so the click frame can finish."""
    manager.slay_chart_buttons=();manager.first_check=True;manager.slay_gear_signature=None
    trigger=getattr(manager,'_slay_reward_refresh',None)
    if trigger is None:
        trigger=Clock.create_trigger(manager.build_mission_table,.08)
        manager._slay_reward_refresh=trigger
    trigger()

def endless_chart_nodes(manager,nodes):
    """Page UI history only. Current choices and the complete save stay intact."""
    history=sorted(mid for mid in nodes if mid<0)
    pages=max(1,math.ceil(len(history)/24))
    page=max(0,min(pages-1,getattr(manager,'slay_history_page',0)))
    manager.slay_history_page=page;manager.slay_history_pages=pages
    visible=set(history[page*24:(page+1)*24])
    return {mid:n for mid,n in nodes.items() if mid>=0 or mid in visible}

@ui_read
def build_chart(manager):
    from worlds.sc2 import slay_the_starcraft as slay
    buttons=manager.mission_buttons
    from slay_expedition import enabled as is_adventure
    if is_adventure(manager.ctx):
        from slay_adventure_gear import act_page, attach_route_hud
        page = act_page(manager, slay)
        buttons = [b for b in buttons if (slay.node(manager.ctx,int(b.mission_id)) or {}).get('act') == page]
    from slay_adventure_gear import enabled as gear_enabled,attach_route_hud
    if gear_enabled(manager.ctx):attach_route_hud(manager,slay)
    elif getattr(manager,'slay_gear_strip',None):
        manager.slay_gear_strip.opacity=0;manager.slay_gear_strip.height=0;manager.slay_gear_strip.disabled=True
    from slay_run_options import open_extra_supply
    if slay.endless_mode(manager.ctx) and not manager.launching:open_extra_supply(manager)
    from slay_initial_relics import open_pending
    initial_choice=open_pending(manager) if gear_enabled(manager.ctx) else False
    from slay_battle_supplies import open_reward
    if not initial_choice:open_reward(manager)
    if not buttons:return
    if not getattr(manager,'slay_chart_container',False):
        # The legacy MultiCampaignLayout KV height expression also observes the
        # old table; a plain container gives the chart its own scroll extent.
        old_panel=manager.campaign_panel
        parent=old_panel.parent
        replacement=GridLayout(cols=1,size_hint=(None,None),padding=0)
        if parent:
            parent.remove_widget(old_panel)
            parent.add_widget(replacement)
        manager.campaign_panel=replacement
        manager.slay_chart_container=True
    if getattr(manager,'slay_chart_buttons',())==tuple(buttons) and getattr(manager,'slay_chart',None) and manager.slay_chart.parent and manager.slay_chart_scene.parent is manager.campaign_panel:
        # Original refreshes can restore the compact rectangular-table height.
        # Keep the scroll extent owned by the taller planet chart.
        manager.campaign_panel.height=manager.slay_chart_scene.height
        return
    rows=defaultdict(list)
    for b in buttons:rows[int((slay.node(manager.ctx,int(b.mission_id)) or {}).get('layer',0))].append(b)
    layers=sorted(rows);max_width=max(map(len,rows.values()))
    chart=FloatLayout(size_hint=(None,None),size=(dp(max(950,max_width*228+160)),dp((len(layers))*(205 if slay.endless_mode(manager.ctx) else 235)+125)))
    for b in buttons:
        if b.parent:b.parent.remove_widget(b)
        b.size_hint=(None,None);b.size=(dp(205),dp(165));decorate_node(manager,b);chart.add_widget(b)
    chart.rows=rows;chart.layers=layers
    legend_text='[b]星区航线[/b]    [color=64CAFF]◉ 可选[/color]    [color=65DB8A]◉ 已完成[/color]    [color=EF6E61]◉ 高危[/color]'
    if slay.endless_mode(manager.ctx):
        floor = slay.state(manager.ctx)['endless']['floor'] + 1
        legend_text = ('[b]无尽航线[/b] · 第 %d 层' % floor) if __import__('slay_zhcn').LANGUAGE == 'zhCN' else ('[b]Endless Route[/b] · Floor %d' % floor)
    from slay_expedition import enabled as adventure_mode, lang
    if adventure_mode(manager.ctx):
        frontier=slay.current_frontier(manager.ctx)
        current=slay.node(manager.ctx,frontier[0]) if frontier else {}
        from slay_adventure_gear import ACTS
        from slay_expedition import act_titles
        titles=act_titles(manager.ctx.slay_config, ACTS)
        act_number=max(1,min(len(titles),int(current.get('act',4))))
        act_name=lang(*titles[act_number-1])
        legend_text=lang('[b]Adventure Route[/b]','[b]冒险航线[/b]')+' · '+act_name+' · '+lang('Floor ','第')+str(current.get('act_floor',4)+1)+lang('','层')
    if manager.ctx.data_out_of_date:legend_text+='\n[color=FFAA66]地图或模组数据已过期，请输入 /download_data 更新。[/color]'
    legend=getattr(manager,'slay_fixed_legend',None)
    if legend is None:
        strip=BoxLayout(size_hint_y=None,height=dp(52),padding=[dp(14),dp(4)])
        panel(strip,color=(.018,.048,.075,.96),border=True)
        legend=label(legend_text,font_size=dp(15),halign='left',valign='middle')
        legend.bind(size=lambda widget,value:setattr(widget,'text_size',value))
        strip.add_widget(legend)
        from slay_events import open_effects
        strip.add_widget(control(lang('Event Effects','事件效果'),lambda *_:open_effects(manager),size_hint_x=None,width=dp(94)))
        controls=BoxLayout(size_hint_x=None,width=dp(390),spacing=dp(8))
        def change_zoom(factor=None,fit=False):
            manager.slay_zoom_fit=fit
            if not fit:manager.slay_zoom=max(.05,min(1.5,(getattr(manager,'slay_chart_scatter',None).scale if factor else 1)* (factor or 1)))
            resize=getattr(manager,'slay_chart_resize',None)
            if resize:resize()
        manager.slay_set_zoom=change_zoom
        slider=Slider(min=.05,max=1.5,value=getattr(manager,'slay_zoom',1),size_hint_x=1)
        percent=label('100%',size_hint_x=None,width=dp(62),valign='middle',font_name='SC2Display',font_size=dp(12))
        def slide(_,value):
            if getattr(manager,'slay_sync_zoom',False):return
            manager.slay_zoom_fit=False;manager.slay_zoom=value
            resize=getattr(manager,'slay_chart_resize',None)
            if resize:resize()
        slider.bind(value=slide)
        controls.add_widget(slider);controls.add_widget(percent)
        controls.add_widget(control(lang('Fit View','适应窗口'),lambda *_:change_zoom(fit=True),size_hint_x=None,width=dp(104)))
        manager.slay_zoom_slider=slider;manager.slay_zoom_percent=percent
        strip.add_widget(controls)
        history_nav=BoxLayout(size_hint_x=None,width=0,spacing=dp(4))
        def history_page(delta):
            manager.slay_history_page=max(0,min(getattr(manager,'slay_history_pages',1)-1,getattr(manager,'slay_history_page',0)+delta))
            refresh_route(manager)
        older=control(lang('Earlier','较早航线'),lambda *_:history_page(1))
        newer=control(lang('Recent','较新航线'),lambda *_:history_page(-1))
        history_label=label('',size_hint_x=None,width=dp(42),font_size=dp(12))
        history_nav.add_widget(older);history_nav.add_widget(history_label);history_nav.add_widget(newer)
        strip.add_widget(history_nav)
        manager.slay_history_navigation=(history_nav,older,newer,history_label)
        manager.slay_mission_tab.content.add_widget(strip,index=1)
        manager.slay_fixed_legend=legend
        panel(manager.slay_mission_shell,'ui_screens_zeratul_prologue_starfield_generic_diff.png',color=(.85,.90,1,1),border=False)
    legend.text=legend_text
    nav,older,newer,page_label=manager.slay_history_navigation
    paged=slay.endless_mode(manager.ctx) and getattr(manager,'slay_history_pages',1)>1
    nav.width=dp(194) if paged else 0;nav.opacity=int(paged);nav.disabled=not paged
    older.disabled=getattr(manager,'slay_history_page',0)>=getattr(manager,'slay_history_pages',1)-1
    newer.disabled=getattr(manager,'slay_history_page',0)<=0
    page_label.text=f'{getattr(manager,"slay_history_page",0)+1}/{getattr(manager,"slay_history_pages",1)}'
    manager.campaign_panel.clear_widgets();manager.campaign_panel.cols=1
    scene=FloatLayout(size_hint=(None,None))
    scaled=Scatter(size_hint=(None,None),size=chart.size,do_translation=False,do_rotation=False,do_scale=False,auto_bring_to_front=False)
    scaled.add_widget(chart);scene.add_widget(scaled)
    manager.campaign_panel.add_widget(scene)
    manager.slay_chart_scene=scene;manager.slay_chart_scatter=scaled
    scroll=manager.campaign_scroll_panel
    # Remove the legacy table's side gutters and expose the full lower viewport.
    if scroll.parent:
        for sibling in list(scroll.parent.children):
            if sibling is not scroll:scroll.parent.remove_widget(sibling)
    scroll.size_hint_x=1
    scroll.do_scroll_x=True;scroll.do_scroll_y=True
    scroll.scroll_type=['content'];scroll.bar_width=0
    scroll.scroll_x=.5;scroll.scroll_y=0
    if not getattr(scroll,'slay_wheel_zoom_bound',False):
        def wheel_zoom(widget,touch):
            if widget.collide_point(*touch.pos) and getattr(touch,'is_mouse_scrolling',False):
                direction=getattr(touch,'button','')
                if direction in ('scrollup','scrolldown'):
                    manager.slay_set_zoom(1/1.12 if direction=='scrollup' else 1.12)
                return True
            return False
        scroll.bind(on_touch_down=wheel_zoom)
        scroll.slay_wheel_zoom_bound=True
    manager.campaign_panel.size_hint_x=None
    manager.slay_chart=chart;manager.slay_chart_buttons=tuple(buttons)
    manager.slay_chart_lines=None
    graph_data={int(b.mission_id):dict(slay.node(manager.ctx,int(b.mission_id)) or {}) for b in buttons}
    preferred=slay.route_layout_x_fractions(manager.ctx)
    topology=slay.route_horizontal_positions(manager.ctx) if not preferred else {}
    if not preferred and topology:
        low=min(topology.values());span=max(1.0,max(topology.values())-low)
        preferred={mid:.12+.76*(value-low)/span for mid,value in topology.items()}
    floor_labels = {}
    if slay.endless_mode(manager.ctx):
        for layer in layers:
            caption = label(('第 %d 层' % (layer+1)) if __import__('slay_zhcn').LANGUAGE == 'zhCN' else ('Floor %d' % (layer+1)), size_hint=(None,None),size=(dp(95),dp(35)),color=(.4,.8,1,1))
            chart.add_widget(caption)
            floor_labels[layer] = caption
    def layout(*_):
        chart.width=max(manager.campaign_scroll_panel.width,dp((3 if slay.endless_mode(manager.ctx) else max_width)*228+160))
        scale=min(manager.campaign_scroll_panel.width/chart.width,manager.campaign_scroll_panel.height/chart.height) if getattr(manager,'slay_zoom_fit',False) else getattr(manager,'slay_zoom',1)
        scene.size=(max(chart.width*scale,scroll.width),max(chart.height*scale,scroll.height))
        scaled.size=chart.size;scaled.scale=scale
        chart.pos=(0,0)
        # Scatter.pos is its transformed bounding-box origin (not the unscaled origin).
        scaled.pos=((scene.width-chart.width*scale)/2,(scene.height-chart.height*scale)/2)
        manager.campaign_panel.size=scene.size
        manager.slay_sync_zoom=True
        manager.slay_zoom_slider.min=min(.05,scroll.height/chart.height,scroll.width/chart.width)
        manager.slay_zoom_slider.value=scale
        manager.slay_zoom_percent.text=f'{scale:.0%}'
        manager.slay_sync_zoom=False
        scroll.scroll_x=.5
        positions=resolve_endless_positions(graph_data,chart.width) if slay.endless_mode(manager.ctx) else resolve_route_positions(graph_data,chart.width,preferred)
        for b in buttons:
            cx,y=positions[int(b.mission_id)]
            b.pos=(cx-b.width/2,y)
        for index, layer in enumerate(layers):
            if layer in floor_labels:floor_labels[layer].pos=(dp(8),dp(95+index*205))
        manager.draw_slay_edges()
    manager.campaign_scroll_panel.bind(size=layout)
    # Unbind the previous chart's resize callback when it is replaced.
    old=getattr(manager,'slay_chart_resize',None)
    if old:manager.campaign_scroll_panel.unbind(size=old)
    manager.slay_chart_resize=layout
    layout()
    from slay_expedition import enabled as adventure_mode
    if adventure_mode(manager.ctx):
        # Native table rebuilds change the viewport height before our chart is
        # attached. Discard that temporary overscroll and reveal the frontier.
        def focus_frontier(*_):
            if manager.slay_chart is not chart:return
            frontier=set(slay.current_frontier(manager.ctx))
            active=[b for b in buttons if int(b.mission_id) in frontier]
            y=min((b.y for b in active),default=0)*scaled.scale
            extent=max(0,scene.height-scroll.height)
            scroll.scroll_y=max(0,min(1,(y-dp(35))/extent)) if extent else 0
            if scroll.effect_y:
                scroll.effect_y.velocity=0
                scroll.effect_y.value=scroll.effect_y.max*scroll.scroll_y
        Clock.schedule_once(focus_frontier,.1)
        Clock.schedule_once(focus_frontier,.3)
    header=getattr(manager,'slay_header',None)
    if header:
        balance=getattr(manager,'slay_credit_label',None)
        if balance is not None and balance.parent is header and not getattr(manager,'slay_credit_badge',None):
            from kivy.uix.image import Image
            from slay_theme import ASSETS
            index=header.children.index(balance)
            badge=BoxLayout(size_hint_x=None,width=dp(172),spacing=dp(7),padding=(dp(10),dp(4)))
            panel(badge)
            badge.add_widget(Image(source=str(ASSETS/'icons/icon-mineral-nobg.png'),size_hint_x=None,width=dp(28),fit_mode='contain'))
            header.remove_widget(balance)
            balance.size_hint_x=1;balance.font_size=dp(15)
            badge.add_widget(balance);header.add_widget(badge,index=index)
            manager.slay_credit_badge=badge
        for w in header.children:
            if isinstance(w,Button):button(w)

def resolve_endless_positions(nodes,width):
    """Three persistent columns and an exact baseline per floor; history keeps its chosen column."""
    layers=sorted({int(data.get('layer',0)) for data in nodes.values()})
    row_index={layer:index for index,layer in enumerate(layers)}
    margin=dp(160)
    def center(data):
        count=max(2,int(data.get('lane_count',3)))
        lane=max(0,min(count-1,int(data.get('lane',1))))
        return margin+(width-2*margin)*lane/(count-1)
    return {mid:(center(data),dp(30+row_index[int(data.get('layer',0))]*205))
            for mid,data in nodes.items()}


def adventure_route_fractions(nodes):
    """Preserve new planar lanes; untangle legacy display without editing edges."""
    from itertools import permutations,combinations
    if nodes and all('route_x' in data for data in nodes.values()):
        return {mid:float(data['route_x']) for mid,data in nodes.items()}
    rows=defaultdict(list)
    for mid,data in nodes.items():rows[int(data.get('layer',0))].append(mid)
    previous={};history=[]
    for layer in sorted(rows):
        mids=sorted(rows[layer],key=lambda mid:(nodes[mid].get('lane',0),mid))
        if len(mids)>3:
            # Legacy wide rows retain their order rather than factorial work.
            states=[{mid:.25+.5*i/max(1,len(mids)-1) for i,mid in enumerate(mids)}]
        else:
            slots=[(.5,)] if len(mids)==1 else list(combinations((.25,.5,.75),len(mids)))
            states=[dict(zip(order,xs)) for order in permutations(mids) for xs in slots]
        current={};back={}
        for index,state in enumerate(states):
            best=None
            for pi,(cost,prior) in previous.items():
                edges=[(a,b) for a in prior for b in nodes[a].get('next',[]) if b in state]
                crossings=sum((prior[a]-prior[c])*(state[b]-state[d])<0
                              for (a,b),(c,d) in combinations(edges,2))
                distance=sum(((state[b]-prior[a])*4)**2 for a,b in edges)
                candidate=(cost+crossings*10000+distance,pi)
                if best is None or candidate<best:best=candidate
            # A slight centering preference resolves equivalent diagrams.
            balance=abs(sum(state.values())/len(state)-.5)*.01
            current[index]=((best[0] if best else 0)+balance,state)
            back[index]=best[1] if best else None
        history.append((current,back));previous=current
    result={}
    index=min(previous,key=lambda i:previous[i][0]) if previous else None
    for states,back in reversed(history):
        result.update(states[index][1]);index=back[index]
    return result


def resolve_route_positions(nodes,width,preferred=None):
    """Compact lane-based Adventure chart; retain other modes' layouts."""
    preferred=preferred or {};rows=defaultdict(list)
    adventure=any(data.get('act') for data in nodes.values())
    if adventure:preferred=adventure_route_fractions(nodes)
    for mid,data in nodes.items():rows[int(data.get('layer',0))].append(mid)
    lanes=[float(data.get('lane',0)) for data in nodes.values()];lo=min(lanes,default=0);span=max(1,max(lanes,default=1)-lo)
    out={};margin=dp(120);gap=dp(228)
    for index,layer in enumerate(sorted(rows)):
        targets={}
        for mid in rows[layer]:
            data=nodes[mid];fraction=preferred.get(mid,.12+.76*(float(data.get('lane',0))-lo)/span)
            if data.get('act') and len(rows[layer]) == 1:
                targets[mid] = width / 2
                continue
            if adventure:
                pitch=min(dp(300),max(gap,(width-2*margin)/2))
                targets[mid]=width/2+(float(fraction)-.5)*4*pitch
            else:
                offset=((int(mid)*37+layer*19)%61-30)*dp(1)
                targets[mid]=max(margin,min(width-margin,float(fraction)*width+offset))
        ordered=sorted(rows[layer],key=lambda mid:(targets[mid],float(nodes[mid].get('lane',0)),mid))
        xs=[targets[mid] for mid in ordered]
        for i in range(1,len(xs)):xs[i]=max(xs[i],xs[i-1]+gap)
        if xs and xs[-1]>width-margin:
            xs[-1]=width-margin
            for i in range(len(xs)-2,-1,-1):xs[i]=min(xs[i],xs[i+1]-gap)
        if xs and xs[0]<margin:
            delta=margin-xs[0];xs=[x+delta for x in xs]
        for mid,x in zip(ordered,xs):
            out[mid]=(x,dp(30+index*235))
    return out

def draw_edges(manager,*_):
    from worlds.sc2 import slay_the_starcraft as slay
    chart=getattr(manager,'slay_chart',None)
    if chart is None or chart.parent is None:return
    old=getattr(manager,'slay_chart_lines',None)
    if old:chart.canvas.before.remove(old)
    group=InstructionGroup();by_id={int(b.mission_id):b for b in manager.slay_chart_buttons}
    traversed=slay.traversed_edge_pairs(manager.ctx);count=0
    statuses={mid:getattr(b,'_slay_visual_key',('', 'future'))[1] for mid,b in by_id.items()}
    edges=[]
    for src,dst in slay.edge_pairs(manager.ctx):
        a=by_id.get(src);b=by_id.get(dst)
        if a is None or b is None:continue
        selected=(src,dst) in traversed
        reachable=statuses.get(src) in ('completed','selected') and statuses.get(dst) in ('available','selected')
        abandoned='abandoned' in (statuses.get(src),statuses.get(dst))
        rank=2 if selected else 1 if reachable else 0
        edges.append((rank,src,dst,a,b,abandoned))
    outgoing={};incoming={};curves=[]
    for rank,src,dst,a,b,abandoned in edges:
        # A route begins on the bright upper ring and meets the lower edge of
        # the target nameplate. Shared twelve-pixel stems make branching and
        # merging a single connected network instead of overlapping loose ends.
        sx,sy=a.center_x,a.y+dp(151);dx,dy=b.center_x,b.y+dp(2)
        stem=min(dp(12),max(dp(2),(dy-sy)/4))
        start=(sx,sy+stem);end=(dx,dy-stem)
        rise=max(dp(8),(end[1]-start[1])*.5)
        segments=max(48,min(192,int((abs(dx-sx)+abs(dy-sy))/dp(3))))
        points=[]
        for i in range(segments+1):
            t=i/segments;u=1-t
            points.append((u*u*u*start[0]+3*u*u*t*start[0]+3*u*t*t*end[0]+t*t*t*end[0],
                           u*u*u*start[1]+3*u*u*t*(start[1]+rise)+3*u*t*t*(end[1]-rise)+t*t*t*end[1]))
        curves.append((rank,abandoned,points))
        for ports,key,points in ((outgoing,src,[(sx,sy),start]),(incoming,dst,[end,(dx,dy)])):
            previous=ports.get(key)
            if previous is None or rank>previous[0] or (previous[1] and not abandoned):ports[key]=(rank,abandoned,points)
        count+=1
    def paint_wire(rank,abandoned,points):
        accent=palette()['accent'][:3]
        color=(.34,.86,.63) if rank==2 else accent if rank==1 else tuple(c*.62 for c in accent)
        opacity=.9 if rank==2 else .75 if rank==1 else .15 if abandoned else .48
        width=dp(3.8 if rank==2 else 3.1 if rank==1 else 2.4)
        if rank:
            group.add(Color(*color,.06));group.add(stroke_mesh(points,dp(7)))
        group.add(Color(*color,opacity));group.add(stroke_mesh(points,width))
    for rank,abandoned,points in sorted(curves+list(outgoing.values())+list(incoming.values()),key=lambda wire:wire[0]):
        paint_wire(rank,abandoned,points)
    manager.slay_wire_geometry={'curves':[points for _,_,points in curves],
                               'outgoing':{mid:points for mid,(_,_,points) in outgoing.items()},
                               'incoming':{mid:points for mid,(_,_,points) in incoming.items()}}
    chart.canvas.before.add(group);manager.slay_chart_lines=group;manager.slay_chart_edge_count=count


def install_tooltip_lifecycle():
    from kivymd.uix.tooltip import MDTooltip
    from kivy.core.window import Window
    from kivy.animation import Animation
    from kivy.uix.modalview import ModalView
    from kvui import TooltipLabel
    from weakref import ref
    if getattr(MDTooltip,'_slay_lifecycle_fixed',False):return
    original_display=MDTooltip.display_tooltip
    active={'owner':None,'tip':None,'watch':None}
    def hide(*_):
        owner=active['owner']() if active['owner'] else None
        tip=active['tip']
        if owner:
            for callback in (owner.display_tooltip,owner.animation_tooltip_show,owner.animation_tooltip_dismiss):Clock.unschedule(callback)
            if hasattr(owner,'showing_tooltip'):owner.showing_tooltip=False
            if hasattr(owner,'hovered'):owner.hovered=False
            # Rich-text links only recreate their popup when this reference is clear.
            if isinstance(owner,TooltipLabel):owner._tooltip=None
        if tip:
            Animation.cancel_all(tip)
            if tip.parent:tip.parent.remove_widget(tip)
        if active['watch']:active['watch'].cancel()
        active.update(owner=None,tip=None,watch=None)
    def hovered(widget):
        if not widget or not widget.get_root_window():return False
        inspect_locked=hasattr(widget,'mission_id')
        if widget.disabled and not inspect_locked:return False
        pos=Window.mouse_pos
        if not widget.collide_point(*widget.to_widget(*pos)):return False
        ancestor=widget
        lineage=[]
        while ancestor is not None and ancestor is not Window:
            lineage.append(ancestor)
            if ancestor.opacity<=0 or (ancestor.disabled and not (ancestor is widget and inspect_locked)):return False
            if isinstance(ancestor,ScrollView):
                # ScrollView.to_widget applies the content translation. Clipping
                # must use its viewport rectangle in parent coordinates instead.
                x,y=ancestor.parent.to_widget(*pos) if ancestor.parent is not Window else pos
                if not ancestor.collide_point(x,y):return False
            ancestor=ancestor.parent
        modal=next((w for w in Window.children if isinstance(w,ModalView)),None)
        return modal is None or modal in lineage
    def watch(*_):
        owner=active['owner']() if active['owner'] else None
        if not hovered(owner):hide();return False
    def display_tooltip(widget,*args):
        if not hovered(widget):return
        tip=widget._tooltip
        if tip is None:return
        owner=active['owner']() if active['owner'] else None
        if owner is not widget or active['tip'] is not tip:hide()
        tip.pos_hint={}
        tip.font_size=dp(13)
        tip.padding=[dp(14),dp(10),dp(14),dp(10)]
        tip.text_size=(min(dp(500),Window.width-dp(56)),None)
        tip.theme_bg_color='Custom';tip.theme_text_color='Custom'
        tip.md_bg_color=palette()['base'];tip.text_color=palette()['text'];tip.color=palette()['text']
        if hasattr(tip,'radius'):tip.radius=[dp(4)]*4
        if not getattr(tip,'_slay_tip_frame',False):
            panel(tip,color=(*palette()['base'][:3],.98))
            tip._slay_tip_frame=True
        active.update(owner=ref(widget),tip=tip)
        widget.tooltip_display_delay=.12
        result=original_display(widget,*args)
        def place_after_layout(*_):
            if active['tip'] is tip and tip.parent:tip.pos=anchored(widget)
        Clock.schedule_once(place_after_layout,0)
        Clock.schedule_once(place_after_layout,.2)
        if not active['watch']:active['watch']=Clock.schedule_interval(watch,.1)
        return result
    def remove_tooltip(widget,*_):
        for callback in (widget.display_tooltip,widget.animation_tooltip_show,widget.animation_tooltip_dismiss):Clock.unschedule(callback)
        owner=active['owner']() if active['owner'] else None
        if owner is widget:hide()
        else:
            tip=widget._tooltip
            if tip:
                Animation.cancel_all(tip)
                if tip.parent:tip.parent.remove_widget(tip)
    def anchored(widget):
        x,y=Window.mouse_pos;tip=widget._tooltip
        return (max(dp(8),min(x+dp(16),Window.width-tip.width-dp(8))),
                max(dp(8),min(y-tip.height-dp(12),Window.height-tip.height-dp(8))))
    MDTooltip.adjust_tooltip_position=anchored
    MDTooltip.display_tooltip=display_tooltip
    MDTooltip.remove_tooltip=remove_tooltip
    MDTooltip._slay_lifecycle_fixed=True
    Window.bind(mouse_pos=watch,on_cursor_leave=hide,on_touch_down=lambda *_:hide())

def route_notice(manager,mid):
    """Explain locked route clicks without advancing or bypassing AP rules."""
    from worlds.sc2 import slay_the_starcraft as slay
    from slay_expedition import lang, ROOM_NAMES, hidden
    from slay_initial_relics import enabled as choices_enabled,pending,open_pending
    if choices_enabled(manager.ctx) and pending(slay,manager.ctx):
        if open_pending(manager):return getattr(manager,'slay_initial_choice_popup',None)
    status=slay.node_status(manager.ctx,mid)
    if status=='completed':
        message=lang('This mission has already been completed. Choose an available node.','该关卡已经完成，请选择标记为“可选”的节点。')
    elif status=='abandoned':
        message=lang('This branch was closed by your earlier route choice. Choose an available node.','此前的路线选择已关闭这条分支，请选择标记为“可选”的节点。')
    else:
        frontier=slay.current_frontier(manager.ctx)
        choices=[]
        for candidate in frontier:
            data=slay.node(manager.ctx,candidate) or {}
            kind=data.get('room_type')
            name=lang(*ROOM_NAMES[kind]) if kind in ROOM_NAMES else (lang('Uncharted Battle','未知战斗') if hidden(slay,manager.ctx,candidate) else tr(data.get('mission_name','')))
            if name and name not in choices:choices.append(name)
        if status in ('future','loading'):
            message=lang('Complete the current node first. Available now: ','请先完成当前节点。当前可前往：')+lang(', ','、').join(choices)
        else:
            message=lang('The mission is not ready to launch. Check the connection and mission requirements in the Run Log.','该关卡尚未满足启动条件，请查看运行日志中的连接状态与关卡要求。')
    body=BoxLayout(orientation='vertical',padding=dp(18),spacing=dp(12));panel(body,border=False)
    body.add_widget(label(message,halign='left',valign='middle'))
    pop=Popup(title=lang('Route Status','航线状态'),content=body,size_hint=(.65,.35))
    body.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(36)))
    pop.open()
    return pop

def recover_route_modal(manager):
    # A removed popup must not leave every route node disabled indefinitely.
    if not getattr(manager,'slay_modal_open',False):return
    from kivy.core.window import Window
    from kivy.uix.modalview import ModalView
    if not any(isinstance(w,ModalView) and getattr(w,'_is_open',False) for w in Window.children):
        manager._slay_end_modal()

def refresh_dehaka_header(manager, slay):
    from slay_dehaka_genetics import enabled as dehaka_enabled
    header=getattr(manager,'slay_header',None)
    current=getattr(manager,'slay_dehaka_button',None)
    if header is None or not dehaka_enabled(manager.ctx):
        if current is not None and current.parent is not None:current.parent.remove_widget(current)
        return
    inventory=getattr(manager,'slay_inventory_button',None)
    if current is None:
        def open_evolution(*_):
            __import__('slay_dehaka_ui').open_panel(manager)
        fallback_font=str(Path('C:/Windows/Fonts/msyh.ttc')) if Path('C:/Windows/Fonts/msyh.ttc').is_file() else str(Path(__file__).with_name('slay_fonts')/'NotoSansCJKsc-Regular.otf')
        current=control('原始进化腔',open_evolution,size_hint_x=None,width=dp(110),font_name=getattr(inventory,'font_name',fallback_font))
        current.tooltip_text='原始进化腔 · 原始器官与基因改造'
        manager.slay_dehaka_button=current
    if current.parent is not header:
        if current.parent is not None:current.parent.remove_widget(current)
        header.add_widget(current,index=header.children.index(inventory) if inventory is not None and inventory.parent is header else 0)
    elif inventory is not None and inventory.parent is header and header.children.index(current)!=header.children.index(inventory)-1:
        header.remove_widget(current)
        header.add_widget(current,index=header.children.index(inventory))
    current.disabled=not slay.state_ready(manager.ctx) or bool(getattr(manager,'launching',False))

def install(module):
    install_tooltip_lifecycle()
    cls=module.SC2Manager
    if getattr(cls,'_slay_command_ui_installed',False):return
    original_end_modal=cls._slay_end_modal
    def _slay_end_modal(manager,*args):
        original_end_modal(manager,*args)
        from slay_initial_relics import request_pending
        request_pending(manager)
        # Nodes can change while a popup is dismissing (signal -> battle).
        # Restore the current route information rather than its opening snapshot.
        for b in manager.mission_buttons:
            if hasattr(b,'_slay_latest_route_tooltip'):
                b.tooltip_text=b._slay_latest_route_tooltip
    cls._slay_end_modal=_slay_end_modal
    original_shop_dismissed=cls._slay_shop_dismissed
    def _slay_shop_dismissed(manager,popup,*args):
        current=getattr(manager,'slay_shop_popup',None)
        if current is not None and current is not popup and getattr(current,'_is_open',False):return
        original_shop_dismissed(manager,popup,*args)
    cls._slay_shop_dismissed=_slay_shop_dismissed
    original_finish_launching=cls.finish_launching
    def finish_launching(manager,dt):
        task=getattr(manager.ctx,'sc2_run_task',None)
        bot=getattr(manager.ctx,'last_bot',None)
        if task is not None and not task.done() and (bot is None or not bot.setup_done):
            manager.build_mission_table(0)
            Clock.schedule_once(manager.finish_launching,1)
            return
        original_finish_launching(manager,dt)
    cls.finish_launching=finish_launching
    original_promote=cls._slay_promote_reroll_cache
    def promote(manager,cache,new_stock):
        from worlds.sc2 import slay_the_starcraft as slay
        expected=dict(slay.shop_sections(manager.ctx,new_stock)).get('Talent Bundles',[])
        cached=dict((cache or {}).get('next_reroll_sections',())).get('Talent Bundles',[])
        if expected!=cached:return False
        return original_promote(manager,cache,new_stock)
    cls._slay_promote_reroll_cache=promote
    original_build=cls.build_mission_table
    # Kivy WeakMethod resolves scheduled bound methods by their __name__.
    # Keep the public name: calling this "build" redirects Clock to App.build.
    @ui_read
    def build_mission_table(manager,dt):
        recover_route_modal(manager)
        from worlds.sc2 import slay_the_starcraft as slay
        if slay.enabled(manager.ctx) and manager.launching:
            from worlds.sc2.mission_tables import lookup_id_to_mission
            from slay_expedition import lang
            view=getattr(manager,'slay_launch_label',None)
            if view is None:
                view=label('',font_size=dp(20),halign='center',valign='middle')
                manager.slay_launch_label=view
            if view.parent is not manager.campaign_panel:
                manager.clear_tooltip();manager.slay_chart_buttons=()
                manager.campaign_panel.clear_widgets();manager.campaign_panel.add_widget(view)
            manager.campaign_panel.size=(manager.campaign_scroll_panel.width,manager.campaign_scroll_panel.height)
            view.text=lang('Launching game: ','正在启动游戏：')+tr(lookup_id_to_mission[manager.launching].mission_name)+'\n'+str(getattr(manager.ctx,'slay_launch_stage',''))
            view.text_size=view.size
            return
        if (slay.endless_mode(manager.ctx) or (getattr(manager.ctx,'slay_config',None) or {}).get('game_mode')=='expedition') and slay.state_ready(manager.ctx) and not manager.launching:
            # Dynamic routes use their own node widgets. Do not build the hidden
            # rectangular AP table just to immediately discard it for the chart.
            nodes=slay.nodes(manager.ctx)
            if slay.endless_mode(manager.ctx):
                nodes=endless_chart_nodes(manager,nodes)
            else:
                from slay_adventure_gear import act_page
                page=act_page(manager,slay)
                nodes={mid:n for mid,n in nodes.items() if n.get('act')==page}
            signature=(id(manager.ctx.slay_config),slay.ui_signature(manager.ctx),frozenset(manager.ctx.checked_locations),frozenset(manager.ctx.missing_locations),tuple((mid,repr(n)) for mid,n in sorted(nodes.items())))
            if getattr(manager,'_slay_dynamic_route_signature',None)!=signature:
                manager.clear_tooltip();manager.slay_chart_buttons=()
                cache=getattr(manager,'_slay_route_buttons',{})
                from worlds.sc2.client_gui import MissionButton
                buttons=[]
                for mid,n in nodes.items():
                    b=cache.get(mid)
                    if b is None:
                        b=MissionButton(text='',mission_id=mid)
                        b.bind(on_press=manager.mission_callback)
                        cache[mid]=b
                    from slay_expedition import hidden
                    if mid>0 and not n.get('room_type') and not hidden(slay,manager.ctx,mid):
                        locations=manager.sort_unfinished_locations(mid)[0]
                        b.tooltip_text=slay.mission_tooltip_section(manager.ctx,mid,locations)
                    else:b.tooltip_text=tr(n['mission_name'])
                    b.disabled=mid<0 and n.get('room_type')!='event'
                    buttons.append(b)
                manager._slay_route_buttons={b.mission_id:b for b in buttons}
                manager.mission_buttons=buttons;manager._slay_dynamic_route_signature=signature
            manager._slay_refresh_header()
            refresh_dehaka_header(manager,slay)
            shop_button=getattr(manager,'slay_shop_button',None)
            if shop_button:
                from slay_expedition import merchant_open
                available=bool(manager.ctx.slay_config.get('developer_mode') or merchant_open(slay,manager.ctx))
                shop_button.opacity=1 if available or slay.endless_mode(manager.ctx) else 0
                shop_button.size_hint_x=None;shop_button.width=dp(110) if shop_button.opacity else 0
                shop_button.disabled=not (available or slay.endless_mode(manager.ctx))
            build_chart(manager);manager.first_check=False
            return
        original_build(manager,dt)
        if manager.launching:
            from slay_zhcn import LANGUAGE
            from worlds.sc2.mission_tables import lookup_id_to_mission
            manager.campaign_panel.size=(manager.campaign_scroll_panel.width,manager.campaign_scroll_panel.height)
            for child in manager.campaign_panel.children:
                if isinstance(child,Label):
                    name=tr(lookup_id_to_mission[manager.launching].mission_name)
                    child.text=('正在启动游戏：' if LANGUAGE=='zhCN' else 'Launching game: ')+name+'\n'+str(getattr(manager.ctx,'slay_launch_stage',''))
            return
        header=getattr(manager,"slay_header",None)
        from slay_expedition import enabled as adventure_mode, merchant_open
        shop_button=getattr(manager,'slay_shop_button',None)
        if shop_button:
            available=bool(manager.ctx.slay_config.get('developer_mode') or not adventure_mode(manager.ctx) or merchant_open(slay,manager.ctx))
            shop_button.opacity=int(available)
            shop_button.size_hint_x=None;shop_button.width=dp(110) if available else 0
            shop_button.disabled=not available
        inventory_button=getattr(manager,'slay_inventory_button',None)
        if inventory_button:
            inventory_button.size_hint_x=None;inventory_button.width=dp(110)
        refresh_dehaka_header(manager,slay)
        run_name=getattr(manager,"slay_run_name",None)
        if header is not None and header.children and run_name:
            title=header.children[-1]
            title.markup=False
            from slay_zhcn import LANGUAGE
            from slay_zhcn import protect_display_text
            run_name=protect_display_text(run_name)
            title.text=("Adventure " + run_name[len("冒险 "):]) if LANGUAGE == "enUS" and re.fullmatch(r"冒险 [0-9a-f]{16}",run_name) else run_name
            title.shorten=True
            title.size_hint_x=1;title.halign='left'
            title.text_size=title.size
        from worlds.sc2 import slay_the_starcraft as slay
        if slay.enabled(manager.ctx) and not manager.launching:
            # Keep locked nodes inspectable. Eligibility stays in the callback
            # and AP commit checks, instead of silently swallowing mouse clicks.
            if not getattr(manager,'slay_modal_open',False):
                for node_button in manager.mission_buttons:node_button.disabled=False
            if slay.endless_mode(manager.ctx):
                frontier = set(slay.current_frontier(manager.ctx))
                current = [b for b in manager.mission_buttons if int(b.mission_id) in frontier]
                history_buttons = getattr(manager, 'slay_history_buttons', {})
                class HistoryButton(Button):
                    showing_tooltip = False
                    def remove_tooltip(self): pass
                for index, node_data in enumerate(slay.state(manager.ctx)['endless']['history']):
                    mid = -(index+1)
                    if mid not in history_buttons:
                        b = HistoryButton(disabled=True)
                        b.mission_id = mid
                        if node_data.get('room_type')=='event':b.bind(on_press=manager.mission_callback)
                        history_buttons[mid] = b
                    current.append(history_buttons[mid])
                manager.slay_history_buttons = history_buttons
                manager.mission_buttons = current
            build_chart(manager)
            from slay_expedition import enabled as adventure_mode, summary, lang
            from slay_battle_supplies import pending as pending_battle_rewards
            if adventure_mode(manager.ctx) and slay.state_ready(manager.ctx) and not slay.current_frontier(manager.ctx) and not pending_battle_rewards(slay,manager.ctx) and getattr(manager,'slay_results_run',None)!=manager.ctx.slay_config.get('run_id'):
                manager.slay_results_run=manager.ctx.slay_config.get('run_id')
                body=BoxLayout(orientation='vertical',padding=dp(18),spacing=dp(12))
                body.add_widget(label(summary(slay,manager.ctx),halign='left',valign='top'))
                pop=Popup(title=lang('Adventure Complete','冒险完成'),content=body,size_hint=(.65,.85),auto_dismiss=False)
                manager.slay_results_popup=pop
                body.add_widget(control(lang('Close','关闭'),lambda *_:pop.dismiss(),size_hint_y=None,height=dp(40)))
                pop.open()
    cls.build_mission_table=build_mission_table
    original_callback=cls.mission_callback
    def mission_callback(manager,button):
        from worlds.sc2 import slay_the_starcraft as slay
        from slay_expedition import hidden
        recover_route_modal(manager)
        if getattr(manager,'slay_modal_open',False):return
        if slay.enabled(manager.ctx) and getattr(getattr(button,'last_touch',None),'button','left')!='right':
            from slay_adventure_shop import reveal
            reveal(slay,manager.ctx,int(button.mission_id))
        kind=(slay.node(manager.ctx,int(button.mission_id)) or {}).get('room_type')
        if (slay.enabled(manager.ctx) and not slay.can_launch(manager.ctx,int(button.mission_id))
            and not (kind=='event' and slay.node_status(manager.ctx,int(button.mission_id))=='completed')):
            route_notice(manager,int(button.mission_id));return
        if hidden(slay,manager.ctx,int(button.mission_id)):
            route_notice(manager,int(button.mission_id));return
        if kind and slay.can_launch(manager.ctx,int(button.mission_id)):
            from slay_battle_supplies import expire
            expire(slay,manager.ctx,int(button.mission_id))
        if kind in ('gift','merchant'):
            from slay_expedition import open_room
            open_room(manager,int(button.mission_id));return
        if kind:
            if kind=='chest':open_treasure(manager,int(button.mission_id))
            elif kind=='event':
                from slay_events import open_event
                open_event(manager,int(button.mission_id))
            return
        def launch_original(target=button):
            try:
                original_callback(manager,target)
            except Exception as exc:
                import logging
                logging.getLogger('Starcraft2').exception('Route click failed')
                manager.ctx.gui_error(tr('关卡启动失败'),str(exc))
                return
            if manager.launching:manager.build_mission_table(0)
            elif getattr(getattr(target,'last_touch',None),'button','left')!='right':
                route_notice(manager,int(target.mission_id))
        if (slay.enabled(manager.ctx) and not manager.launching
            and getattr(getattr(button,'last_touch',None),'button','left')!='right'):
            from slay_mission_briefing import open_briefing
            from types import SimpleNamespace
            target=SimpleNamespace(mission_id=int(button.mission_id),last_touch=SimpleNamespace(button='left'))
            open_briefing(manager,int(button.mission_id),lambda:launch_original(target))
            return
        launch_original()
    cls.mission_callback=ui_read(mission_callback)
    original_edges=cls.draw_slay_edges
    def draw_slay_edges(manager,*args):
        if getattr(manager,'slay_chart',None) is not None:draw_edges(manager,*args)
        else:original_edges(manager,*args)
    cls.draw_slay_edges=draw_slay_edges
    # Kivy WeakMethod resolves bound callbacks by their original method name.
    def open_slay_shop(manager,*args,**kwargs):
        return open_console(manager,True)
    def open_slay_inventory(manager,*args,**kwargs):
        return open_console(manager,False)
    cls.open_slay_shop=open_slay_shop
    cls.open_slay_inventory=open_slay_inventory
    # Original wallet, sale, eligibility and purchase logic updates the visible card buttons.
    @ui_read
    def _slay_prewarm_shop(manager,*_):
        from worlds.sc2 import slay_the_starcraft as s
        manager.slay_shop_prewarm_event=None
        if not s.enabled(manager.ctx) or not s.state_ready(manager.ctx):return
        sales=set(s.shop_sale_items(manager.ctx,preserve=True));sections=s.shop_sections(manager.ctx)
        names=list(dict.fromkeys(n for _,items in sections for n in items))
        # Immutable item metadata is reused across purchases and shop reopens.
        from slay_zhcn import LANGUAGE
        metadata=getattr(manager,'_slay_entry_metadata',None)
        if metadata is None or getattr(manager,'_slay_entry_language',None)!=LANGUAGE:
            metadata={};manager._slay_entry_metadata=metadata;manager._slay_entry_language=LANGUAGE
        for n in names:
            if n not in metadata:metadata[n]=(s.shop_entry_description(n),s.shop_entry_display_name(n),s.shop_entry_icon(n))
        data={n:metadata[n] for n in names}
        signature=manager._slay_shop_cache_signature()
        manager.slay_shop_cache_signature=signature
        manager.slay_shop_cache=dict(signature=signature,sale_items=sales,sections=sections,
            render_states=s.shop_render_states(manager.ctx,names),entry_data=data,
            next_reroll_stock=[],next_reroll_sections=[],next_reroll_sale_items=set(),next_reroll_entry_data={})
    cls._slay_prewarm_shop=_slay_prewarm_shop
    original_buy=cls._slay_buy
    @ui_read
    def _slay_buy(manager,item_name,popup):
        from worlds.sc2 import slay_the_starcraft as s
        from slay_adventure_shop import ITEMS,footer
        if item_name in ITEMS:
            ok,message=s.purchase(manager.ctx,item_name)
            if ok:
                manager._slay_invalidate_shop_cache()
                open_console(manager,True,refresh=True)
            else:manager.ctx.gui_error(tr('无法购买'),message)
            return
        before=s.state(manager.ctx).get('spent',0)
        result=original_buy(manager,item_name,popup)
        from slay_initial_relics import pending,request_pending
        if pending(s,manager.ctx):
            # A purchased pickup choice must become visible immediately, rather
            # than waiting invisibly behind the still-open shop modal.
            popup.dismiss()
            request_pending(manager)
            return result
        console=getattr(popup,'slay_console',None)
        if console and console.shop and not console.sale and s.state(manager.ctx).get('spent',0)!=before:
            visible={n for _,names in s.shop_sections(manager.ctx) for n in names}
            removed=set(console.entries)-visible
            if removed:
                scroll=console.scroll.scroll_y
                console.sections=[(category,[n for n in names if n in visible]) for category,names in console.sections]
                for n in removed:console.entries.pop(n,None)
                for category,names in console.sections:
                    if category in console.category_buttons:console.category_buttons[category].text=f'{tr(category)}  {len(names)}'
                console.render();Clock.schedule_once(lambda _:setattr(console.scroll,'scroll_y',scroll),0)
                if not visible:console.inspect_title.text='';console.inspect_text.text='';console.inspect_icon.texture=None
        if __import__('slay_expedition').enabled(manager.ctx):footer(manager,popup)
        return result
    cls._slay_buy=_slay_buy
    cls._slay_command_ui_installed=True

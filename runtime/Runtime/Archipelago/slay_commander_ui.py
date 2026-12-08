"""Launcher-native commander selection."""
from pathlib import Path
from slay_commanders import COMMANDERS
from slay_expedition import lang

def supply_groups(s,cid):
 """Presentation only: acquisition restrictions remain in slay_commanders."""
 from slay_commanders import specialty_items,forbidden_items
 from slay_balance import unit,removed
 from worlds.sc2.item.item_tables import key_item_table
 from slay_stukov_heart_products import specs
 from slay_stukov_hero import specs as hero_specs,STUKOV_HERO_UNLOCK
 items=list(specialty_items(s,cid))
 if cid=='stukov':
  items.extend(forbidden_items(s,'kerrigan'))
  items.extend(hero_specs())
 groups=dict(units=[],technology=[],consumables=[])
 rows=specs()
 for item in dict.fromkeys(items):
  if item in key_item_table or removed(item):continue
  if item.startswith('potion::'):group='consumables'
  elif (item in (s.KERRIGAN_UNLOCK,STUKOV_HERO_UNLOCK)
        or rows.get(item,{}).get('kind') in ('unit','worker','building','defense','mercenary')
        or item in s.DEFENSIVE_STRUCTURE_ITEMS or item in s.DETECTOR_ITEMS or unit(s,item)):group='units'
  else:group='technology'
  groups[group].append(item)
 return groups

def attach_setup(manager,stack,modules):
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.label import Label
 from kivy.uix.behaviors import ButtonBehavior
 from kivy.metrics import dp
 from slay_theme import panel,themed_text,section_heading
 class ToggleRow(ButtonBehavior,BoxLayout):pass
 box=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(6),size_hint_y=None,height=dp(110));panel(box)
 row=ToggleRow(spacing=dp(8));check=manager.slay_commander_mode
 if check.parent:check.parent.remove_widget(check)
 check.size_hint_x=None;check.width=dp(44);row.add_widget(check)
 text=Label(text=lang('Commander Mode','指挥官模式'),font_size=dp(17),halign='left',valign='middle');text.bind(size=lambda w,v:setattr(w,'text_size',v));themed_text(text,True);row.add_widget(text)
 row.bind(on_release=lambda *_:setattr(check,'active',not check.active));box.add_widget(row)
 note=Label(text=lang('Choose a commander after difficulty settings. Your race, opening inventory and unique supplies follow the commander.','完成难度设置后选择指挥官；玩家种族、初始兵种、初始遗物与特色军需品均由指挥官确定。'),font_size=dp(12),halign='left',valign='middle');note.bind(size=lambda w,v:setattr(w,'text_size',v));themed_text(note);box.add_widget(note)
 stack.add_widget(box);modules['commander']=box
 def refresh(*_):
  available=manager.slay_mode_selector.slay_value=='expedition'
  if available and box.parent is None:stack.add_widget(box,index=stack.children.index(modules['races'])+1 if modules.get('races') in stack.children else 0)
  elif not available and box.parent:box.parent.remove_widget(box)
  race_panel=modules.get('races')
  if race_panel:
   hide=available and check.active
   if hide and race_panel.parent:race_panel.parent.remove_widget(race_panel)
   elif not hide and race_panel.parent is None:stack.add_widget(race_panel,index=1 if modules.get('counts') in stack.children else 0)
  for key in ('start_spear','start_kerrigan','multi_class'):
   widget=getattr(manager,'slay_commander_extra_controls',{}).get(key)
   if widget is not None:widget.disabled=available and check.active
  if hasattr(manager,'slay_update_flow_caption'):manager.slay_update_flow_caption()
 manager.slay_commander_refresh_setup=refresh
 check.bind(active=refresh);manager.slay_mode_selector.bind(text=refresh)
 # The race module is attached immediately after this function returns.
 from kivy.clock import Clock
 Clock.schedule_once(lambda *_:refresh(),0)

def open_selection(manager,confirm):
 if not hasattr(manager,'slay_commander_tab'):
  build_page(manager,confirm)
 else:manager.slay_commander_confirm_action=confirm
 manager.slay_commander_select(getattr(manager,'slay_selected_commander','raynor'))
 manager.screens.switch_screens(manager.slay_commander_tab)

def build_page(manager,confirm):
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.floatlayout import FloatLayout
 from kivy.uix.image import Image
 from kivy.uix.scrollview import ScrollView
 from kivy.uix.stencilview import StencilView
 from kivy.uix.widget import Widget
 from kivy.uix.behaviors import ButtonBehavior,FocusBehavior
 from kivy.properties import BooleanProperty
 from kivy.graphics import Color,Rectangle,Line,Ellipse
 from kivy.graphics.texture import Texture
 from kivy.metrics import dp
 from kivy.utils import escape_markup
 from slay_theme import ASSETS
 from slay_theme import CommandButton,button
 from kivymd.uix.tooltip import MDTooltip
 from kvui import ServerToolTip
 from slay_command_ui import label,local_icon,control
 from slay_adventure_gear import catalog_entry
 from worlds.sc2 import slay_the_starcraft as s
 import slay_zhcn
 accents={'raynor':(.32,.77,1,1),'kerrigan':(.8,.59,.96,1),'artanis':(.98,.8,.43,1),'stukov':(.66,.82,.36,1),'mengsk':(.95,.46,.27,1),'dehaka':(.63,.82,.57,1)}
 backgrounds={'raynor':'nebula','kerrigan':'swarm','artanis':'void','stukov':'swarm','mengsk':'nebula','dehaka':'swarm'}
 white=(.91,.95,.98,1);muted=(.65,.75,.83,1)
 fontdir=Path(__file__).with_name('slay_fonts')
 regular=str(Path('C:/Windows/Fonts/msyh.ttc')) if Path('C:/Windows/Fonts/msyh.ttc').is_file() else str(fontdir/'NotoSansCJKsc-Regular.otf')
 heavy=str(Path('C:/Windows/Fonts/msyhbd.ttc')) if Path('C:/Windows/Fonts/msyhbd.ttc').is_file() else regular
 def text(value='',font=16,**kw):
  options=dict(font_name=regular,font_size=dp(font),halign='left',valign='middle',color=white);options.update(kw)
  return label(value,**options)
 root=FloatLayout()
 background=Image(fit_mode='cover');root.add_widget(background)
 # The portrait is deliberately framed as a close-up, like the co-op selection
 # screen. Crop below the torso rather than leaving a full-body cutout floating.
 clip=StencilView();root.add_widget(clip)
 stage=Widget();clip.add_widget(stage)
 art=Image(fit_mode='contain',size_hint=(None,None));clip.add_widget(art)
 shade=Widget();root.add_widget(shade)
 gradient=Texture.create(size=(128,1),colorfmt='rgba')
 gradient.blit_buffer(bytes(channel for i in range(128) for channel in (3,12,23,int(210*(1-i/127)**1.8+12))),colorfmt='rgba',bufferfmt='ubyte')
 with shade.canvas:
  Color(1,1,1,1);veil=Rectangle(texture=gradient)
 shell=BoxLayout(orientation='vertical',padding=[dp(32),dp(18),dp(32),dp(20)],spacing=dp(12));root.add_widget(shell)
 main=BoxLayout();shell.add_widget(main)
 left=BoxLayout(orientation='vertical',size_hint_x=None,spacing=dp(10));main.add_widget(left);main.add_widget(Widget())
 heading_row=BoxLayout(size_hint_y=None,height=dp(34))
 heading_row.add_widget(text(lang('Choose Commander','选择指挥官'),25,font_name=heavy))
 heading_row.add_widget(text(lang('Adventure','冒险模式'),13,color=muted,halign='right'));left.add_widget(heading_row)
 roster=BoxLayout(spacing=dp(12),size_hint_y=None,height=dp(82));left.add_widget(roster)
 class CommanderChoice(FocusBehavior,ButtonBehavior,BoxLayout):
  selected=BooleanProperty(False)
  def __init__(self,cid,**kwargs):
   super().__init__(orientation='vertical',size_hint_x=None,width=dp(68),padding=dp(3),**kwargs);self.cid=cid
   self.add_widget(Image(source=str(ASSETS/'commanders'/f'{cid}_icon.png'),fit_mode='contain'))
   self.bind(pos=self.paint,size=self.paint,selected=self.paint,focus=self.paint,state=self.paint,disabled=self.paint);self.paint()
  def paint(self,*_):
   self.canvas.before.clear();a=accents[self.cid];active=self.selected or self.focus
   with self.canvas.before:
    Color(.025,.055,.09,.9);Rectangle(pos=self.pos,size=self.size)
    Color(*a[:3],1 if active else .37);Line(rectangle=(*self.pos,*self.size),width=dp(2 if active else .8))
    if self.selected:Color(*a);Rectangle(pos=self.pos,size=(self.width,dp(3)))
  def keyboard_on_key_down(self,window,keycode,text,modifiers):
   if keycode[1] in ('enter','spacebar'):self.dispatch('on_release');return True
   return super().keyboard_on_key_down(window,keycode,text,modifiers)
 choices={}
 for cid in COMMANDERS:
  b=CommanderChoice(cid);b.bind(on_release=lambda _,cid=cid:select(cid));choices[cid]=b;roster.add_widget(b)
 roster.add_widget(Widget())
 name=text('',40,font_name=heavy,size_hint_y=None,height=dp(58));left.add_widget(name)
 info=BoxLayout(orientation='vertical',padding=dp(16));left.add_widget(info)
 def paint_info(*_):
  info.canvas.before.clear()
  with info.canvas.before:
   Color(.018,.047,.078,.9);Rectangle(pos=info.pos,size=info.size)
   Color(.24,.43,.56,.5);Line(rectangle=(*info.pos,*info.size),width=dp(.8))
 info.bind(pos=paint_info,size=paint_info)
 scroll=ScrollView(do_scroll_x=False,bar_width=dp(3),bar_color=(.35,.61,.76,.65));info.add_widget(scroll)
 details=BoxLayout(orientation='vertical',spacing=dp(9),size_hint_y=None,padding=[0,0,dp(5),dp(5)]);details.bind(minimum_height=details.setter('height'));scroll.add_widget(details)
 footer=BoxLayout(size_hint_y=None,height=dp(50),spacing=dp(20));shell.add_widget(footer)
 def back(*_):
  hide_supply_tips()
  target=manager.slay_settings_tabs['difficulty'] if manager.slay_custom_difficulty.active and not getattr(manager,'slay_loaded_preset_name',None) else manager.slay_setup_tab
  manager.screens.switch_screens(target)
 footer.add_widget(control(lang('Back to Settings','返回设置'),back,size_hint_x=None,width=dp(150),font_name=regular,font_size=dp(16)))
 footer.add_widget(Widget())
 def launch(*_):hide_supply_tips();manager._slay_commander_confirmed=True;manager.slay_commander_confirm_action()
 start=control(lang('Confirm · Start Journey','确认指挥官 · 开始旅程'),launch,size_hint_x=None,width=dp(286),font_name=regular,font_size=dp(17));start.slay_primary=True;start._slay_button_paint();footer.add_widget(start)
 def section(value):
  row=BoxLayout(size_hint_y=None,height=dp(22),spacing=dp(14));row.add_widget(text(value,14,color=muted,size_hint_x=None,width=dp(124)))
  line=Widget();row.add_widget(line)
  def draw(*_):
   line.canvas.clear()
   with line.canvas:Color(.35,.52,.64,.27);Rectangle(pos=(line.x,line.center_y),size=(line.width,dp(1)))
  line.bind(pos=draw,size=draw);draw();details.add_widget(row)
 def paragraph(value):
  w=text(value,16,auto_height=True,valign='top',size_hint_y=None,height=dp(36),line_height=1.25)
  w.bind(texture_size=lambda w,v:setattr(w,'height',v[1]+dp(4)));details.add_widget(w);return w
 class UnitTile(FocusBehavior,ButtonBehavior,BoxLayout):
  def keyboard_on_key_down(self,window,keycode,text,modifiers):
   if keycode[1] in ('enter','spacebar'):self.dispatch('on_release');return True
   return super().keyboard_on_key_down(window,keycode,text,modifiers)
 tooltip_cache={}
 class SupplyIcon(CommandButton,MDTooltip):
  # The existing theme hover dispatcher handles clipping, screens and modals.
  # No Window binding or polling event is created for each supply icon.
  _slay_hover=BooleanProperty(False)
  tooltip_display_delay=.15
  def __init__(self,item,**kwargs):
   super().__init__(text='',size_hint=(None,None),size=(dp(46),dp(46)),**kwargs)
   self.slay_supply_name=item;self._tooltip=None
   button(self)
   self.icon=Image(source=local_icon(item,s.shop_entry_icon(item)),fit_mode='contain')
   self.add_widget(self.icon)
   def place_icon(*_):
    side=max(0,min(self.width,self.height)-dp(6))
    self.icon.size=(side,side);self.icon.pos=(self.center_x-side/2,self.center_y-side/2)
   self.bind(pos=place_icon,size=place_icon,_slay_hover=self.hover_tip)
   self.bind(on_release=self.open_details);place_icon()
  def hover_tip(self,_,hovered):
   if not hovered:
    self.hide_tip();return
   key=(slay_zhcn.LANGUAGE,self.slay_supply_name)
   if key not in tooltip_cache:
    title=escape_markup(slay_zhcn.tr(s.shop_entry_display_name(self.slay_supply_name)))
    body=escape_markup(slay_zhcn.tr(s.shop_entry_description(self.slay_supply_name)))
    tooltip_cache[key]='[b]'+title+'[/b]'+('\n'+body if body else '')
   if self._tooltip is None:
    self._tooltip=ServerToolTip(markup=True,font_name=regular);self._tooltip.padding=[8,5,8,5]
    self._tooltip.adaptive_size=False;self._tooltip.size_hint=(None,None)
    self._tooltip.bind(texture_size=lambda w,size:setattr(w,'height',size[1]))
   from kivy.core.window import Window
   self._tooltip.width=min(dp(440),Window.width-dp(24))
   self._tooltip.text_size=(self._tooltip.width,None)
   self._tooltip.text=tooltip_cache[key];self._tooltip.texture_update();self.display_tooltip()
  def hide_tip(self,*_):
   from kivy.clock import Clock
   Clock.unschedule(self.animation_tooltip_show)
   if self._tooltip is not None:self.remove_tooltip()
  def open_details(self,*_):
   self.hide_tip();show_unit(self.slay_supply_name)
 def icon_grid(items,bucket):
  from kivy.uix.gridlayout import GridLayout
  grid=GridLayout(cols=1,spacing=dp(6),size_hint_y=None,row_default_height=dp(46),
                  row_force_default=True,col_default_width=dp(46),col_force_default=True)
  grid.bind(minimum_height=grid.setter('height'))
  grid.bind(width=lambda w,width:setattr(w,'cols',max(1,int((width+dp(6))/dp(52)))))
  for item in items:
   tile=SupplyIcon(item);grid.add_widget(tile)
   manager.slay_commander_widgets[bucket].append(tile)
  details.add_widget(grid)
 def hide_supply_tips(*_):
  for bucket in ('forbidden','supplies','consumables'):
   for tile in manager.slay_commander_widgets.get(bucket,[]):
    if hasattr(tile,'hide_tip'):
     tile._slay_hover=False;tile.hide_tip()
 scroll.bind(on_scroll_start=hide_supply_tips)
 race_icon=Image(size_hint_x=None,width=dp(32))
 def select(cid):
  if cid not in COMMANDERS:cid='raynor'
  manager.slay_selected_commander=cid;c=COMMANDERS[cid];a=accents[cid]
  background.source=str(ASSETS/'commanders'/('background_'+backgrounds[cid]+'.png'))
  art.source=str(ASSETS/'commanders'/f'{cid}.png');name.text=lang(c['name'],c['zh'])
  for key,b in choices.items():b.selected=key==cid
  hide_supply_tips()
  details.clear_widgets()
  # Race and opening unit share the first row of the lower-left information area.
  top=BoxLayout(size_hint_y=None,height=dp(88),spacing=dp(20));details.add_widget(top)
  dual=len(c.get('races',(c['race'],)))>1
  race_column=BoxLayout(orientation='vertical',size_hint_x=.4 if dual else .3,spacing=dp(6));top.add_widget(race_column)
  race_column.add_widget(text(lang('Race','种族'),14,color=muted,size_hint_y=None,height=dp(22)))
  race_row=BoxLayout(spacing=dp(8));race_column.add_widget(race_row)
  if race_icon.parent:race_icon.parent.remove_widget(race_icon)
  for i,race in enumerate(c.get('races',(c['race'],))):
   icon=race_icon if i==0 else Image(size_hint_x=None,width=dp(27))
   icon.source=str(ASSETS/'commanders'/('race_'+race+'.png'));race_row.add_widget(icon)
   race_row.add_widget(text({'terran':lang('Terran','人类'),'zerg':lang('Zerg','异虫'),'protoss':lang('Protoss','星灵')}[race],15 if dual else 17,color=a))
  unit_column=BoxLayout(orientation='vertical',size_hint_x=.6 if dual else .7,spacing=dp(6));top.add_widget(unit_column)
  unit_column.add_widget(text(lang('Starting Army','初始军团') if cid=='dehaka' else lang('Starting Unit','初始兵种'),14,color=muted,size_hint_y=None,height=dp(22)))
  unit_row=BoxLayout();unit_column.add_widget(unit_row)
  unit=UnitTile(size_hint_x=None,width=dp(258 if dual else 248),spacing=dp(12),padding=[dp(6),0,dp(10),0]);unit_row.add_widget(unit);unit_row.add_widget(Widget())
  unit.add_widget(Image(source=local_icon(c['unit'],s.shop_entry_icon(c['unit'])),size_hint_x=None,width=dp(52)))
  unit_name=text('[ref=starting-unit][u]'+(lang('Zergling · Hydralisk · Roach','跳虫 · 刺蛇 · 蟑螂') if cid=='dehaka' else escape_markup(slay_zhcn.tr(s.shop_entry_display_name(c['unit']))))+'[/u][/ref]',17,color=white)
  unit_name.bind(on_ref_press=lambda *_:show_unit(c['unit']));unit.add_widget(unit_name)
  def paint_unit(*_):
   unit.canvas.before.clear()
   with unit.canvas.before:
    Color(.025,.062,.10,.8);Rectangle(pos=unit.pos,size=unit.size)
    Color(*a[:3],.85 if unit.focus or unit.state=='down' else .4);Line(rectangle=(*unit.pos,*unit.size),width=dp(1))
  unit.bind(pos=paint_unit,size=paint_unit,focus=paint_unit,state=paint_unit,on_release=lambda *_:show_unit(c['unit']));paint_unit();manager.slay_commander_widgets['unit_tile']=unit
  section(lang('Starting Relic','初始遗物'))
  locale='zhCN' if slay_zhcn.LANGUAGE=='zhCN' else 'enUS'
  entry=catalog_entry('relic::'+c['relic'])
  row=BoxLayout(size_hint_y=None,height=dp(42),spacing=dp(12));row.add_widget(Image(source=str(ASSETS/entry['icon']),size_hint_x=None,width=dp(42)))
  relic_identity=BoxLayout(orientation='vertical',spacing=dp(2));row.add_widget(relic_identity)
  relic_identity.add_widget(text(entry['name'][locale],19,font_name=heavy,color=a))
  relic_identity.add_widget(text(lang('Unique · Commander Relic','独特 · 指挥官遗物'),12,color=(.99,.85,.56,1)));details.add_widget(row)
  paragraph(escape_markup(entry['description'][locale]))
  from slay_commanders import forbidden_items
  blocked=() if cid=='kerrigan' else forbidden_items(s,cid)
  manager.slay_commander_widgets['forbidden']=[]
  if blocked:
   section(lang('Disabled Supplies','禁用军需品')+'  '+str(len(blocked)))
   icon_grid(blocked,'forbidden')
  groups=supply_groups(s,cid)
  supplies=groups['units']+groups['technology'];consumables=groups['consumables']
  section(lang('Commander Supplies','特色军需品')+('  '+str(len(supplies)) if supplies else ''))
  manager.slay_commander_widgets['supplies']=[]
  manager.slay_commander_widgets['supply_groups']=groups
  if not supplies:paragraph(lang('None','无'))
  else:
   for group,en,zh in [('units','Units & Structures','单位与建筑'),('technology','Technology','科技')]:
    if not groups[group]:continue
    paragraph(lang(en,zh)+'  '+str(len(groups[group])))
    icon_grid(groups[group],'supplies')
  manager.slay_commander_widgets['consumables']=[]
  if consumables:
   section(lang('Commander Consumables','特色消耗品')+'  '+str(len(consumables)))
   icon_grid(consumables,'consumables')
  scroll.scroll_y=1;reflow()
 def show_unit(unit):
  from slay_event_scene import open_link
  return open_link(manager,'item:'+unit)
 def paint_scene(*_):
  a=accents.get(getattr(manager,'slay_selected_commander','raynor'),accents['raynor'])
  stage.canvas.clear()
  with stage.canvas:
   for i in range(26,0,-1):
    radius=root.height*.58*i/26;Color(*a[:3],.007)
    Ellipse(pos=(root.x+root.width*.77-radius,root.y+root.height*.61-radius),size=(radius*2,radius*2))
 def reflow(*_):
  shell.pos=root.pos;shell.size=root.size
  narrow=root.width<dp(1050);pad=dp(20 if narrow else 32);shell.padding=[pad,dp(18),pad,dp(20)]
  left.width=root.width*(.61 if narrow else .55)-pad
  cid=getattr(manager,'slay_selected_commander','raynor')
  ratio={'raynor':727/1000,'kerrigan':1028/1095,'artanis':990/1171,'stukov':1.0,'mengsk':1.0,'dehaka':1.0}[cid]
  portrait_height=root.height*1.65
  art.size=(portrait_height*ratio,portrait_height);art.center_x=root.x+root.width*.76
  # Face anchors crop Kerrigan's wings and Artanis's tall crest, keeping faces at
  # a comparable height across window sizes instead of centering a letterbox.
  face_from_top={'raynor':.13,'kerrigan':.26,'artanis':.31,'stukov':.20,'mengsk':.16,'dehaka':.34}[cid]
  art.top=root.top+root.height*(1.65*face_from_top-.19)
  name.font_size=dp(36 if narrow else 40)
  veil.pos=root.pos;veil.size=root.size;paint_info();paint_scene()
 root.bind(size=reflow,pos=reflow)
 manager.slay_commander_confirm_action=confirm;manager.slay_commander_select=select
 manager.slay_commander_widgets=dict(root=root,art=art,name=name,details=details,choices=choices,confirm=start,background=background,race_icon=race_icon)
 manager.slay_commander_tab=manager.add_client_tab('Slay Commander',root)
 select(getattr(manager,'slay_selected_commander','raynor'));reflow()

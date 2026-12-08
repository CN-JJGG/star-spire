"""Explicit developer encounters without consuming route nodes."""
def mission(ctx, mid):
 from worlds.sc2 import slay_the_starcraft as s
 if not getattr(ctx,'slay_developer_events_enabled',False):return None
 return s.state(ctx).get('rooms',{}).get('developer_events',{}).get(str(mid))

def prepare(ctx, ident):
 from worlds.sc2 import slay_the_starcraft as s
 from slay_events import EVENTS,encounter
 if ident not in EVENTS or not s.enabled(ctx) or not s.state_ready(ctx) or getattr(ctx,'slay_game_active',False):return None
 ctx.slay_developer_events_enabled=True
 rooms=s.state(ctx).setdefault('rooms',{});records=rooms.setdefault('developer_events',{})
 for key,data in records.items():
  if data['event_id']==ident and not rooms.get('events',{}).get(data['event_key'],{}).get('selected'):return int(key)
 serial=int(rooms.get('developer_event_serial',0))+1
 mid=100000000+serial
 while str(mid) in records or s.node(ctx,mid):serial+=1;mid=100000000+serial
 rooms['developer_event_serial']=serial
 records[str(mid)]=dict(room_type='event',event_key='developer:'+str(serial),event_id=ident)
 encounter(ctx,mid)
 return mid

def setup_controls(manager,toggle):
 from kivy.uix.boxlayout import BoxLayout
 from kivy.uix.spinner import Spinner
 from kivy.uix.button import Button
 from kivy.uix.label import Label
 from kivy.uix.popup import Popup
 from kivy.metrics import dp
 from kivy.clock import Clock
 from slay_events import EVENTS,lang,open_event
 names={lang(d['title'],d['zh'])+' ['+key+']':key for key,d in EVENTS.items()}
 route_button=Button(text=lang('Developer events','开发者事件'),size_hint_y=None,height=dp(42))
 def open_list(*_):
  if getattr(manager,'slay_modal_open',False):return
  root=BoxLayout(orientation='vertical',spacing=dp(14),padding=dp(16))
  picker=Spinner(text=next(iter(names)),values=tuple(names),size_hint_y=None,height=dp(48))
  status=Label(text=lang('Rewards affect this journey; no route node is consumed.','奖励与效果写入当前旅程，不消耗航线节点。'),halign='left',valign='middle')
  status.bind(size=lambda w,v:setattr(w,'text_size',v))
  actions=BoxLayout(size_hint_y=None,height=dp(46),spacing=dp(12))
  button=Button(text=lang('Enter event','进入事件'));close=Button(text=lang('Cancel','取消'))
  actions.add_widget(button);actions.add_widget(close)
  for w in (picker,status,actions):root.add_widget(w)
  popup=Popup(title=lang('Developer events','开发者事件'),content=root,size_hint=(.78,None),height=dp(300))
  def trigger(*_):
   if getattr(manager.ctx,'slay_game_active',False):status.text=lang('Finish the battle first.','战斗进行中，请先结束战斗。');return
   mid=prepare(manager.ctx,names[picker.text])
   if mid is None:status.text=lang('Start a journey first.','请先开启航线，再触发事件。');return
   popup.dismiss();Clock.schedule_once(lambda *_:open_event(manager,mid),.15)
  button.bind(on_release=trigger);close.bind(on_release=lambda *_:popup.dismiss())
  manager.slay_developer_event_picker=picker;manager.slay_developer_event_trigger=button;manager.slay_developer_event_popup=popup
  popup.open()
 route_button.bind(on_release=open_list)
 def sync(*_):
  manager.ctx.slay_developer_events_enabled=toggle.active
  tab=getattr(manager,'slay_mission_tab',None)
  if tab is None:return
  if toggle.active and route_button.parent is None:tab.content.add_widget(route_button,index=1)
  elif not toggle.active and route_button.parent:route_button.parent.remove_widget(route_button)
 toggle.bind(active=sync);Clock.schedule_once(sync,0)
 manager.slay_developer_events_toggle=toggle;manager.slay_developer_events_button=route_button


def refresh_snapshot(s,ctx,mid,snapshot):
 """Developer choices and newly acquired relics can change after an attempted launch of the same node."""
 events=s.state(ctx).get('rooms',{}).get('events',{})
 revision=[[key,row.get('selected')] for key,row in sorted(events.items()) if row.get('developer') and row.get('selected')]
 from slay_expedition import records
 cur_relics=list(records(s,ctx).get('gear',{}).get('relics',[]))
 snap_relics=[entry['name'][7:] for entry in snapshot.get('sources',[]) if entry['name'].startswith('relic::')]
 dev_changed=bool(revision) and snapshot.get('developer_event_revision')!=revision
 relics_changed=cur_relics!=snap_relics and not ctx.is_mission_completed(mid)
 if not dev_changed and not relics_changed:return snapshot
 # Preserve consumed supplies, floor identity and normal replay accounting.
 if dev_changed:
  for key in ('tea_master_flags','self_help_bonuses','snake_flags'):
   snapshot.pop(key,None)
 from slay_gear_rules import sources
 existing=[entry for entry in snapshot.get('sources',[]) if not entry['name'].startswith('relic::')]
 relics=[entry for entry in sources(s,ctx,mid,include_pending=False,validate=False) if entry['name'].startswith('relic::')]
 snapshot['sources']=existing+relics
 if revision:snapshot['developer_event_revision']=revision
 return snapshot

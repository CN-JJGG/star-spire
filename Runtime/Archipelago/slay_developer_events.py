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

# setup_controls：Kivy 弹窗/控件入口已删除（Kivy 客户端退役），React 侧按后端 emit 帧渲染。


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

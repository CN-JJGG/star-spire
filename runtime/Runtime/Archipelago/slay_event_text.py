"""Local narrative emphasis. Motion affects glyphs, never layout or hit targets."""
import math,re
from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color,Rectangle,InstructionGroup
from kivy.utils import escape_markup

UNIT_LINKS={'巨像':'Colossus','破坏者':'Ravager','火蝠':'Firebat','恶魔犬':'Devil Dogs','蟑螂':'Roach'}
COLORS={'巨大的蛇形生物':('EF8580',True),'嚯嚯嚯':('C4D96C',True),'最幸福的人生当然就是F2A':('E9C987',False),'值～得':('E9C987',False),'嘶……嘶～嘶……':('C4D96C',True),'金币':('E9C987',False),'军费':('E9C987',False),'震惊':('EF8580',True),'可怕':('EF8580',True),'非常失望':('EF8580',True),'咬了你一口':('EF8580',True),'一些东西':('C4D96C',False),'《征服科普卢的3种最佳方法》':('E9C987',False),'血迹斑斑':('EF8580',True),'非常可疑':('EF8580',True),'埃蒙的教徒们':('B59AE9',False),'尖尖的脑袋':('E9C987',False),'指挥官强大':('E9C987',False),'低得多的价格':('94D8B6',False),'防御入门':('E9C987',False),'塔修到对面脸上':('EF8580',True),'引人入胜':('E9C987',False),'进攻F2A':('E9C987',False),'防御F2A':('E9C987',False),'总之F2A':('EF8580',True),'沾满了血':('EF8580',True),'穷凶极恶的虫群':('EF8580',True),'威猛剽悍的机械星灵战士':('E9C987',False),'并肩作战':('7ACEEA',False),'察觉败局':('EF8580',True),'四散而逃':('EF8580',True),'净化':('94D8B6',False),'扫地的技巧':('E9C987',False),'扫地':('E9C987',False),'轰炸技巧':('E9C987',False),'烧烤技巧':('E9C987',False),'这就是真传':('E9C987',False),'这就是太阳轰炸':('E9C987',False),'看好了！！':('EF8580',True),'有点废物':('EF8580',True),'砰咚':('EF8580',True),'和平':('94D8B6',False),'茶叶':('94D8B6',False),'高昂价格':('E9C987',False),'乳主之人':('EF8580',True),'很丑的杯子':('EF8580',True),'星灵':('7ACEEA',False),'很好':('E9C987',False),'炫耀':('E9C987',False),'建议':('94D8B6',False),'提议':('94D8B6',False)}

def narrative(text,event_id=None):
    from slay_theme import effects_enabled
    motion=effects_enabled();glyphs={};parts=[];last=0
    merged=dict(COLORS)
    if event_id:
        from slay_events import EVENTS
        extra=EVENTS.get(event_id,{}).get('highlights',{})
        for k,v in extra.items():merged[k]=(str(v[0]),bool(v[1]))
    pattern='|'.join(re.escape(k) for k in sorted(set(merged)|set(UNIT_LINKS),key=len,reverse=True))
    for m in re.finditer(pattern,text):
        parts.append(escape_markup(text[last:m.start()]));word=m.group()
        if word in merged:
            color,shake=merged[word]
            if shake and motion:
                for char in word:
                    key='eventfx'+str(len(glyphs));glyphs[key]=(char,color)
                    parts.append('[anchor='+key+'][color='+color+'00]'+escape_markup(char)+'[/color]')
            else:parts.append('[color='+color+']'+escape_markup(word)+'[/color]')
        else:
            parts.append('[ref=item:'+UNIT_LINKS[word]+'][color=7ACEEA][u]'+word+'[/u][/color][/ref]')
        last=m.end()
    parts.append(escape_markup(text[last:]));return ''.join(parts),glyphs

class GlyphMotion:
    def __init__(self,label,glyphs):
        self.label=label;self.glyphs=glyphs;self.items=[];self.elapsed=0;self.closed=False
        self.instructions=InstructionGroup();label.canvas.after.add(self.instructions)
        label.bind(texture=self.rebuild,pos=self.position,size=self.position,font_size=self.rebuild)
        self.timer=Clock.schedule_interval(self.step,1/24)
        Clock.schedule_once(self.rebuild,0)
    def rebuild(self,*_):
        if self.closed:return
        w=self.label;self.instructions.clear();self.items=[]
        for key,(char,color) in self.glyphs.items():
            if key not in w.anchors:continue
            core=CoreLabel(text=char,font_name=w.font_name,font_size=w.font_size,bold=w.bold,italic=w.italic,color=(1,1,1,1));core.refresh()
            rgba=tuple(int(color[i:i+2],16)/255 for i in (0,2,4))+(1,)
            self.instructions.add(Color(*rgba));rect=Rectangle(texture=core.texture,size=core.texture.size);self.instructions.add(rect)
            self.items.append((key,rect))
        self.position()
    def position(self,*_):
        if self.closed:return
        w=self.label;left=w.center_x-w.texture_size[0]/2;top=w.center_y+w.texture_size[1]/2
        # Anchors are measured from the top-left corner of the text texture.
        for i,(key,rect) in enumerate(self.items):
            ax,ay=w.anchors.get(key,(0,0));phase=self.elapsed*33+i*2.7
            from slay_theme import effects_enabled
            dx=math.sin(phase)*.85 if effects_enabled() else 0;dy=math.sin(phase*1.31)*.7 if effects_enabled() else 0
            rect.pos=(left+ax+dx,top-ay-rect.size[1]+dy)
    def step(self,dt):
        self.elapsed+=dt;self.position()
    def dispose(self):
        self.closed=True;self.timer.cancel();self.label.unbind(texture=self.rebuild,pos=self.position,size=self.position,font_size=self.rebuild)
        self.label.canvas.after.remove(self.instructions);self.items=[]

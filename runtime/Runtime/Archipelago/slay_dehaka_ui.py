"""Launcher evolution room: local drafts, explicit confirmation and native art."""
from slay_dehaka_locale import L, F, localized, english
from copy import deepcopy
from pathlib import Path

import slay_dehaka_genetics as genetics

ROOT = Path(__file__).resolve().parent
SLOT_NAMES = dict(body=L('循环器官'), carapace=L('甲壳'), weapon=L('武器'), mobility=L('运动'), gland=L('腺体'), gene=L('可塑基因'))
SLOT_NAMES.update({key:localized(row)['name'] for key,row in genetics.catalog().get('slot_types',{}).items()})
ZONE_NAMES = dict(internal=L('体内'), external=L('体外'), gene=L('基因'))


def icon_tile_type():
    from kivy.uix.widget import Widget
    from kivy.uix.image import Image
    from kivy.graphics import Color, Rectangle, Line
    class IconTile(Widget):
        """A single inventory icon. Touch capture keeps drags out of the model."""
        def __init__(self, editor, role, source='', module_id=None, slot_id=None, locked=False, **kwargs):
            super().__init__(**kwargs)
            self.editor,self.role,self.module_id,self.slot_id=editor,role,module_id,slot_id
            self.view_key=editor.view_key()
            self.locked,self.active=locked,False
            self.text=''
            self.start=None;self.drag_started=False
            self.title=None
            if role in ('slot','core','gene','gene_add','gene_group'):
                slot=next((row for row in editor.unit['slots'] if row['id']==slot_id),{})
                caption=L('核心基因') if role=='core' else L('添加基因') if role=='gene_add' else SLOT_NAMES.get(slot.get('type'),slot.get('type',''))
                if role=='gene':
                    index=int(slot_id.split(':')[-1]);entry=editor.gene_entries()[index]
                    caption=str(index+1)+' · '+(L('显性') if entry['expression']=='dominant' else L('隐性'))
                if role=='gene_group':
                    entries=[e for e in editor.gene_entries() if e['module']==module_id]
                    dominant=sum(e['expression']=='dominant' for e in entries)
                    caption=L('显 ')+str(dominant)+L(' · 隐 ')+str(len(entries)-dominant)
                self.title=editor.text(caption,10,size_hint=(None,None),halign='center',color=(.78,.87,.84,1))
            from slay_item_quality import item_color
            module=genetics.display_modules().get(module_id)
            quality=item_color(editor.s,module['item']) if module else (.27,.42,.48,1)
            with self.canvas.before:
                Color(.018,.041,.063,1);self.plate=Rectangle()
                self.border_color=Color(*quality);self.border=Line(width=1.3)
                self.empty_color=Color(.25,.39,.42,.32 if not source else 0)
                self.empty_mark=Line(width=.7,dash_length=3,dash_offset=3)
            with self.canvas.after:
                self.active_color=Color(.55,.78,.94,0);self.active_mark=Line(width=1.2)
            self.icon=Image(source=source,opacity=(.35 if locked else 1) if source else 0,fit_mode='contain')
            self.add_widget(self.icon)
            if self.title:self.add_widget(self.title)
            self.quantity=None
            if role in ('bag','gene_group') and module_id:
                spare=editor.module_quantity(module_id)[2] if role=='bag' else sum(e['module']==module_id for e in editor.gene_entries())
                self.quantity=editor.text(str(spare),11,size_hint=(None,None),halign='right',color=(.94,.96,.88,1))
                self.add_widget(self.quantity)
            self.bind(pos=self.layout_icon,size=self.layout_icon)
            self.layout_icon()

        def layout_icon(self,*_):
            gap=self.editor.dp(5)
            title_height=self.editor.dp(12) if self.title else 0
            icon_height=max(1,self.height-title_height)
            self.plate.pos=self.pos;self.plate.size=(self.width,icon_height)
            self.border.rectangle=(*self.pos,self.width,icon_height)
            self.active_mark.rectangle=(self.x-3,self.y-3,self.width+6,icon_height+6)
            self.empty_mark.rectangle=(self.x+gap,self.y+gap,max(0,self.width-gap*2),max(0,icon_height-gap*2))
            self.icon.pos=(self.x+gap,self.y+gap)
            self.icon.size=(max(0,self.width-gap*2),max(0,icon_height-gap*2))
            if self.quantity:
                self.quantity.size=(self.editor.dp(26),self.editor.dp(16))
                self.quantity.pos=(self.right-self.quantity.width-self.editor.dp(3),self.y+self.editor.dp(1))
            if self.title:
                self.title.size=(max(self.width,self.editor.dp(72)),title_height)
                self.title.pos=(self.center_x-self.title.width/2,self.y+icon_height+self.editor.dp(1))

        def highlight(self, active=False, drop=False, compatible=False):
            self.active=active
            drag=getattr(self.editor,'_drag',None)
            if drag:
                module=genetics.display_modules().get(drag['module'])
                compatible=bool(module and self.editor.tile_compatible(module,self))
                drop=compatible and self is getattr(self.editor,'_drag_target',None)
            self.drop_compatible=compatible
            self.drop_hovered=drop
            self.active_mark.width=2.1 if drop else 1.4
            self.active_color.rgba=(.91,1,.57,1) if drop else (.45,.94,.61,.85) if compatible else (.55,.78,.94,1 if active else 0)

        def on_touch_down(self,touch):
            if not self.editor.tile_is_current(self):return False
            if self.disabled or not self.collide_point(*touch.pos) or getattr(touch,'is_mouse_scrolling',False):
                return super().on_touch_down(touch)
            if getattr(touch,'button','left')=='right' and self.role=='slot':
                self.editor.clear_slot(self.slot_id);return True
            if getattr(touch,'button','left')=='right' and self.role=='gene':
                self.editor.remove_gene(int(self.slot_id.split(':')[-1]));return True
            touch.grab(self);self.start=touch.pos;self.drag_started=False
            self.editor._touches.add(touch)
            self.editor.hide_tooltip()
            return True

        def on_touch_move(self,touch):
            if touch.grab_current is not self:return super().on_touch_move(touch)
            if not self.editor.tile_is_current(self):
                touch.ungrab(self);self.start=None;self.drag_started=True
                self.editor._touches.discard(touch)
                return True
            if self.role in ('bag','slot','gene') and self.module_id and not self.locked and self.start:
                import math
                if self.editor._drag or math.dist(touch.pos,self.start)>self.editor.dp(7):
                    self.editor.drag_icon(self,self.to_window(*touch.pos))
                    self.drag_started=self.drag_started or self.editor._drag is not None
            return True

        def on_touch_up(self,touch):
            if touch.grab_current is not self:return super().on_touch_up(touch)
            touch.ungrab(self);self.start=None
            self.editor._touches.discard(touch)
            if not self.editor.tile_is_current(self):return True
            if self.editor._drag:
                self.editor.finish_drop(self.to_window(*touch.pos))
            elif self.drag_started:pass
            elif self.role=='bag':self.editor.show_module_detail(self.module_id)
            elif self.role=='core':self.editor.viewport.select_dna_band(0)
            elif self.role in ('gene','gene_group'):self.editor.select_gene(int(self.slot_id.split(':')[-1]))
            elif self.role=='gene_add':self.editor.select_gene(None)
            else:self.editor.select_slot(self.slot_id)
            return True
    return IconTile


def make_draft(s, ctx):
    """The returned view is detached from the run, including every nested slot."""
    return deepcopy(genetics.view(s, ctx))


def confirm_draft(s, ctx, draft, baseline=None):
    """Revalidate live copies and permissions; persist both editable loadouts."""
    if not genetics.enabled(ctx) or not s.state_ready(ctx):
        return False, L('德哈卡指挥官未启用或存档尚未就绪。')
    genetics.view(s, ctx)  # Perform the same legacy migration as opening the room.
    current = genetics.state(s, ctx)
    migrated = genetics.migrate_loadouts(current.get('loadouts', {}))
    current_genes=deepcopy(current.get('gene_loadouts',{}))
    expected=baseline.get('loadouts') if baseline is not None and 'loadouts' in baseline else baseline
    expected_genes=baseline.get('gene_loadouts',{}) if baseline is not None and 'loadouts' in baseline else current_genes
    if baseline is not None and (migrated != expected or current_genes != expected_genes):
        return False, L('配置已在其他窗口更新，请重新打开进化腔。')
    candidate = deepcopy(current)
    candidate['loadouts'] = genetics.migrate_loadouts(draft.get('loadouts', {}))
    candidate['gene_loadouts']=deepcopy(draft.get('gene_loadouts',{}))
    unlocked=genetics.unlocked_unit_ids(s,ctx)
    for ident in set(candidate['loadouts'])|set(candidate['gene_loadouts']):
        changed=(candidate['loadouts'].get(ident,{})!=migrated.get(ident,{}) or
                 candidate['gene_loadouts'].get(ident,[])!=current_genes.get(ident,[]))
        if changed and ident not in unlocked:return False,L('该单位尚未解锁，请先在商店购买。')
    ok, message = genetics.validate_loadout(candidate)
    if not ok:
        return False, message
    if candidate['loadouts'] == current.get('loadouts', {}) and candidate['gene_loadouts']==current_genes:
        return True, L('配置未改变。')
    from slay_expedition import transaction
    def action():
        # Preserve rewards and inventory copies earned while the room was open.
        genetics.state(s, ctx)['loadouts'] = deepcopy(candidate['loadouts'])
        genetics.state(s, ctx)['gene_loadouts'] = deepcopy(candidate['gene_loadouts'])
        return True, L('改造已确认；下次启动关卡时应用。')
    return transaction(s, ctx, action)


class EvolutionEditor:
    """A UI controller whose draft can be tested without clicking native controls."""
    def __init__(self, manager, s):
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.image import Image
        from kivy.uix.popup import Popup
        from kivy.uix.scrollview import ScrollView
        from kivy.uix.floatlayout import FloatLayout
        from kivy.graphics import InstructionGroup
        from slay_dehaka_renderer import EvolutionViewport
        from kivy.core.window import Window
        from kivy.utils import escape_markup
        from slay_command_ui import label, control, local_icon
        from slay_theme import panel, palette
        self.manager, self.s = manager, s
        self.Tile=icon_tile_type()
        self._drag=None;self._drag_ghost=None;self._hover_event=None;self._hover_tile=None
        self._tooltip=None;self._closed=False;self.selected_module=None;self._deferred=[]
        self._touches=set()
        self._view_generation=0
        self.dp, self.BoxLayout, self.Image, self.ScrollView = dp, BoxLayout, Image, ScrollView
        self.label, self.control, self.local_icon, self.panel = label, control, local_icon, panel
        self.escape, self.accent = escape_markup, (.70, .87, .45, 1)
        regular = Path('C:/Windows/Fonts/msyh.ttc')
        self.font = str(regular if regular.is_file() else ROOT / 'slay_fonts/NotoSansCJKsc-Regular.otf')
        self.draft = make_draft(s, manager.ctx)
        self.baseline = {key:deepcopy(self.draft.get(key,{})) for key in ('loadouts','gene_loadouts')}
        self.units = [row for row in genetics.display_units() if row.get('native_index')!=12]
        self.unlocked_units=genetics.unlocked_unit_ids(s,manager.ctx)
        self.unit_id = next((row['id'] for row in self.units if row['id'] in self.unlocked_units),self.units[0]['id'])
        self.kind, self.slot_id = 'organ', next(slot['id'] for slot in self.unit['slots'] if slot['type']!='gene')
        self.dna_core_selected = False
        self.gene_expression='dominant';self.selected_gene_index=None;self.gene_page=0;self.gene_page_size=12
        self.gene_buttons={}
        self.organ_layer = 'all'
        self.hero_stage = 'young'
        self.landmark_buttons = {}
        self.unit_buttons, self.module_buttons, self.slot_buttons = {}, {}, {}
        root = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(5))
        panel(root, border_color=self.accent)
        self.popup = Popup(title='', separator_height=0, title_size=0, background='',
                           background_color=palette()['base'], content=root,
                           size_hint=(None, None), auto_dismiss=False)
        self.popup.slay_editor = self
        header = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(10))
        header.add_widget(self.text(L('德哈卡 · 原始进化腔'), 18, color=self.accent))
        header.add_widget(self.action(L('重置视角'), lambda *_: self.preview(), width=dp(110)))
        root.add_widget(header)
        self.budget_label = self.text('', 11, size_hint_y=None, height=dp(50))
        root.add_widget(self.budget_label)
        root.add_widget(self.text(L('更改先在本窗口预览；点击“确认改造”后才保存。已启动关卡的配置保持冻结。'),
                                  11, size_hint_y=None, height=dp(14), color=(.72, .78, .76, 1)))
        self.columns = BoxLayout(spacing=dp(10))
        root.add_widget(self.columns)
        left = BoxLayout(orientation='vertical', size_hint_x=.20, spacing=dp(6), padding=dp(8))
        panel(left)
        left.add_widget(self.text(L('原始进化 · ') + str(len(self.units)) + L('类'), 16, size_hint_y=None, height=dp(30)))
        self.roster_scroll, self.roster = self.scroll_box()
        left.add_widget(self.roster_scroll)
        self.columns.add_widget(left)
        def group_of(unit):
            return L('原始首领') if unit['id']=='AP_DH_DehakaCoop' or unit.get('kind')=='leader' else L('建筑') if unit.get('kind')=='building' else L('原始兵种')
        self.roster_groups={name:[unit for unit in self.units if group_of(unit)==name] for name in (L('原始兵种'),L('原始首领'),L('建筑'))}
        previous_group = None
        for unit in [unit for rows in self.roster_groups.values() for unit in rows]:
            group = group_of(unit)
            if group != previous_group:
                count = len(self.roster_groups[group])
                self.roster.add_widget(self.text(group + ' · ' + str(count), 12, size_hint_y=None, height=dp(26), color=self.accent))
                previous_group = group
            row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(5))
            icon = self.unit_icon(unit)
            row.add_widget(Image(source=icon, opacity=1 if icon else 0, fit_mode='contain', size_hint_x=None, width=dp(38)))
            button = self.action(unit.get('name_zh', unit['name']), lambda _, u=unit['id']: self.select_unit(u), font=13)
            button.disabled=unit['id'] not in self.unlocked_units
            if button.disabled:
                button.text+=L(' · 未解锁');row.opacity=.45
            row.add_widget(button)
            self.unit_buttons[unit['id']] = button
            self.roster.add_widget(row)
        middle = BoxLayout(orientation='vertical', size_hint_x=.48, spacing=dp(3), padding=dp(6))
        panel(middle, border_color=(.34, .51, .27, 1))
        self.unit_identity = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(9))
        middle.add_widget(self.unit_identity)
        self.viewport_frame = FloatLayout(size_hint_y=.82)
        self.viewport = EvolutionViewport(on_landmarks=self.update_landmarks, on_dna_pick=self.pick_dna,
                                          on_dna_drag=self.drag_dna_band,
                                          pos_hint={'x': 0, 'y': 0})
        self.viewport_frame.add_widget(self.viewport)
        self.landmark_lines = InstructionGroup()
        self.viewport_frame.canvas.after.add(self.landmark_lines)
        self.viewport_frame.bind(pos=self.layout_landmarks,size=self.layout_landmarks)
        middle.add_widget(self.viewport_frame)
        self.viewport_caption = self.text(L('拖动旋转 · 滚轮缩放'), 11, size_hint_y=None, height=dp(14), color=(.68,.78,.71,1))
        middle.add_widget(self.viewport_caption)
        self.layer_controls = BoxLayout(size_hint_y=None, height=dp(20), spacing=dp(5))
        for layer, caption in [('all',L('全部器官')),('internal',L('体内器官')),('external',L('体外器官'))]:
            self.layer_controls.add_widget(self.action(caption, lambda _, v=layer:self.select_layer(v), font=11))
        middle.add_widget(self.layer_controls)
        self.center_scroll, self.unit_details = self.scroll_box()
        self.center_scroll.scroll_type=['bars']
        self.center_scroll.size_hint_y = None
        self.center_scroll.height = dp(52)
        middle.add_widget(self.center_scroll)
        self.gene_pager=BoxLayout(size_hint_y=None,height=0,spacing=dp(6),opacity=0,disabled=True)
        self.gene_prev=self.action(L('上一页'),lambda *_:self.change_gene_page(-1),width=dp(70),font=11)
        self.gene_page_label=self.text('',11,halign='center')
        self.gene_next=self.action(L('下一页'),lambda *_:self.change_gene_page(1),width=dp(70),font=11)
        for widget in (self.gene_prev,self.gene_page_label,self.gene_next):self.gene_pager.add_widget(widget)
        middle.add_widget(self.gene_pager)
        self.columns.add_widget(middle)
        right = BoxLayout(orientation='vertical', size_hint_x=.32, spacing=dp(7), padding=dp(10))
        panel(right)
        tabs = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        self.tabs = {}
        for kind, caption in [('organ', L('器官')), ('gene', L('基因'))]:
            tab = self.action(caption, lambda _, k=kind: self.select_kind(k), font=16)
            self.tabs[kind] = tab
            tabs.add_widget(tab)
        right.add_widget(tabs)
        self.module_heading = self.text('', 13, size_hint_y=None, height=dp(30))
        right.add_widget(self.module_heading)
        self.module_scroll, self.module_list = self.scroll_box()
        self.module_scroll.scroll_type=['bars']
        right.add_widget(self.module_scroll)
        self.columns.add_widget(right)
        self.status = self.text(L('当前显示已保存配置。'), 12, size_hint_y=None, height=dp(20), color=(.79, .85, .75, 1))
        root.add_widget(self.status)
        footer = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(10))
        footer.add_widget(self.action(L('取消 · 放弃预览'), lambda *_: self.cancel()))
        self.confirm_button = self.action(L('确认改造'), lambda *_: self.confirm(), font=16)
        self.confirm_button.slay_primary = True
        self.confirm_button._slay_button_paint()
        footer.add_widget(self.confirm_button)
        root.add_widget(footer)
        self.window = Window
        Window.bind(size=self.resize,mouse_pos=self.mouse_pos,on_key_down=self.key_down)
        self.popup.bind(on_dismiss=self.dismissed)
        self.resize()
        self.refresh()

    def text(self, value, font=14, **kwargs):
        options = dict(font_name=self.font, font_size=self.dp(font), halign='left', valign='middle')
        options.update(kwargs)
        return self.label(self.escape(value), **options)

    def prose(self, value, font=13, **kwargs):
        options = dict(size_hint_y=None, height=self.dp(40), auto_height=True, valign='top')
        options.update(kwargs)
        widget = self.text(value, font, **options)
        widget.bind(texture_size=lambda w, size: setattr(w, 'height', size[1] + self.dp(9)))
        return widget

    def action(self, caption, callback, width=None, font=14):
        options = dict(font_name=self.font, font_size=self.dp(font), text_size=(None, None))
        if width is not None:
            options.update(size_hint_x=None, width=width)
        widget = self.control(caption, callback, **options)
        widget.font_size = self.dp(font)
        return widget

    def scroll_box(self):
        box = self.BoxLayout(orientation='vertical', spacing=self.dp(8), size_hint_y=None, padding=(0, self.dp(3)))
        box.bind(minimum_height=box.setter('height'))
        scroll = self.ScrollView(do_scroll_x=False, bar_width=self.dp(4))
        scroll.add_widget(box)
        return scroll, box

    def icon_source(self, item):
        return self.local_icon(item, self.s.shop_entry_icon(item), 'Zerg Units')

    def unit_icon(self, unit):
        icon = ROOT / unit.get('ui_icon', '')
        if icon.is_file():
            return str(icon)
        return self.icon_source(unit['item']) if unit.get('item') else ''

    def _tile_at(self, position, targets=False):
        def contains(widget):
            x,y=widget.to_window(widget.x,widget.y)
            return x<=position[0]<=x+widget.width and y<=position[1]<=y+widget.height
        candidates=list(self.landmark_buttons.values())+list(self.slot_buttons.values())
        if not targets:candidates+=list(self.module_buttons.values())
        for tile in candidates:
            if not tile.parent or not contains(tile):
                continue
            clip=self.module_scroll if tile.role=='bag' else self.viewport_frame if tile in self.landmark_buttons.values() else self.center_scroll
            if contains(clip):
                return tile
        return None

    def _inventory_at(self, position):
        for widget in (self.module_scroll,self.module_heading):
            x,y=widget.to_window(widget.x,widget.y)
            if x<=position[0]<=x+widget.width and y<=position[1]<=y+widget.height:return True
        return False

    def _drop_target(self, position):
        target=self._tile_at(position,targets=True)
        if target is not None or self.kind!='gene':return target
        point=self.viewport.to_widget(*position)
        if not self.viewport.collide_point(*point):return None
        band=self.viewport.dna_band_at(*point)
        if band==0:return self.landmark_buttons.get('dna:0')
        if band is not None and band>0:return self.slot_buttons.get('gene-entry:'+str(band-1))
        if band==-1:return self.slot_buttons.get('gene:add')
        return None

    def hide_tooltip(self):
        if self._hover_event:self._hover_event.cancel();self._hover_event=None
        if self._tooltip is not None:
            if self._tooltip.parent:self._tooltip.parent.remove_widget(self._tooltip)
            self._tooltip=None

    def module_quantity(self, ident):
        owned=int(self.draft.get('owned_modules',{}).get(ident,0))
        equipped=genetics.equipped_module_counts(self.draft).get(ident,0)
        return owned,equipped,max(0,owned-equipped)

    def gene_entries(self):
        return genetics.gene_entries(self.draft,self.unit_id)

    def gene_usage(self):
        entries=self.gene_entries()
        return {mode:sum(row['expression']==mode for row in entries) for mode in ('dominant','recessive')}

    def visible_gene_entries(self):
        entries=self.gene_entries()
        self.gene_page=max(0,min(self.gene_page,max(0,(len(entries)-1)//self.gene_page_size)))
        start=self.gene_page*self.gene_page_size
        return list(enumerate(entries))[start:start+self.gene_page_size]

    def unit_editable(self):
        return self.unit_id in genetics.unlocked_unit_ids(self.s,self.manager.ctx)

    def cost_text(self, cost):
        return L('矿物 +')+str(cost['minerals'])+L(' · 瓦斯 +')+str(cost['gas'])

    def preview_modules(self):
        entries=self.gene_entries()
        selected=self.selected_gene_index
        genes=([entries[selected]['module']] if selected is not None and selected<len(entries) else [])
        genes.extend(entry['module'] for entry in entries if entry['module'] not in genes)
        return genes+list(self.draft['loadouts'].get(self.unit_id,{}).values())

    def tile_compatible(self, module, tile):
        if tile.role=='core':return False
        slot=dict(type='gene') if tile.role in ('gene','gene_add','gene_group') else next((r for r in self.unit['slots'] if r['id']==tile.slot_id),None)
        return self.unit_editable() and slot is not None and genetics.compatible(self.unit,module,slot)

    def tooltip_text(self, tile):
        if tile.role=='core':
            return self.unit['core']['name']+'\n'+self.unit['core']['description']+L('\n核心基因固定，不能替换。')
        module=genetics.display_modules().get(tile.module_id)
        if tile.role=='gene_add':
            if genetics.dominant_only_genes(self.unit):return L('添加显性基因\n族群首领和原始建筑只能装配显性基因，最多5条。')
            return L('添加隐性基因\n德哈卡每次升级随机激活一条，最多5条。') if self.unit_id=='AP_DH_DehakaCoop' else L('添加基因\n显性、隐性各最多5条；装配占用一件，卸下归还。')
        if tile.role=='gene_group':
            count=sum(e['module']==tile.module_id for e in self.gene_entries())
            return module['name']+' ×'+str(count)+'\n'+genetics.module_description(module)+L('\n下方列表逐条选择、切换显隐或卸下。')
        if tile.role=='gene':
            entry=self.gene_entries()[int(tile.slot_id.split(':')[-1])]
            return module['name']+' · '+(L('显性') if entry['expression']=='dominant' else L('隐性'))+'\n'+genetics.module_description(module)+'\n'+self.cost_text(genetics.module_cost_delta(module,entry['expression']))+L('\n拖至另一链段调整位置，拖回背包或右键卸下。')
        if tile.role=='bag':
            owned,equipped,spare=self.module_quantity(module['id'])
            return module['name']+'\n'+genetics.module_description(module)+'\n'+self.cost_text(genetics.module_cost_delta(module,self.gene_expression))+L('\n持有 ')+str(owned)+L(' · 已装配 ')+str(equipped)+L(' · 可用 ')+str(spare)+L('\n装配占用一件，卸下归还。')+(L('\n当前单位不兼容。') if tile.locked else L('\n拖至兼容位置；点击查看详情。'))
        slot=next((row for row in self.unit['slots'] if row['id']==tile.slot_id),{})
        name=slot.get('name',SLOT_NAMES.get(slot.get('type'),''))
        zone=ZONE_NAMES.get(slot.get('zone'),'')
        return (zone+' · ' if zone else '')+name+'\n'+(module['name']+'\n'+genetics.module_description(module)+L('\n拖至兼容槽位移动，拖回背包或右键卸下。') if module else L('空槽位 · 可拖入兼容基因') if slot.get('type')=='gene' else L('空槽位 · 可拖入兼容器官'))

    def mouse_pos(self, _window, position):
        if self._closed or self._drag:return
        tile=self._tile_at(position)
        if tile is self._hover_tile:return
        self.hide_tooltip();self._hover_tile=tile
        if tile is None:return
        from kivy.clock import Clock
        def reveal(_dt):
            self._hover_event=None
            if self._closed or self._drag or tile is not self._hover_tile:return
            tip=self.BoxLayout(orientation='vertical',padding=self.dp(9),size_hint=(None,None),
                               width=min(self.dp(290),self.window.width*.36),height=self.dp(60))
            self.panel(tip,border_color=self.accent)
            tip.add_widget(self.prose(self.tooltip_text(tile),12))
            tip.bind(minimum_height=tip.setter('height'))
            def place(*_):
                tip.pos=(min(self.window.width-tip.width-self.dp(6),max(self.dp(6),position[0]+self.dp(14))),
                         max(self.dp(6),min(self.window.height-tip.height-self.dp(6),position[1]-tip.height-self.dp(10))))
            tip.bind(height=place);place()
            self._tooltip=tip;self.window.add_widget(tip)
        self._hover_event=Clock.schedule_once(reveal,.32)

    def drag_icon(self, tile, position):
        if not self.tile_is_current(tile) or tile.role not in ('bag','slot','gene') or not tile.module_id or tile.locked or not self.unit_editable():return
        self.hide_tooltip()
        if self._drag is None:
            self._drag={'module':tile.module_id,'unit':self.unit_id,'role':tile.role,'slot':tile.slot_id,'view':self.view_key()}
            if tile.role=='gene':
                index=int(tile.slot_id.split(':')[-1])
                if not 0<=index<len(self.gene_entries()):self._drag=None;return
                self._drag['entry']=deepcopy(self.gene_entries()[index])
            self._drag_ghost=self.Image(source=tile.icon.source,size_hint=(None,None),size=(self.dp(48),self.dp(48)),opacity=.8,fit_mode='contain')
            self.window.add_widget(self._drag_ghost)
        self._drag_ghost.pos=(position[0]-self._drag_ghost.width/2,position[1]-self._drag_ghost.height/2)
        target=self._drop_target(position)
        self._drag_target=target
        module=genetics.display_modules()[tile.module_id]
        for widget in list(self.landmark_buttons.values())+list(self.slot_buttons.values()):
            valid=self.tile_compatible(module,widget)
            widget.highlight(widget.active,drop=widget is target and valid,compatible=valid)

    def cancel_drag(self):
        self._drag=None
        self._drag_target=None
        if self._drag_ghost is not None:
            if self._drag_ghost.parent:self._drag_ghost.parent.remove_widget(self._drag_ghost)
            self._drag_ghost=None
        for widget in list(self.landmark_buttons.values())+list(self.slot_buttons.values()):widget.highlight(widget.active)

    def view_key(self):
        return self._view_generation,self.unit_id,self.kind

    def tile_is_current(self, tile):
        if self._closed or tile.view_key!=self.view_key():return False
        return any(tile is current for rows in (self.landmark_buttons,self.slot_buttons,self.module_buttons) for current in rows.values())

    def cancel_interaction(self):
        """Removed widgets must relinquish their captured input before rebuilding."""
        self.viewport._release_touch()
        for touch in tuple(self._touches):
            for reference in list(touch.grab_list):
                widget=reference()
                if isinstance(widget,self.Tile) and widget.editor is self:
                    widget.start=None;widget.drag_started=True
                    touch.ungrab(widget)
            self._touches.discard(touch)
        self.cancel_drag()

    def _begin_view(self):
        self.cancel_interaction()
        self._view_generation+=1
        for event in self._deferred:event.cancel()
        self._deferred=[]
        view=self.view_key()
        self.viewport.on_dna_pick=lambda band:self.pick_dna(band,view)
        self.viewport.on_dna_drag=lambda phase,band,position:self.drag_dna_band(phase,band,position,view)

    def _defer_view(self, callback, delay=.02):
        from kivy.clock import Clock
        view=self.view_key()
        def run(dt):
            if not self._closed and view==self.view_key():callback(dt)
        self._deferred=[event for event in self._deferred if event.is_triggered]
        self._deferred.append(Clock.schedule_once(run,delay))

    def key_down(self, _window, key, *_args):
        if key!=27 or self._drag is None:return False
        self.cancel_interaction()
        self.notify(L('已取消拖动。'))
        return True

    def drag_dna_band(self, phase, band, position, view=None):
        if view is not None and view!=self.view_key():return
        if phase=='cancel':self.cancel_drag();return
        if self._closed or self.kind!='gene' or self.viewport.mode!='gene':return
        if phase=='end':return self.finish_drop(position)
        tile=self.slot_buttons.get('gene-entry:'+str(band-1))
        if tile is not None:self.drag_icon(tile,position)

    def move_equipped(self, dragged, target=None):
        """Commit a validated draft move once; pickup never consumes an item."""
        if not self.unit_editable():return False,L('该单位尚未解锁。')
        candidate=deepcopy(self.draft)
        source=dragged['slot'];selected=None
        if dragged['role']=='gene':
            entries=genetics.gene_entries(candidate,self.unit_id)
            index=int(source.split(':')[-1])
            if not 0<=index<len(entries) or entries[index]!=dragged.get('entry'):return False,L('该基因条目已变化，请重新拖动。')
            entry=entries.pop(index)
            if target is not None:
                if target.role not in ('gene','gene_add'):return False,L('请将基因放入 DNA 可塑片段。')
                selected=len(entries) if target.role=='gene_add' else min(int(target.slot_id.split(':')[-1]),len(entries))
                entries.insert(selected,entry)
            candidate.setdefault('gene_loadouts',{})[self.unit_id]=entries
        else:
            equipped=candidate.setdefault('loadouts',{}).setdefault(self.unit_id,{})
            if equipped.get(source)!=dragged['module']:return False,L('该器官槽位已变化，请重新拖动。')
            module=equipped.pop(source)
            if target is not None:
                if target.role!='slot':return False,L('请将器官放入兼容槽位。')
                other=equipped.pop(target.slot_id,None)
                equipped[target.slot_id]=module
                if other is not None:equipped[source]=other
        ok,message=genetics.validate_loadout(candidate)
        if not ok:return False,message
        for key in ('loadouts','gene_loadouts'):self.draft[key]=deepcopy(candidate.get(key,{}))
        self.selected_gene_index=selected;self.selected_module=None
        self.slot_id=('gene-entry:'+str(selected) if selected is not None else 'gene:add') if dragged['role']=='gene' else target.slot_id if target is not None else source
        self.refresh()
        message=L('已卸下并归还背包；确认后保存。') if target is None else L('装配位置已调整；确认后保存。')
        self.notify(message)
        return True,message

    def finish_drop(self, position):
        dragged=self._drag;target=self._drop_target(position)
        inventory=self._inventory_at(position)
        self.cancel_drag()
        if not dragged or dragged['unit']!=self.unit_id or dragged.get('view')!=self.view_key():
            return False,L('未放入槽位。')
        if dragged['role']!='bag':
            if inventory:return self.move_equipped(dragged)
            if target is not None and target.role!='core':
                ok,message=self.move_equipped(dragged,target)
                if not ok:self.notify(message,error=True)
                return ok,message
        if target is None:return False,L('未放入槽位。')
        if target.role=='core':
            self.notify(L('核心基因固定，不能替换。'),error=True)
            return False,L('核心基因固定，不能替换。')
        if not self.tile_compatible(genetics.display_modules()[dragged['module']],target):
            self.notify(L('此模块不兼容该位置。'),error=True)
            return False,L('此模块不兼容该位置。')
        return self.stage_module(dragged['module'],target.slot_id)

    def show_module_detail(self, module_id):
        # The inventory contains physical spare items, not a module catalog.
        self.selected_module=module_id if module_id in self.module_buttons and self.module_quantity(module_id)[2]>0 else None
        if self.kind!='gene':self.selected_gene_index=None
        if self.kind=='gene':
            self.dna_core_selected=False
            self.viewport.active_band=self.selected_gene_index+1 if self.selected_gene_index is not None else -2
            self.update_landmarks(self.viewport.projected)
        self.render_module_detail()


    def render_module_detail(self):
        if not hasattr(self,'module_detail'):return
        self.module_detail.clear_widgets()
        for mid,tile in self.module_buttons.items():tile.highlight(mid==self.selected_module)
        if self.kind=='gene' and self.dna_core_selected:
            self.module_detail.add_widget(self.prose(self.unit['core']['name'],16,color=self.accent))
            self.module_detail.add_widget(self.prose(self.unit['core']['description'],12))
            for trait in self.unit['core'].get('traits',[]):
                self.module_detail.add_widget(self.prose(trait if isinstance(trait,str) else trait['name']+'：'+trait.get('description',''),12))
            for trait in self.unit['core'].get('unlockable_traits',[]):
                self.module_detail.add_widget(self.prose(trait['name']+' · '+trait.get('requirement',''),12))
            self.module_detail.add_widget(self.prose(L('核心基因固定，不能替换。'),12))
            return
        entries=self.gene_entries()
        entry=entries[self.selected_gene_index] if self.kind=='gene' and self.selected_gene_index is not None and self.selected_gene_index<len(entries) else None
        module=genetics.display_modules().get(self.selected_module or (entry['module'] if entry else None))
        if self.kind=='gene':
            rule=L('族群首领和原始建筑只装配显性基因，最多5条。') if genetics.dominant_only_genes(self.unit) else L('德哈卡只装配隐性基因，每次升级随机激活一条，最多5条。') if self.unit_id=='AP_DH_DehakaCoop' else L('显性出厂生效；隐性经决斗激活，各最多5条。')
            self.module_detail.add_widget(self.prose(rule,11))
            expression=entry['expression'] if entry else self.gene_expression
            choices=self.BoxLayout(size_hint_y=None,height=self.dp(30),spacing=self.dp(5))
            for value,caption in [('dominant',L('显性')),('recessive',L('隐性'))]:
                if value not in genetics.gene_expressions(self.unit):continue
                button=self.action(caption,lambda _,v=value:self.change_gene_expression(v),font=12)
                button.slay_primary=expression==value;button._slay_button_paint()
                choices.add_widget(button)
            self.module_detail.add_widget(choices)
        if module is None or module['kind']!=self.kind:
            self.module_detail.add_widget(self.prose(L('选择背包中的基因后，点击添加或拖入 DNA 可塑片段。') if self.kind=='gene' else L('点击背包器官查看详情，或拖入兼容槽位。'),12))
            return
        self.module_detail.add_widget(self.prose((L('第')+str(self.selected_gene_index+1)+L('条 · ') if entry else '')+module['name'],16,color=self.accent))
        detail=module.get('half_description',genetics.module_description(module)) if self.kind=='gene' and expression=='dominant' else genetics.module_description(module)
        self.module_detail.add_widget(self.prose(detail,13))
        owned,equipped,spare=self.module_quantity(module['id'])
        self.module_detail.add_widget(self.prose(L('持有 ')+str(owned)+L(' · 已装配 ')+str(equipped)+L(' · 可用 ')+str(spare),12))
        expression=entry['expression'] if entry else self.gene_expression
        self.module_detail.add_widget(self.prose(L('局内造价：')+self.cost_text(genetics.module_cost_delta(module,expression))+(L('（隐性不加价）') if self.kind=='gene' and expression=='recessive' else ''),12,color=self.accent))
        replacing=entry is not None and self.selected_module is not None
        if entry and not replacing:
            button=self.action(L('卸下此条 · 归还背包'),lambda *_:self.remove_gene(self.selected_gene_index),font=12)
            button.disabled=not self.unit_editable()
        else:
            if self.kind=='organ':self.module_detail.add_widget(self.prose(L('占用器官容量 ')+str(module['cost'])+L('；每槽占用一件，卸下归还，同类效果叠加。'),11))
            caption=L('替换选中基因') if replacing else L('添加')+(L('显性') if expression=='dominant' else L('隐性'))+L('基因') if self.kind=='gene' else L('装入选中槽')
            button=self.action(caption,lambda *_:self.stage_module(module['id']),font=12)
            slot=dict(type='gene') if self.kind=='gene' else next((r for r in self.unit['slots'] if r['id']==self.slot_id),None)
            button.disabled=not self.unit_editable() or spare<=0 or slot is None or not genetics.compatible(self.unit,module,slot)
            if self.kind=='gene' and not replacing and self.gene_usage()[expression]>=5:
                button.disabled=True
                self.module_detail.add_widget(self.prose((L('显性') if expression=='dominant' else L('隐性'))+L('已满（5/5）；可切换类型或先卸下一条。'),11))
        button.size_hint_y=None;button.height=self.dp(34)
        self.module_detail.add_widget(button)

    def resize(self, *_args):
        self.popup.size = (min(self.dp(1440), self.window.width * .97), min(self.dp(940), self.window.height * .96))

    @property
    def unit(self):
        return next(row for row in self.units if row['id'] == self.unit_id)


    def select_unit(self, unit_id):
        if unit_id not in self.unlocked_units or unit_id not in {row['id'] for row in self.units}:
            self.notify(L('该单位尚未解锁，请先在商店购买。'),error=True)
            return False
        self.hide_tooltip();self.cancel_interaction()
        self.unit_id=unit_id;self.selected_gene_index=None;self.selected_module=None;self.gene_page=0
        if self.gene_expression not in genetics.gene_expressions(self.unit):self.gene_expression=genetics.gene_expressions(self.unit)[0]
        self.slot_id='gene:add' if self.kind=='gene' else next(slot['id'] for slot in self.unit['slots'] if slot['type']!='gene')
        self.refresh()
        button=self.unit_buttons[self.unit_id]
        self._defer_view(lambda _dt:self.roster_scroll.scroll_to(button,padding=self.dp(6),animate=False))
        return True

    def select_kind(self, kind):
        if self._closed or kind not in ('organ','gene'):return
        self.hide_tooltip();self.cancel_interaction()
        self.kind=kind;self.dna_core_selected=False;self.selected_module=None
        self.slot_id='gene:add' if kind=='gene' else next(slot['id'] for slot in self.unit['slots'] if slot['type']!='gene')
        self.refresh()

    def select_slot(self, slot_id):
        slot=next((row for row in self.unit['slots'] if row['id']==slot_id),None)
        if slot is None:return
        if slot['type']=='gene':return self.select_gene(None)
        self.slot_id=slot_id;self.kind='organ';self.dna_core_selected=False
        self.selected_module=self.draft['loadouts'].get(self.unit_id,{}).get(slot_id)
        self.refresh()

    def select_gene(self, index):
        if index is not None and not 0<=index<len(self.gene_entries()):return
        self.kind='gene';self.dna_core_selected=False;self.selected_gene_index=index;self.selected_module=None
        self.slot_id='gene:add' if index is None else 'gene-entry:'+str(index)
        if index is not None:self.gene_page=index//self.gene_page_size
        self.refresh()

    def change_gene_page(self, delta):
        self.gene_page+=delta;self.selected_gene_index=None;self.selected_module=None
        self.slot_id='gene:add';self.refresh()

    def change_gene_expression(self, expression):
        if not self.unit_editable():return False,L('该单位尚未解锁。')
        if expression not in genetics.gene_expressions(self.unit):return False,genetics.gene_expression_error(self.unit)
        if self.selected_gene_index is None:
            self.gene_expression=expression
            self.render_module_detail();return True,L('已选择基因表达类型。')
        current=self.gene_entries()[self.selected_gene_index]['expression']
        if current!=expression and self.gene_usage()[expression]>=5:
            message=(L('显性') if expression=='dominant' else L('隐性'))+L('基因已达5条，请先卸下一条。')
            self.notify(message,error=True);return False,message
        ok,message=genetics.set_gene_expression(self.draft,self.unit_id,self.selected_gene_index,expression)
        if ok:self.gene_expression=expression
        self.refresh();self.notify(L('基因表达已更新；确认后保存。') if ok else message,error=not ok)
        return ok,message

    def remove_gene(self, index):
        if not self.unit_editable():return False,L('该单位尚未解锁。')
        ok,message=genetics.remove_gene(self.draft,self.unit_id,index)
        if ok:self.selected_gene_index=None;self.selected_module=None;self.slot_id='gene:add'
        self.refresh();self.notify(L('基因已卸下并归还背包；确认后保存。') if ok else message,error=not ok)
        return ok,message

    def select_layer(self, layer):
        self.hide_tooltip();self.cancel_interaction()
        self.organ_layer=layer;self.refresh_landmark_buttons()
        self.viewport.set_configuration(self.preview_modules(),layer)

    def pick_dna(self, band, view=None):
        if self._closed or self.kind!='gene' or self.viewport.mode!='gene':return
        if view is not None and view!=self.view_key():return
        if band>0:return self.select_gene(band-1)
        self.dna_core_selected=band==0
        if band!=0:self.slot_id='gene:add';self.selected_gene_index=None
        self.refresh()

    def refresh_landmark_buttons(self):
        for button in self.landmark_buttons.values():
            if button.parent is self.viewport_frame:self.viewport_frame.remove_widget(button)
        self.landmark_buttons={}
        equipped=self.draft['loadouts'].get(self.unit_id,{})
        if self.kind=='gene':
            options=[('dna:0',None,'core',None)]
            entries=self.gene_entries();index=self.selected_gene_index
            if index is not None and 0<=index<len(entries):
                options.append(('dna:entry:'+str(index),'gene-entry:'+str(index),'gene',entries[index]['module']))
            options.append(('dna:add','gene:add','gene_add',None))
        else:
            options=[(slot['id'],slot['id'],'slot',equipped.get(slot['id'])) for slot in self.unit['slots'] if slot['type']!='gene' and (self.organ_layer=='all' or slot.get('zone')==self.organ_layer)]
        for key,slot_id,role,module_id in options:
            source=self.icon_source(genetics.display_modules()[module_id]['item']) if module_id else self.unit_icon(self.unit) if role=='core' else ''
            button=self.Tile(self,role,source=source,module_id=module_id,slot_id=slot_id,size_hint=(None,None))
            self.viewport_frame.add_widget(button);self.landmark_buttons[key]=button
        self.update_landmarks(self.viewport.projected)

    def update_landmarks(self, projected):
        from kivy.graphics import Color, Line
        frame=self.viewport_frame
        self.landmark_lines.clear()
        keys=list(self.landmark_buttons)
        counts=[sum(i%2==side for i in range(len(keys))) for side in (0,1)]
        per_side=max(counts or [1])
        title_height=self.dp(12)
        tile_size=max(8,min(self.dp(46),(frame.height-self.dp(12))/max(1,per_side)-self.dp(4)-title_height))
        tile_height=tile_size+title_height
        for index,key in enumerate(keys):
            button=self.landmark_buttons[key]
            left=index%2==0
            rank=index//2
            count=counts[0 if left else 1]
            button.size=(tile_size,tile_height)
            distance=(frame.height-tile_height-self.dp(12))/max(1,count-1)
            button.pos=(frame.x+self.dp(3) if left else frame.right-tile_size-self.dp(3),
                        frame.top-self.dp(6)-tile_height-rank*max(0,distance))
            if self.kind=='gene':
                if not key.startswith('dna:'):continue
                band=0 if key=='dna:0' else -1 if key=='dna:add' else int(key.split(':')[-1])+1
                target=projected.get(band)
                if band==0:active=self.dna_core_selected
                elif band==-1:active=not self.dna_core_selected and self.selected_gene_index is None
                else:active=not self.dna_core_selected and self.selected_gene_index is not None and band==self.selected_gene_index+1
            else:
                slot=next((s for s in self.unit['slots'] if s['id']==key),None)
                if slot is None:continue
                target=projected.get(slot['id']) or projected.get(slot.get('type')) or projected.get(slot.get('anchor','body'))
                active=key==self.slot_id
            button.highlight(active)
            if not target:continue
            x=frame.x+target[0]*frame.width;y=frame.y+target[1]*frame.height
            if not frame.collide_point(x,y):continue
            bx=button.right if left else button.x;by=button.y+(button.height-title_height)/2
            self.landmark_lines.add(Color(.71,.88,.46,.9 if active else .48))
            self.landmark_lines.add(Line(points=[bx,by,(bx+x)/2,by,x,y],width=1.2 if active else .7))
            self.landmark_lines.add(Line(circle=(x,y,self.dp(3)),width=1.1))
        if hasattr(self,'viewport_caption'):
            self.viewport_caption.text = self.escape(self.viewport.error or (L('DNA · 已装 ')+str(len(self.gene_entries()))+('/5' if self.unit_id=='AP_DH_DehakaCoop' else '/10')+L(' 条 · 拖链段调整/卸下 · 空白处旋转') if self.kind=='gene' else self.viewport.status))

    def layout_landmarks(self,*_):
        self.update_landmarks(self.viewport.projected)


    def stage_module(self, module_id, slot_id=None):
        if not self.unit_editable():return False,L('该单位尚未解锁，请先在商店购买。')
        module=genetics.display_modules().get(module_id)
        if module is None:return False,L('未知模块。')
        target=self.slot_id if slot_id is None else slot_id
        if target=='core' or module_id=='core':return False,L('核心基因固定，不能替换。')
        if module['kind']=='gene':
            if not str(target).startswith('gene'):
                return False,L('请将基因放入 DNA 可塑片段。')
            entries=self.gene_entries()
            if str(target).startswith('gene-entry:'):
                try:index=int(str(target).split(':')[-1])
                except ValueError:index=-1
                if not 0<=index<len(entries):return False,L('该基因条目已不存在。')
                # A replacement retains the slot's expression and frees the old
                # physical copy in the same validated edit, including at 5/5.
                entries[index]=dict(module=module_id,expression=entries[index]['expression'])
                ok,message=genetics.set_genes(self.draft,self.unit_id,entries)
            else:
                if self.gene_usage()[self.gene_expression]>=5:
                    message=(L('显性') if self.gene_expression=='dominant' else L('隐性'))+L('基因已达5条，请先卸下一条。')
                    self.notify(message,error=True);return False,message
                index=len(entries)
                ok,message=genetics.append_gene(self.draft,self.unit_id,module_id,self.gene_expression)
            if ok:
                self.selected_gene_index=index
                self.gene_page=self.selected_gene_index//self.gene_page_size
                self.slot_id='gene-entry:'+str(self.selected_gene_index);self.kind='gene'
        else:
            ok,message=genetics.set_module(self.draft,self.unit_id,module_id,target)
            if ok:self.slot_id=target;self.kind='organ'
        if ok:self.dna_core_selected=False
        self.refresh();self.notify(L('预览已更新；确认后保存。') if ok else message,error=not ok)
        return ok,message

    def clear_slot(self, slot_id):
        if not self.unit_editable():return False,L('该单位尚未解锁。')
        if str(slot_id).startswith('gene-entry:'):return self.remove_gene(int(slot_id.split(':')[-1]))
        ok,message=genetics.set_module(self.draft,self.unit_id,None,slot_id)
        self.refresh();self.notify(L('已在预览中恢复原生结构；确认后保存。') if ok else message,error=not ok)
        return ok,message

    def notify(self, message, error=False):
        self.status.text = self.escape(message)
        self.status.color = (.98, .58, .47, 1) if error else (.81, .88, .72, 1)

    def preview(self):
        self.viewport.yaw=.45;self.viewport.pitch=.13;self.viewport.zoom=1.
        self.notify(L('视角已重置。'))

    def cycle_animation(self, *_):
        asset=self.viewport.asset
        if not asset:
            return
        clips=[name for name in ('Idle','Walk','Attack') if name in asset.clips]
        if not clips:
            clips=list(asset.clips)
        if clips:
            at=clips.index(self.viewport.clip) if self.viewport.clip in clips else -1
            self.viewport.clip=clips[(at+1)%len(clips)]
            self.viewport.elapsed=0
            self.animation_button.text={'Idle':L('待机'),'Walk':L('移动'),'Attack':L('攻击')}.get(self.viewport.clip,self.viewport.clip)

    def cycle_stage(self, *_):
        if self.unit_id!='AP_DH_DehakaCoop' or not self.viewport.asset:
            return
        stages=[row['id'] for row in self.viewport.asset.info.get('stages',[])]
        if stages:
            at=stages.index(self.hero_stage) if self.hero_stage in stages else -1
            self.hero_stage=stages[(at+1)%len(stages)]
            self.refresh()

    def refresh(self):
        self._begin_view()
        self.hide_tooltip();self._hover_tile=None
        # Rewards acquired while this window is open appear on refresh. Keep
        # the local slot draft; confirmation validates the saved inventory.
        live=genetics.state(self.s,self.manager.ctx)
        self.draft['owned_modules']=deepcopy(genetics.module_counts(live))
        self.draft['unlocked']=list(live.get('unlocked',()))
        self.unlocked_units=genetics.unlocked_unit_ids(self.s,self.manager.ctx)
        self.draft['unlocked_units']=sorted(self.unlocked_units)
        self.draft['organ_capacity']=live['organ_capacity']
        self.draft['victory_seen']=list(live.get('victory_seen',[]))
        if self.gene_expression not in genetics.gene_expressions(self.unit):self.gene_expression=genetics.gene_expressions(self.unit)[0]
        self.refresh_landmark_buttons()
        self.viewport.set_gene_entries(self.gene_entries())
        self.viewport.set_unit(self.unit_id,self.hero_stage if self.unit_id=='AP_DH_DehakaCoop' else None)
        self.viewport.set_mode(self.kind)
        self.viewport.set_configuration(self.preview_modules(),self.organ_layer)
        self.viewport.active_band=0 if self.dna_core_selected else self.selected_gene_index+1 if self.selected_gene_index is not None else -2
        self.layer_controls.opacity=1 if self.kind=='organ' else 0
        self.layer_controls.disabled=self.kind!='organ'
        self.layer_controls.height=self.dp(20) if self.kind=='organ' else 0
        used = genetics._used(self.draft)
        entries=self.gene_entries();dominant=sum(e['expression']=='dominant' for e in entries)
        unit_used=sum(int(genetics.display_modules()[mid]['cost']) for mid in self.draft['loadouts'].get(self.unit_id,{}).values() if genetics.display_modules()[mid]['kind']=='organ')
        gene_count=L('显性 ')+str(dominant)+'/5' if genetics.dominant_only_genes(self.unit) else L('隐性 ')+str(len(entries))+'/5' if self.unit_id=='AP_DH_DehakaCoop' else L('显性 ')+str(dominant)+L('/5 · 隐性 ')+str(len(entries)-dominant)+'/5'
        self.budget_label.text=self.escape(L('全军器官容量 ')+str(used['organ'])+'/'+str(self.draft['organ_capacity'])+L(' · 本单位 ')+str(unit_used)+'/'+str(genetics._budget(self.draft,'organ'))+'    '+gene_count+L('\n生产加价：')+self.cost_text(genetics.unit_cost_delta(self.draft,self.unit_id))+L('\n出厂加成：')+genetics.bonus_description(self.draft,self.unit_id))
        dirty = any(self.draft.get(key,{})!=self.baseline.get(key,{}) for key in ('loadouts','gene_loadouts'))
        self.confirm_button.text = L('确认改造 · 保存') if dirty else L('确认改造')
        for unit_id, button in self.unit_buttons.items():
            button.disabled=unit_id not in self.unlocked_units
            row=next(u for u in self.units if u['id']==unit_id)
            button.text=row.get('name_zh',row['name'])+(L(' · 未解锁') if button.disabled else '')
            button.parent.opacity=.45 if button.disabled else 1
            button.slay_primary = unit_id == self.unit_id
            button._slay_button_paint()
        for kind, tab in self.tabs.items():
            tab.slay_primary = kind == self.kind
            tab._slay_button_paint()
        self.unit_details.clear_widgets()
        self.unit_identity.clear_widgets()
        portrait = ROOT / 'slay_assets/commanders/dehaka.png' if self.unit_id == 'AP_DH_DehakaCoop' else self.unit_icon(self.unit)
        identity = self.unit_identity
        identity.add_widget(self.Image(source=str(portrait), opacity=1 if portrait else 0, fit_mode='contain', size_hint_x=None, width=self.dp(64)))
        identity_text = self.BoxLayout(orientation='vertical', spacing=self.dp(4))
        identity_text.add_widget(self.text(self.unit.get('name_zh', self.unit['name']), 17, color=self.accent))
        identity_text.add_widget(self.text(L('核心基因：') + self.unit['core']['name'], 10, color=(.78, .85, .68, 1)))
        identity.add_widget(identity_text)
        preview_controls=self.BoxLayout(orientation='vertical',size_hint_x=None,width=self.dp(62),spacing=self.dp(2))
        self.animation_button=self.action({'Idle':L('待机'),'Walk':L('移动'),'Attack':L('攻击')}.get(self.viewport.clip,L('动画')),
                                          self.cycle_animation,font=11)
        self.animation_button.opacity=1 if self.kind=='organ' else 0
        self.animation_button.disabled=self.kind!='organ'
        preview_controls.add_widget(self.animation_button)
        if self.unit_id=='AP_DH_DehakaCoop' and self.kind=='organ':
            preview_controls.add_widget(self.action(L('幼体') if self.hero_stage=='young' else L('巨兽'),self.cycle_stage,font=11))
        identity.add_widget(preview_controls)
        equipped = self.draft['loadouts'].get(self.unit_id, {})
        from kivy.uix.gridlayout import GridLayout
        slot_grid=GridLayout(cols=6,size_hint_y=None,spacing=self.dp(7),row_default_height=self.dp(48),row_force_default=True)
        slot_grid.bind(minimum_height=slot_grid.setter('height'))
        slot_grid.bind(width=lambda w,width:setattr(w,'cols',max(1,int(width/self.dp(62)))))
        self.unit_details.add_widget(slot_grid)
        self.slot_buttons={}
        if self.kind=='gene':
            for index,entry in self.visible_gene_entries():
                key='gene-entry:'+str(index)
                button=self.Tile(self,'gene',source=self.icon_source(genetics.display_modules()[entry['module']]['item']),module_id=entry['module'],slot_id=key)
                button.highlight(index==self.selected_gene_index)
                self.slot_buttons[key]=button;slot_grid.add_widget(button)
            button=self.Tile(self,'gene_add',slot_id='gene:add')
            self.slot_buttons['gene:add']=button;slot_grid.add_widget(button)
        else:
            for slot in self.unit['slots']:
                if slot['type']=='gene':continue
                ident=equipped.get(slot['id'])
                button=self.Tile(self,'slot',source=self.icon_source(genetics.display_modules()[ident]['item']) if ident else '',module_id=ident,slot_id=slot['id'])
                button.highlight(slot['id']==self.slot_id)
                self.slot_buttons[slot['id']]=button;slot_grid.add_widget(button)
        pages=max(1,(len(entries)+self.gene_page_size-1)//self.gene_page_size)
        self.gene_pager.height=self.dp(28) if self.kind=='gene' else 0
        self.gene_pager.opacity=1 if self.kind=='gene' else 0;self.gene_pager.disabled=self.kind!='gene'
        self.gene_page_label.text=self.escape(L('显性 ')+str(dominant)+L('/5 条') if genetics.dominant_only_genes(self.unit) else L('隐性 ')+str(len(entries))+L('/5 条') if self.unit_id=='AP_DH_DehakaCoop' else L('显性 ')+str(dominant)+L('/5 · 隐性 ')+str(len(entries)-dominant)+L('/5 · 共 ')+str(len(entries))+L('/10 条'))
        self.gene_prev.disabled=self.gene_page==0;self.gene_next.disabled=self.gene_page>=pages-1
        self.gene_prev.opacity=self.gene_next.opacity=1 if pages>1 else 0
        self.center_scroll.height=self.dp(112) if self.kind=='gene' else self.dp(52)
        self.module_list.clear_widgets()
        self.module_buttons = {}
        self.module_heading.text = L('器官背包') if self.kind=='organ' else L('基因背包')
        candidates = [m for m in genetics.catalog()['modules'] if m['kind']==self.kind and self.module_quantity(m['id'])[2]>0]
        grid=GridLayout(cols=4,size_hint_y=None,spacing=self.dp(9),row_default_height=self.dp(60),row_force_default=True,
                        col_default_width=self.dp(60),col_force_default=True)
        grid.bind(minimum_height=grid.setter('height'))
        grid.bind(width=lambda w,width:setattr(w,'cols',max(2,int(width/self.dp(67)))))
        self.module_list.add_widget(grid)
        if self.kind=='gene' and self.dna_core_selected:
            self.module_heading.text=L('核心基因 · 固定')
        for module in candidates:
            compatible_slots=[dict(type='gene')] if self.kind=='gene' else self.unit['slots']
            incompatible=not self.unit_editable() or not any(genetics.compatible(self.unit,module,row) for row in compatible_slots)
            button=self.Tile(self,'bag',source=self.icon_source(module['item']),module_id=module['id'],locked=incompatible)
            self.module_buttons[module['id']] = button
            grid.add_widget(button)
        self.module_detail=self.BoxLayout(orientation='vertical',size_hint_y=None,spacing=self.dp(6),padding=(0,self.dp(8)))
        self.module_detail.bind(minimum_height=self.module_detail.setter('height'))
        self.module_list.add_widget(self.module_detail)
        if self.selected_module not in self.module_buttons:
            self.selected_module=equipped.get(self.slot_id) if self.kind=='organ' else None
        self.render_module_detail()
        if not candidates and not self.dna_core_selected:
            self.module_list.add_widget(self.prose(L('器官背包为空。') if self.kind=='organ' else L('基因背包为空。')))
        def reveal_slot(_dt):
            selected = self.slot_buttons.get(self.slot_id)
            if self.kind=='gene':
                extent=max(0,slot_grid.height-self.center_scroll.height)
                self.center_scroll.scroll_y=max(0,min(1,(selected.center_y-slot_grid.y-self.center_scroll.height/2)/extent)) if extent and selected is not None else 1
            elif selected is not None:
                self.center_scroll.scroll_to(selected, padding=self.dp(2), animate=False)
            self.update_landmarks(self.viewport.projected)
        self._defer_view(reveal_slot)
        self.update_landmarks(self.viewport.projected)

    def confirm(self):
        ok, message = confirm_draft(self.s, self.manager.ctx, self.draft, self.baseline)
        if not ok:
            self.notify(message, error=True)
            return ok, message
        self.manager.slay_dehaka_last_message = message
        self.s._chat(self.manager.ctx, message)
        self.popup.dismiss()
        for name in ('_slay_invalidate_shop_cache', '_slay_refresh_header'):
            action = getattr(self.manager, name, None)
            if action:
                action()
        self.manager.slay_gear_signature = None
        return ok, message

    def cancel(self):
        self.popup.dismiss()

    def dismissed(self, *_args):
        if self._closed:return
        self._closed=True
        self.cancel_interaction()
        self.hide_tooltip()
        for event in self._deferred:event.cancel()
        self._deferred=[];self._hover_tile=None
        self.viewport.dispose()
        self.window.unbind(size=self.resize,mouse_pos=self.mouse_pos,on_key_down=self.key_down)
        if getattr(self.manager, 'slay_dehaka_popup', None) is self.popup:
            self.manager.slay_dehaka_popup = None
        self.manager._slay_end_modal()


def open_panel(manager):
    from worlds.sc2 import slay_the_starcraft as s
    if not genetics.enabled(manager.ctx) or not s.state_ready(manager.ctx):
        return None
    existing = getattr(manager, 'slay_dehaka_popup', None)
    if existing is not None and getattr(existing, '_is_open', False):
        return existing
    if getattr(manager, 'launching', False):
        return None
    if getattr(manager, 'slay_modal_open', False):
        from slay_command_ui import recover_route_modal
        recover_route_modal(manager)
        if getattr(manager, 'slay_modal_open', False):return None
    editor = EvolutionEditor(manager, s)
    manager.slay_dehaka_popup = editor.popup
    manager._slay_begin_modal()
    try:
        editor.popup.open()
    except Exception:
        editor.dismissed()
        raise
    return editor.popup

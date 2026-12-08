"""Journey setup modules, sharing the original launch/preset controls."""
def count_control(field,presets,bounds):
    from kivy.uix.boxlayout import BoxLayout
    from slay_theme import CommandButton as Button
    from kivy.uix.label import Label
    from kivy.metrics import dp
    from slay_theme import button,themed_text,register_paint,palette
    from slay_expedition import lang
    row=BoxLayout(spacing=dp(8),size_hint_y=None,height=dp(36));buttons=[]
    for value in presets:
        b=Button(text=str(value));button(b)
        b.bind(on_release=lambda _,n=value:setattr(field,'text',str(max(bounds()[0],min(bounds()[1],n)))))
        row.add_widget(b);buttons.append(b)
    field.size_hint_x=None;field.width=dp(78);row.add_widget(field)
    def paint_field():
        field.background_normal=field.background_active=field.background_disabled_normal=''
        field.background_color=palette()['base'];field.foreground_color=palette()['text']
        field.disabled_foreground_color=palette()['muted'];field.cursor_color=palette()['accent']
    register_paint(field,paint_field)
    from slay_theme import text_field
    text_field(field)
    caption=Label(text=lang('Range: ','范围：')+'—'.join(map(str,bounds())),size_hint_x=None,width=dp(110),font_size=dp(12));themed_text(caption);row.add_widget(caption)
    def clamp(_,focused):
        if not focused:field.text=str(max(bounds()[0],min(bounds()[1],int(field.text or bounds()[0]))))
    field.bind(focus=clamp)
    return row,buttons,caption

def build_setup_modules(manager,old_form):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.gridlayout import GridLayout
    from slay_theme import CommandButton as Button
    from kivy.uix.label import Label
    from kivy.metrics import dp
    from slay_theme import panel,button,themed_text,palette,register_paint,section_heading
    from slay_expedition import lang
    stack=BoxLayout(orientation='vertical',spacing=dp(12),padding=(dp(3),dp(3)),size_hint_y=None)
    stack.bind(minimum_height=stack.setter('height'))
    modules={};manager.slay_setup_modules=modules
    def module(key,en,zh,height):
        box=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(8),size_hint_y=None,height=dp(height));panel(box)
        box.add_widget(section_heading(lang(en,zh)))
        stack.add_widget(box);modules[key]=box;return box
    def take(control):
        field=manager.slay_setup_fields[id(control)]
        if field.parent:field.parent.remove_widget(field)
        field.size_hint_y=None;field.height=dp(60)
        return field
    mode=manager.slay_mode_selector
    mode_box=module('mode','Game Mode','游戏模式',148)
    row=BoxLayout(spacing=dp(10));mode_box.add_widget(row)
    buttons={}
    for key,en,zh,detail_en,detail_zh in [('expedition','Adventure','冒险模式','Branching routes and encounters','分支航线与随机遭遇'),('adventure','Standard','标准模式','A configurable campaign','自定义战役进程'),('endless','Endless','无尽模式','Keep pushing your build','持续推进你的构筑')]:
        b=Button(text=lang(en,zh)+'\n[size=12]'+lang(detail_en,detail_zh)+'[/size]',markup=True);button(b);row.add_widget(b);buttons[key]=b
        b.bind(on_release=lambda _,v=key:setattr(mode,'text',mode.slay_labels[v]))
        def paint(w=b,k=key):
            w.slay_active=mode.slay_value==k
            w._slay_button_paint()
        register_paint(b,paint);mode.bind(text=lambda *_,fn=paint:fn())
    manager.slay_mode_buttons=buttons
    # Keep the original selector as a controller for generation and saved presets.
    take(mode)
    identity=module('identity','Journey Details','旅程信息',120)
    grid=GridLayout(cols=3,spacing=dp(12));identity.add_widget(grid)
    for control in manager.slay_identity_controls:grid.add_widget(take(control))
    def reflow(*_):
        grid.cols=3 if identity.width>=dp(1000) else 2 if identity.width>=dp(660) else 1
        rows=(3+grid.cols-1)//grid.cols;identity.height=dp(60+rows*60+(rows-1)*12)
    identity.bind(width=reflow);reflow()
    difficulty=manager.slay_preset_panel
    if difficulty.parent:difficulty.parent.remove_widget(difficulty)
    stack.add_widget(difficulty);modules['difficulty']=difficulty
    __import__('slay_commander_ui').attach_setup(manager,stack,modules)
    races=module('races','Available Races','可用种族',112)
    race_control=manager.slay_race_control;field=take(race_control);field.remove_widget(race_control)
    race_control.height=dp(44);race_control.spacing=dp(10)
    from kivy.uix.behaviors import ButtonBehavior
    class RaceChoice(ButtonBehavior,BoxLayout):
        # Children receive checkbox clicks first; label/empty-space clicks
        # reach this row. One gesture therefore toggles exactly once.
        pass
    manager.slay_race_buttons={}
    for race,cell in zip(('terran','zerg','protoss'),reversed(race_control.children)):
        check=manager.slay_race_checkboxes[race]
        cell.clear_widgets()
        choice=RaceChoice(spacing=dp(6));cell.add_widget(choice)
        check.size_hint_x=None;check.width=dp(44)
        choice.add_widget(check)
        label=Label(font_size=dp(14),halign='left',valign='middle')
        label.bind(size=lambda w,value:setattr(w,'text_size',value))
        themed_text(label);choice.add_widget(label)
        def update(*_,b=choice,c=check,r=race,l=label):
            l.text={'terran':lang('Terran','人类'),'zerg':lang('Zerg','异虫'),'protoss':lang('Protoss','星灵')}[r]
            b.disabled=c.disabled
        choice.bind(on_release=lambda _,c=check:setattr(c,'active',not c.active))
        check.bind(disabled=update);register_paint(choice,update);update()
        manager.slay_race_buttons[race]=choice
    races.add_widget(race_control)
    count=module('counts','Route Size','关卡数量',128)
    mount=BoxLayout(orientation='vertical');count.add_widget(mount)
    manager.slay_mode_size_module=count;manager.slay_mode_size_mount=mount
    manager.slay_mode_size_host=stack
    for field in manager.slay_mode_count_fields:field.size_hint_y=None;field.height=dp(60)
    manager.slay_refresh_mode_counts()
    return stack

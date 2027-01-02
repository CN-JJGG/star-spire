"""Run presets, mode-scoped settings and persistent extra Endless rewards."""
import random
import os
from pathlib import Path
from slay_expedition import DIFFICULTY_ACT_TITLES as ACT_TITLES


def validate_new_commander(commander):
    """新建旅程的指挥官准入：主线看解锁链或签名授权，实验版看实验授权。

    与 server 的 store.commander_available 共用 slay_console_security 的同一套判据，
    免得绕过服务端直接生成/启动旅程。旧版无签名的解锁文件（abathur_lab.json、
    dehaka_lab_unlock.json、stukov_lab_unlock.json、<commander>_code_unlock.json）一律无效。
    """
    root = Path(os.environ.get("SLAY_DATA_DIR") or os.environ.get("SLAY_PORTABLE_ROOT") or Path(__file__).resolve().parents[2])
    config = root / "Config"
    if commander == "abathur":
        from slay_abathur import check_unlock
        check_unlock(root)
        return
    if commander not in ("mengsk", "dehaka", "stukov"):
        return                      # 雷诺、凯瑞甘、阿塔尼斯初始可用；未指定/未知指挥官不在这里拦
    from slay_console_security import UNLOCK_CHAIN, commander_available
    if commander_available(config, commander):
        return
    if commander in ("dehaka", "stukov"):
        raise ValueError("该实验版指挥官尚未解锁：请在控制台输入开发者口令解锁。")
    required = UNLOCK_CHAIN.get(commander, ())
    required = (required,) if isinstance(required, str) else tuple(required)
    names = "、".join({"raynor": "雷诺", "kerrigan": "凯瑞甘", "artanis": "阿塔尼斯",
                         "mengsk": "蒙斯克"}.get(item, item) for item in required)
    raise ValueError(f"该指挥官尚未解锁：请先以{names}任意一位通关一周目。")


PRESETS=(
    ('Casual','休闲','easy',.65,1.50,1.00,2650,75),
    ('Easy','简单','medium',.85,1.25,1.00,2100,60),
    ('Standard','标准','hard',1.00,1.00,1.00,1500,50),
    ('Hard','困难','brutal',1.00,1.00,1.00,450,50),
    ('Brutal','残酷','brutal',1.40,.80,1.00,400,40),
    ('Nightmare','梦魇','brutal',1.40,.80,1.00,400,40),
)

def standard_max_layers(races):
    from SlayTheStarCraft import load_archipelago_catalog
    from worlds.sc2.slay_launcher import archipelago_root
    missions,_,_,_=load_archipelago_catalog(archipelago_root(),set(races),True)
    # A standard floor uses at most four unique AP mission slots, plus the finale.
    return max(2,min(31,(len(missions)-1)//4+1))

def setup_controls(manager,add_field,mode,races,length,controls,extras=None):
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.label import Label
    from kivy.uix.checkbox import CheckBox
    from kivy.uix.slider import Slider
    from kivy.uix.textinput import TextInput
    from kivy.metrics import dp
    from slay_expedition import lang
    from slay_theme import panel,themed_text
    difficulty,mutation,blessing,victory,credits,checkpoint=controls
    shop_prices={}
    for key,en,zh in SHOP_PRICE_FIELDS:
        widget=TextInput(text='100',multiline=False,input_filter='int')
        shop_prices[key]=widget
        add_field(lang(en+' price multiplier (%)',zh+'价格倍率（%）'),widget,'difficulty')
    def price_description():
        return ' · '.join(lang(en,zh)+' '+shop_prices[key].text+'%' for key,en,zh in SHOP_PRICE_FIELDS)
    min_mut=TextInput(text="0",multiline=False,input_filter="int")
    min_bless=TextInput(text="0",multiline=False,input_filter="int")
    min_mut_field=add_field(lang("Minimum mutations","基础因子数量"),min_mut,"difficulty")
    min_bless_field=add_field(lang("Minimum blessings","基础祝福数量"),min_bless,"difficulty")
    last_mode={"value":None}
    def mode_minimums(*_):
        if last_mode["value"]!=mode.slay_value:
            min_mut.text=min_bless.text="2" if mode.slay_value=="expedition" else "0"
            last_mode["value"]=mode.slay_value
    mode.bind(text=mode_minimums);mode_minimums()
    def check_field(en,zh,group='extra'):
        row=BoxLayout(spacing=dp(5));check=CheckBox(size_hint_x=None,width=dp(30))
        row.add_widget(check);text=Label(text=lang(en,zh),font_size=dp(13),halign='left');row.add_widget(text)
        return add_field(lang(en,zh),row,group),check
    supply_field,supply=check_field('Allow supply nodes','允许军需补给点');supply.active=True
    signal_field,signals=check_field('Allow signal nodes','允许情报点');signals.active=True
    opening_field,opening=check_field('Start with Marine, Stalker and Hydralisk','开局获得陆战队员、追猎者和刺蛇')
    commander_field,commander=check_field('Commander Mode','指挥官模式')
    if commander_field.parent:commander_field.parent.remove_widget(commander_field)
    manager.slay_commander_mode=commander
    manager.slay_selected_commander='raynor'
    manager.slay_commander_extra_controls=extras or {}
    from slay_setup_layout import count_control
    length_slider=Slider(min=2,max=31,step=1,value=12)
    length_row,length_buttons,length_caption=count_control(length,(8,12,16),lambda: (2,int(length_slider.max)))
    length_field=add_field(lang('Standard route length','标准模式楼层数量'),length_row,'extra')
    maximum={'value':31};counts={}
    def sync_length(*_):
        try:value=int(length.text)
        except ValueError:return
        length_slider.value=max(2,min(maximum['value'],value))
    length.bind(text=sync_length)
    # The text field stays editable; validate its complete value on blur/start.
    endless=Slider(min=1,max=6,step=1,value=4)
    number=TextInput(text='4',multiline=False,input_filter='int')
    endless_row,endless_buttons,_=count_control(number,(2,4,6),lambda:(1,6))
    def sync_endless(*_):
        if number.text:endless.value=max(1,min(6,int(number.text)))
    number.bind(text=sync_endless)
    endless_field=add_field(lang('Endless battles offered per floor','无尽模式每层关卡数量'),endless_row,'extra')
    manager.slay_mode_count_fields=(length_field,endless_field)
    manager.slay_mode_count_inputs=(length,number)
    group=manager.slay_settings_groups['extra']
    scoped=((supply_field,'adventure'),(signal_field,'adventure'),(length_field,'adventure'),(endless_field,'endless'),(opening_field,'expedition'))
    def refresh(*_):
        selected=tuple(r for r,c in races.items() if c.active)
        if selected not in counts:counts[selected]=standard_max_layers(selected)
        maximum['value']=counts[selected];length_slider.max=maximum['value']
        if int(length.text or 12)>maximum['value']:length.text=str(maximum['value'])
        length_caption.text=lang('Range: ','范围：')+'2—'+str(maximum['value'])
        for b,preset in zip(length_buttons,(8,12,16)):
            b.text=str(min(maximum['value'],preset))
        for field,kind in scoped:
            visible=mode.slay_value==kind and not (field is opening_field and commander.active)
            target=getattr(manager,'slay_mode_size_mount',group) if field in (length_field,endless_field) else group
            if field.parent and (not visible or field.parent is not target):field.parent.remove_widget(field)
            if visible and field.parent is None:target.add_widget(field)
            field.disabled=not visible
        module=getattr(manager,'slay_mode_size_module',None)
        if module:
            visible=mode.slay_value!='expedition'
            # Zero-height disabled layouts still dispatch to overflowing
            # children in Kivy. Detach the unused count panel so it cannot
            # intercept the race checkboxes immediately above it.
            host=getattr(manager,'slay_mode_size_host',None)
            if not visible and module.parent:module.parent.remove_widget(module)
            elif visible and module.parent is None and host is not None:host.add_widget(module)
            module.opacity=int(visible);module.disabled=not visible
            module.height=dp(128) if visible else 0
    manager.slay_refresh_mode_counts=refresh
    mode.bind(text=refresh);commander.bind(active=refresh)
    for c in races.values():c.bind(active=refresh)
    refresh()
    root=BoxLayout(orientation='vertical',size_hint_y=None,height=dp(220),padding=dp(12),spacing=dp(5));panel(root)
    root.bind(minimum_height=root.setter('height'))
    from kivy.uix.floatlayout import FloatLayout
    row=FloatLayout(size_hint_y=None,height=dp(32))
    heading=Label(text=lang('Run Difficulty','旅程难度'),font_size=dp(16),pos_hint={'x':0,'y':0});themed_text(heading,True);row.add_widget(heading)
    toggle=BoxLayout(size_hint=(None,1),width=dp(160),pos_hint={'right':1,'y':0})
    custom=CheckBox(size_hint_x=None,width=dp(28));toggle.add_widget(custom)
    toggle.add_widget(Label(text=lang('Custom difficulty','自定义难度'),font_size=dp(13)));row.add_widget(toggle);root.add_widget(row)
    slider=Slider(min=0,max=len(PRESETS)-1,step=1,value=2,padding=dp(56),size_hint_y=None,height=dp(32))
    from slay_theme import COMMAND,register_paint,palette
    slider.background_horizontal=str(COMMAND/'ui_battlenet_glue_multiplayer_difficulty_progressbarbg.png')
    slider.background_width=dp(8);slider.value_track=True;slider.value_track_width=dp(3)
    register_paint(slider,lambda:setattr(slider,'value_track_color',palette()['accent']))
    root.add_widget(slider)
    stops=FloatLayout(size_hint_y=None,height=dp(70));labels=[];badges=[];preset_buttons=[]
    from kivy.uix.image import Image
    from slay_theme import COMMAND,CommandButton,button as theme_button
    for i,(en,zh,*_) in enumerate(PRESETS):
        hit=CommandButton(text='',size_hint=(None,None),size=(dp(96),dp(70)));theme_button(hit)
        hit.bind(on_release=lambda _,n=i:setattr(slider,'value',n));stops.add_widget(hit);preset_buttons.append(hit)
        badge=Image(source=str(COMMAND/('ui_glues_icons_gamemode_difficulty_'+('veryeasy','easy','medium','hard','veryhard','veryhard')[i]+'.png')),size_hint=(None,None),size=(dp(34),dp(34)))
        stops.add_widget(badge);badges.append(badge)
        label=Label(text=lang(en,zh),font_size=dp(13),size_hint=(None,None),size=(dp(90),dp(24)))
        stops.add_widget(label);labels.append(label)
    def align_stops(*_):
        for i,label in enumerate(labels):
            label.center_x=slider.x+slider.padding+(slider.width-2*slider.padding)*i/max(1,len(PRESETS)-1)
            label.y=stops.y+dp(4)
            badges[i].center_x=label.center_x;badges[i].y=stops.y+dp(29)
            hit=preset_buttons[i];hit.width=min(dp(104),max(dp(52),(slider.width-2*slider.padding)/len(PRESETS)))
            hit.center_x=label.center_x;hit.y=stops.y
            hit.slay_active=int(slider.value)==i and not custom.active;hit.disabled=custom.active;hit._slay_button_paint()
    slider.bind(pos=align_stops,size=align_stops,padding=align_stops);stops.bind(pos=align_stops,size=align_stops)
    slider.bind(value=align_stops);custom.bind(active=align_stops);manager.slay_difficulty_preset_buttons=preset_buttons
    manager.slay_difficulty_stop_labels=labels;root.add_widget(stops)
    desc=Label(font_size=dp(13),halign='left',valign='middle',size_hint_y=None,height=dp(80),line_height=1.2);desc.bind(width=lambda w,v:setattr(w,'text_size',(max(1,v-dp(4)),None)),texture_size=lambda w,v:setattr(w,'height',max(dp(68),v[1]+dp(12))));root.add_widget(desc)
    def apply(*_):
        slider.disabled=custom.active
        for c in controls+[min_mut,min_bless]+list(shop_prices.values()):c.disabled=not custom.active
        if mode.slay_value=='expedition':opening.active=True
        elif not custom.active:opening.active=int(slider.value)<2
        opening.disabled=mode.slay_value=='expedition'
        if custom.active:
            desc.text=lang('Adjust individual values on the next Difficulty Settings page.','下一步可在难度设定页面逐项调整参数。');return
        min_mut.text=min_bless.text='2' if mode.slay_value=='expedition' else '0'
        for key,value in shop_price_defaults(mode.slay_value).items():shop_prices[key].text=str(value)
        en,zh,d,m,b,v,c,k=PRESETS[int(slider.value)]
        difficulty.slay_value=d;difficulty.text=lang(d.title(),{'easy':'简单','medium':'普通','hard':'困难','brutal':'残酷'}[d])
        mutation.text=f'{m:.2f}';blessing.text=f'{b:.2f}';victory.text=f'{v:.2f}';credits.text=str(c);checkpoint.text=str(k)
        desc.text=lang(f'{en}: SC2 {d.title()} · Mutations ×{m:g} · Blessings ×{b:g} · Victory credits ×{v:g}\nStarting credits {c} · Standard/Endless checkpoint credits {k} · Speed: Faster',
                       f'{zh}：游戏难度 { {"easy":"简单","medium":"普通","hard":"困难","brutal":"残酷"}[d]} · 因子 ×{m:g} · 祝福 ×{b:g} · 胜利军费 ×{v:g}\n初始军费 {c} · 标准/无尽检查点军费 {k} · 默认最快速度')
    original_apply=apply
    def apply(*args):
        original_apply(*args)
        if mode.slay_value=='expedition':
            if not custom.active and getattr(manager,'slay_fog_checkbox',None) is not None:
                manager.slay_fog_checkbox.active=True
            from slay_expedition import effect_counts
            base_m=int(min_mut.text or 0);base_b=int(min_bless.text or 0)
            selected=None if custom.active else int(slider.value)
            try:mf=float(mutation.text);bf=float(blessing.text)
            except ValueError:mf=bf=1
            rows=[effect_counts(a,'battle',False,base_m,base_b,selected,mf,bf) for a in range(4)]
            numbers=['/'.join(str(effect_counts(a,k,r,base_m,base_b,selected,mf,bf)[0]) for k,r in [('battle',False),('battle',True),('boss',False)]) for a in range(3)]
            blessings='/'.join(str(row[1]) for row in rows)
            desc.text=desc.text.split(' · Standard/Endless')[0].split(' · 标准/无尽')[0]
            desc.text+='\n'+lang(f'Fixed mutations (normal / high risk / boss): {ACT_TITLES[0][0]} {numbers[0]}, {ACT_TITLES[1][0]} {numbers[1]}, {ACT_TITLES[2][0]} {numbers[2]}; {ACT_TITLES[3][0]} {rows[3][0]}.\nFixed blessings by act: {blessings}.',f'固定因子（普通/高危/Boss）：{ACT_TITLES[0][1]} {numbers[0]}，{ACT_TITLES[1][1]} {numbers[1]}，{ACT_TITLES[2][1]} {numbers[2]}；{ACT_TITLES[3][1]} {rows[3][0]}。\n固定祝福：{blessings}。')
    base_apply=apply
    def apply(*args):
        base_apply(*args)
        if not custom.active:desc.text+='\n'+lang('Shop prices: ','商店价格：')+price_description()
        if mode.slay_value=='expedition':
            desc.text+='\n'+lang('Checkpoints: 70% credits (+','检查点：70%军费（+')+checkpoint.text+lang(').', '）。')
    slider.bind(value=apply);custom.bind(active=apply);mode.bind(text=apply);apply()
    def minimum_changed(*_):
        if custom.active:apply()
    min_mut.bind(text=minimum_changed);min_bless.bind(text=minimum_changed)
    mutation.bind(text=minimum_changed);blessing.bind(text=minimum_changed)
    manager.slay_preset_panel=root;manager.slay_difficulty_slider=slider;manager.slay_custom_difficulty=custom
    manager.slay_mode_options={'standard_supply':supply,'standard_signals':signals,'length':length_slider,'endless_max_choices':endless,'fields':scoped}
    def values():
        if mode.slay_value=='adventure' and not 2<=int(length.text or 0)<=maximum['value']:raise ValueError(lang('Route length out of range: ','标准模式楼层数量超出范围：')+'2—'+str(maximum['value']))
        if mode.slay_value=='endless' and not 1<=int(number.text or 0)<=6:raise ValueError(lang('Battles per floor must be 1–6.','每层关卡数量必须在1至6之间。'))
        if not all(t.text and 0<=int(t.text)<=20 for t in (min_mut,min_bless)):
            raise ValueError(lang("Minimum counts must be between 0 and 20.","保底数量必须在0至20之间。"))
        return dict(minimum_mutators=int(min_mut.text),minimum_blessings=int(min_bless.text),standard_supply=supply.active,standard_signals=signals.active,endless_max_choices=int(endless.value),difficulty_preset=None if custom.active else int(slider.value),content_options={'adventure_start_three_units':opening.active})
    def reset():
        commander.active=False;manager.slay_selected_commander='raynor'
        supply.active=signals.active=True;custom.active=False;number.text='4';endless.value=4;length.text='12';slider.value=2;apply();refresh()
    registry=dict(zip(('difficulty','mutation','blessing','victory','credits','checkpoint'),controls))
    registry['adventure_start_three_units']=opening
    registry['commander_mode']=commander
    registry.update(extras or {});registry.update(mode=mode,length=length,supply=supply,signals=signals,endless=number,minimum_mutators=min_mut,minimum_blessings=min_bless);registry.update(shop_prices)
    registry.update({'race_'+key:value for key,value in races.items()})
    content_widgets={};content_fields=[]
    def numeric(key,en,zh,default,group='extra',modes=('adventure','expedition')):
        w=TextInput(text=str(default),multiline=False,input_filter='int')
        from slay_theme import register_paint,palette
        def paint():
            w.background_normal=w.background_active=w.background_disabled_normal=''
            w.background_color=palette()['base'];w.foreground_color=palette()['text']
            w.disabled_foreground_color=palette()['muted'];w.cursor_color=palette()['accent']
        register_paint(w,paint)
        field=add_field(lang(en,zh),w,group);content_widgets[key]=w;registry[key]=w
        content_fields.append((field,group,modes));return w
    all_acts_field,all_acts=check_field('Show all later acts (Fog of War off)','显示后续所有星区（需关闭战争迷雾）')
    content_widgets['show_future_acts']=all_acts;registry['show_future_acts']=all_acts
    content_fields.append((all_acts_field,'extra',('expedition',)))
    def sync_all_acts(*_):
        fog=registry.get('fog')
        all_acts.disabled=mode.slay_value!='expedition' or bool(fog and fog.active)
        if all_acts.disabled:all_acts.active=False
    if registry.get('fog'):registry['fog'].bind(active=sync_all_acts)
    mode.bind(text=sync_all_acts)
    numeric('supply_count','Supply nodes per act / route','每个星区／航线补给点数量',4,modes=('adventure','endless'))
    numeric('signal_count','Signal nodes per act / route','每个星区／航线情报点数量',4,modes=('adventure','endless'))
    for key,en,zh in [('enable_potions','Enable consumables','启用消耗品'),('enable_relics','Enable relics','启用遗物'),('unlock_all','All shop items available','全物品解锁'),('developer_mode','Developer shop (all items free)','开发者商店（全物品免费）'),('developer_events_enabled','Developer events (manual trigger)','开发者事件（手动触发）')]:
        section='developer' if key in ('developer_mode','developer_events_enabled') else 'extra'
        field,w=check_field(en,zh,section);w.active=key in ('enable_potions','enable_relics');content_widgets[key]=w;registry[key]=w
        content_fields.append((field,section,('adventure','endless') if key not in ('unlock_all','developer_mode','developer_events_enabled') else ('adventure','endless','expedition')))
    field,w=check_field('Allow merchant refreshes','允许商店刷新');w.active=True
    refresh_field=field
    content_widgets['enable_shop_refresh']=w;registry['enable_shop_refresh']=w
    manager.slay_mode_options['enable_shop_refresh']=w
    content_fields.append((field,'extra',()))
    numeric('mutation_quality','Mutation quality bonus (0–5)','因子质量提升（0—5）',0,'difficulty',('expedition',))
    numeric('blessing_quality','Blessing quality bonus (0–5)','祝福质量提升（0—5）',0,'difficulty',('expedition',))
    for act in range(4):
        en,zh=ACT_TITLES[act]
        numeric('act_mutations_'+str(act+1),en+' · Base mutations',zh+' · 基础因子',(1,2,3,7)[act],'difficulty',('expedition',))
        numeric('act_blessings_'+str(act+1),en+' · Base blessings',zh+' · 基础祝福',1 if act==0 else 0,'difficulty',('expedition',))
    checkpoint_field=checkpoint.parent
    while checkpoint_field and checkpoint_field.parent is not manager.slay_settings_groups['difficulty']:checkpoint_field=checkpoint_field.parent
    def scope_content(*_):
        if mode.slay_value=='expedition' and not custom.active:content_widgets['enable_shop_refresh'].active=True
        difficulty_group=manager.slay_settings_groups['difficulty']
        for field in (min_mut_field,min_bless_field):
            if mode.slay_value=='expedition' and field.parent is difficulty_group:difficulty_group.remove_widget(field)
            elif mode.slay_value!='expedition' and field.parent is None:difficulty_group.add_widget(field)

        for field,group_name,modes in content_fields:
            group=manager.slay_settings_groups[group_name]
            visible=mode.slay_value in modes
            if visible and field.parent is None:group.add_widget(field)
            elif not visible and field.parent is group:group.remove_widget(field)
            field.disabled=not visible
            if group_name=='difficulty' or field is refresh_field:field.disabled=not visible or not custom.active
        if checkpoint_field:
            group=manager.slay_settings_groups['difficulty']
            if mode.slay_value=='expedition' and checkpoint_field.parent is group:group.remove_widget(checkpoint_field)
            elif mode.slay_value!='expedition' and checkpoint_field.parent is None:group.add_widget(checkpoint_field)
        fog=(extras or {}).get('fog')
        if fog:fog.disabled=mode.slay_value=='endless'
        sync_all_acts()
    mode.bind(text=scope_content);custom.bind(active=scope_content);scope_content()
    original_values=values
    def values():
        result=original_values();content=dict(result.get('content_options',{}))
        for key,widget in shop_prices.items():
            if not widget.text or not 1<=int(widget.text)<=1000:
                raise ValueError(lang('Shop prices must be between 1% and 1000%.','商店价格倍率必须在1%至1000%之间。'))
            content[key]=int(widget.text)
        for key,w in content_widgets.items():
            if mode.slay_value!='expedition' and (key=='show_future_acts' or key.startswith('act_') or key.endswith('_quality') or key=='enable_shop_refresh'):continue
            if mode.slay_value=='expedition' and key in ('enable_potions','enable_relics'):continue
            if mode.slay_value=='endless' and key in ('supply_count','signal_count'):continue
            if hasattr(w,'active'):content[key]=w.active
            else:
                value=int(w.text or 0)
                maximum=5 if key.endswith('_quality') else 20
                if mode.slay_value=='expedition' and key in ('supply_count','signal_count'):maximum=6
                if not 0<=value<=maximum:raise ValueError(lang('Invalid setting: ','设置超出范围：')+key)
                content[key]=value
        if mode.slay_value=='expedition':content['custom_act_counts']=custom.active
        content['commander_mode']=bool(mode.slay_value in ('adventure','expedition') and commander.active)
        if content['commander_mode']:
            content['commander_id']=manager.slay_selected_commander
            content['adventure_start_three_units']=False
        result['content_options']=content
        return result
    __import__('slay_developer_events').setup_controls(manager,content_widgets['developer_events_enabled'])
    install_saved_presets(manager,add_field,registry,custom,slider,refresh)
    from kivy.clock import Clock
    def describe(*_):
        if not custom.active:return
        name=getattr(manager,'slay_loaded_preset_name',None)
        rows=[(lang('Loaded preset: ','已读取预设：')+name) if name else lang('Custom difficulty','自定义难度')]
        rows.append(lang('Game difficulty: ','游戏难度：')+difficulty.text+lang(' · Starting credits ',' · 初始军费 ')+credits.text+lang(' · Victory credits ×',' · 胜利军费 ×')+victory.text+lang(' · Speed ',' · 速度 ')+registry['game_speed'].text)
        rows.append(lang('Shop prices: ','商店价格：')+price_description())
        if mode.slay_value=='expedition':
            for act,(en,zh) in enumerate(ACT_TITLES,1):
                n=int(registry['act_mutations_'+str(act)].text or 0);b=registry['act_blessings_'+str(act)].text or '0'
                counts=str(n) if act==4 else f'{n}/{n+1}/{n+3}'
                rows.append(lang(en,zh)+lang(' · Mutations ',' · 因子 ')+counts+lang(' · Blessings ',' · 祝福 ')+b)
            rows.append(lang('Normal / high risk / boss · Mutation quality +','普通/高危/Boss · 因子质量 +')+registry['mutation_quality'].text+lang(' · Blessing quality +',' · 祝福质量 +')+registry['blessing_quality'].text)
        else:
            rows.append(lang('Minimum mutations ','保底因子 ')+min_mut.text+lang(' · Minimum blessings ',' · 保底祝福 ')+min_bless.text+lang(' · Checkpoint credits ',' · 检查点军费 ')+checkpoint.text)
            rows.append(lang('Mutation frequency ×','因子频率 ×')+mutation.text+lang(' · Blessing frequency ×',' · 祝福频率 ×')+blessing.text)
        rows.append(lang('Races: ','可用种族：')+' / '.join(lang(en,zh) for key,en,zh in [('terran','Terran','人类'),('zerg','Zerg','异虫'),('protoss','Protoss','星灵')] if races[key].active)+lang(' · Fog ',' · 战争迷雾 ')+(lang('On','开启') if registry['fog'].active else lang('Off','关闭')))
        on=lambda active:lang('On','开启') if active else lang('Off','关闭')
        nodes=lang(' · Battles per floor ',' · 每层战斗候选 ')+registry['endless'].text if mode.slay_value=='endless' else lang(' · Supplies / Signals ',' · 补给点/情报点 ')+(' / '.join(registry[k].text for k in ('supply_count','signal_count')) if mode.slay_value=='expedition' else ' / '.join(registry[k].text if registry[flag].active else on(False) for k,flag in [('supply_count','supply'),('signal_count','signals')]))
        rows.append((lang('Fixed shop quotas','商店固定配额') if mode.slay_value=='expedition' else lang('Shop slots +','商店额外槽位 +')+registry['extra_shop_slots'].text)+nodes)
        if mode.slay_value=='expedition':rows.append(lang('Merchant refreshes: ','商店刷新：')+on(registry['enable_shop_refresh'].active))
        if mode.slay_value=='expedition':rows.append(lang('Checkpoints: 70% credits (+','检查点：70%军费（+')+checkpoint.text+lang(').', '）。'))
        rows.append(lang('Start with Kerrigan: ','开局凯瑞甘：')+registry['start_kerrigan'].text+lang(' · Spear of Adun: ',' · 亚顿之矛：')+registry['start_spear'].text+lang(' · Three-race workers: ',' · 三族农民：')+on(registry['multi_class'].active))
        rows.append(lang('All shop items: ','全物品解锁：')+on(registry['unlock_all'].active)+(lang(' · Consumables: ',' · 消耗品：')+on(registry['enable_potions'].active)+lang(' · Relics: ',' · 遗物：')+on(registry['enable_relics'].active) if mode.slay_value!='expedition' else ''))
        desc.text='\n'.join(rows)
    update_description=Clock.create_trigger(describe,0)
    for key,w in registry.items():w.bind(**{'active' if hasattr(w,'active') else 'text':lambda *_:update_description()})
    custom.bind(active=lambda *_:update_description())
    manager.slay_refresh_difficulty_description=update_description;manager.slay_difficulty_description=desc
    desc.bind(texture_size=lambda w,v:setattr(w,'height',max(dp(70),v[1]+dp(10))))
    desc.bind(height=lambda w,v:setattr(root,'height',dp(174)+v))
    manager.slay_minimum_controls=(min_mut,min_bless)
    return dict(values=values,reset=reset,max_layers=lambda:maximum['value'])

def pending_supplies(s,ctx):
    if not s.endless_mode(ctx):return 0
    from slay_progression_rules import endless_battles
    completed=len(endless_battles(s,ctx))
    claimed=int(s.state(ctx).get('rooms',{}).get('endless_supply',{}).get('claimed',0))
    return max(0,completed//2-claimed)

SHOP_PRICE_FIELDS=(
    ('shop_unit_price_percent','Units','单位'),
    ('shop_tech_price_percent','Technologies','科技'),
    ('shop_relic_price_percent','Relics','遗物'),
    ('shop_consumable_price_percent','Consumables','消耗品'),
)
def shop_price_defaults(mode):
    return {k:100 for k,_,_ in SHOP_PRICE_FIELDS}

def normalize_shop_prices(config,mode=None):
    mode=mode or config.get('game_mode',config.get('mode','adventure'))
    defaults=shop_price_defaults(mode)
    if mode=='expedition' and tuple(config.get(k,defaults[k]) for k,_,_ in SHOP_PRICE_FIELDS)==(200,150,100,100):
        config.update(defaults)
    legacy=config.pop('shop_price_percent',None)
    # Old built-in 200% Adventure pricing migrates to the corrected defaults.
    # Preserve explicitly customized legacy rates until the player edits them.
    if legacy is not None and int(legacy)!=(200 if mode=='expedition' else 100):
        defaults={key:int(legacy) for key in defaults}
    for key,default in defaults.items():config[key]=max(1,min(1000,int(config.get(key,default))))
    return config

def shop_price_percent(ctx,name=None):
    config=normalize_shop_prices(dict(ctx.slay_config))
    if str(name).startswith('relic::'):key='shop_relic_price_percent'
    elif str(name).startswith('potion::'):key='shop_consumable_price_percent'
    else:
        from worlds.sc2 import slay_the_starcraft as s
        from slay_expedition import UNIT_CATEGORIES
        item=s._item_table().get(name)
        type_name=getattr(getattr(item,'type',None),'name','')
        is_unit=s.shop_category_for_item(name,ctx) in UNIT_CATEGORIES or s._is_unit_or_morph_unlock_type(type_name) or name in (s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,*s.PROTOSS_MERCENARY_ITEMS)
        key='shop_consumable_price_percent' if name in s.POTION_CATALOG else 'shop_unit_price_percent' if is_unit else 'shop_tech_price_percent'
    return config[key]

def selected_shop_races(ctx):
    raw=(getattr(ctx,'slay_config',None) or {}).get('races',('terran','zerg','protoss'))
    if raw is None:raw=('terran','zerg','protoss')
    if isinstance(raw,str):raw=(raw,)
    selected={str(r).lower() for r in raw}
    return [r for r in ('terran','zerg','protoss') if r in selected]

def normalize_shop_races(ctx):
    """Align legacy runtime config with the shared selector, without file I/O."""
    config=getattr(ctx,'slay_config',None)
    if not isinstance(config,dict):return
    if 'races' not in config or config.get('races') is None or isinstance(config.get('races'),str):
        ctx.slay_config=dict(config,races=selected_shop_races(ctx))

def race_shop_slots(ctx,race,base,offset=0):
    return base if race.lower() in selected_shop_races(ctx) else 0


def shop_race_allowed(s,ctx,name):
    name=str(name)
    if name.startswith(('shop::','developer::','dehaka_management::')):return True
    if name.startswith(('potion::','relic::','slay_potion::')):
        return __import__('slay_adventure_gear').gear_race_allowed(ctx,name)
    if name.startswith('bundle:'):
        row=__import__('slay_features').BUNDLES.get(name[len('bundle:'):])
        return bool(row and shop_race_allowed(s,ctx,row[1]))
    selected=selected_shop_races(ctx)
    contracts={s.TERRAN_CONTRACTS:'terran',s.ZERG_CONTRACTS:'zerg',s.PROTOSS_CONTRACTS:'protoss'}
    if name in contracts:return contracts[name] in selected
    if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:return any(r in selected for r in ('terran','zerg'))
    if name in s.TERRAN_MERCENARY_ITEMS:return 'terran' in selected
    if name in s.ZERG_MERCENARY_ITEMS:return 'zerg' in selected
    if selected==['protoss'] and s._is_mercenary_general_upgrade(name):return False
    if name in s.PROTOSS_MERCENARY_ITEMS:return 'protoss' in selected
    if name in (s.NOVA_UNLOCK,s.NOVA_BOYFRIEND) or s._is_nova_campaign_item(name,s._item_table().get(name)):return 'terran' in selected
    if name==s.KERRIGAN_UNLOCK or name in s.KERRIGAN_CUSTOM_ITEMS:return 'zerg' in selected
    if name==s.SPEAR_UNLOCK or name in s.SPEAR_CUSTOM_ITEMS:return 'protoss' in selected
    race=s._item_race_key(name)
    return race not in ('terran','zerg','protoss') or race in selected

def defense_detector_stock(names,defensive_structures,detectors,rng,extra=0):
    """Two slots each, borrowing unused slots from the other available pool."""
    structures=set(names)&set(defensive_structures);detection=set(names)&set(detectors)
    def draw(pool,count):
        pool=sorted(pool);return rng.sample(pool,min(count,len(pool)))
    # Reserve both guarantees, preferring non-overlapping items first.
    chosen=draw(structures-detection,2+extra)
    chosen+=draw(structures-set(chosen),2+extra-len(chosen))
    chosen+=draw(detection-set(chosen),2+extra)
    chosen+=draw((structures|detection)-set(chosen),4+2*extra-len(chosen))
    return chosen

def install_shop_rules(s):
    from slay_balance import track_available
    native_candidates=s.shop_candidates
    def candidates(ctx,*args,**kwargs):
        return [n for n in native_candidates(ctx,*args,**kwargs) if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n)]
    s.shop_candidates=candidates
    native_sections=s.shop_sections
    def sections(ctx,stock=None):
        result=[]
        for category,names in native_sections(ctx,stock):
            if category.split(' ')[0].lower() in ('terran','zerg','protoss') and category.split(' ')[0].lower() not in selected_shop_races(ctx):continue
            names=[n for n in names if shop_race_allowed(s,ctx,n)]
            if names:result.append((category,names))
        return result
    s.shop_sections=sections
    native_category=s.shop_category_for_item
    def category(name,ctx=None,owned_unlocks=None):
        result=native_category(name,ctx,owned_unlocks)
        from slay_balance import unit
        if result=='Mercenaries' and s._is_unit_specific_upgrade(name) and not unit(s,name):
            race=s._item_race_key(name)
            if race in ('terran','zerg','protoss'):result=race.title()+' Upgrades'
        # Use actual unit associations, not the Progressive name prefix.
        if (ctx is not None and result in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades')
                and not s._is_unit_specific_upgrade(name)):
            return 'General Upgrades'
        return result
    s.shop_category_for_item=category
    def roll(ctx,cycle,*,reroll_nonce=None,previous_stock=None):
        from slay_shop_stock import roll as stock_roll
        return stock_roll(s,ctx,cycle,reroll_nonce=reroll_nonce,previous_stock=previous_stock)
    s._roll_shop_stock=roll
    native_stock=s.shop_stock
    def stock(ctx):
        if s.state_ready(ctx):
            st=s.state(ctx);rooms=st.setdefault('rooms',{})
            token=[__import__('slay_shop_stock').VERSION,ctx.slay_config.get('game_mode'),selected_shop_races(ctx)]
            if rooms.get('race_shop_stock_version')!=token:
                rooms['race_shop_stock_version']=token;st['shop_stock_logic_version']=0
        if ctx.slay_config.get('game_mode')=='expedition' and s.state_ready(ctx):
            st=s.state(ctx);rooms=st.setdefault('rooms',{})
            if rooms.get('adventure_shop_version')!=8:
                # Refresh legacy stock once without spending credits or a reroll.
                rooms['adventure_shop_version']=8;st['shop_stock_logic_version']=0
        from slay_balance import track_available
        current=[n for n in native_stock(ctx) if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n)]
        from slay_shop_stock import reconcile_technology_stock
        return reconcile_technology_stock(s,ctx,current)
    s.shop_stock=stock
    native_unlock_stock=s._stock_after_progression_unlock
    def unlock_stock(ctx,purchased,previous):
        if purchased not in (s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS):
            return native_unlock_stock(ctx,purchased,previous)
        # Contracts are separate offers; after buying one, fill exactly the
        # two mercenary slots with currently eligible recruits/technologies.
        kept=[n for n in previous if n!=purchased and s.shop_category_for_item(n,ctx)!='Mercenaries']
        rolled=s._roll_shop_stock(ctx,s.victory_count(ctx))
        recruits=[n for n in rolled if s.shop_category_for_item(n,ctx)=='Mercenaries']
        return list(dict.fromkeys(kept+recruits))
    s._stock_after_progression_unlock=unlock_stock
    native_price=s.price_for_item
    def scaled_base(name,ctx,**kwargs):
        if name.startswith('bundle:'):
            from slay_features import missing_parts
            total=sum(price(part,ctx,**kwargs) for part in missing_parts(s,ctx,name[len('bundle:'):]))
            return max(1,round(total))
        return price(name,ctx,**kwargs)
    s.slay_scaled_base_price=scaled_base
    def price(name,ctx=None,**kwargs):
        kwargs["sale_items_override"] = ()
        from slay_balance import technology_price
        from slay_meta_tech import TECH
        if (name in TECH or name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS or
                s.shop_category_for_item(name).endswith("Upgrades")):
            value=technology_price(s,name,ctx)
        else:
            value=native_price(name,ctx,**kwargs)
        if ctx is None or not s.enabled(ctx):return value
        if name.startswith('bundle:'):return scaled_base(name,ctx,**kwargs)
        return max(1,(int(value)*shop_price_percent(ctx,name)+50)//100)
    s.price_for_item=price

def extra_supply_offers(s,ctx):
    if not pending_supplies(s,ctx):return []
    rec=s.state(ctx).setdefault('rooms',{}).setdefault('endless_supply',{'claimed':0})
    from slay_relic_rewards import choose
    rec['offers']=choose(s,ctx,'endless-supply:'+str(rec['claimed'])+':'+str(rec.get('rerolls',0)),exclude=rec.get('previous_offers',[]))
    return rec['offers']

def claim_extra_supply(s,ctx,name):
    offers=extra_supply_offers(s,ctx)
    if not pending_supplies(s,ctx) or (name not in offers and (offers or name is not None)):return False
    from slay_expedition import transaction
    from slay_adventure_gear import add_gear
    def action():
        if name and not add_gear(s,ctx,name):return False
        rec=s.state(ctx)['rooms']['endless_supply'];rec['claimed']+=1;rec.pop('offers',None);rec.pop('previous_offers',None);rec['rerolls']=0
        rooms=s.state(ctx).setdefault('rooms',{});rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+500
        return True
    return transaction(s,ctx,action)

def reroll_extra_supply(s,ctx):
    if not pending_supplies(s,ctx):return False
    offers=extra_supply_offers(s,ctx)
    if s.state(ctx)['rooms']['endless_supply'].get('rerolls',0)>=1:return False
    from slay_expedition import transaction
    def action():
        rec=s.state(ctx)['rooms']['endless_supply'];rec['previous_offers']=offers
        rec['rerolls']=1;rec.pop('offers',None);return True
    return transaction(s,ctx,action)

def open_extra_supply(manager):
    from worlds.sc2 import slay_the_starcraft as s
    if not pending_supplies(s,manager.ctx) or getattr(manager,'slay_extra_supply_popup',None):return
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    from slay_expedition import lang
    from slay_room_ui import heading,choices,reward_card
    from slay_command_ui import control,local_icon
    from slay_theme import panel
    root=BoxLayout(orientation='vertical',padding=dp(14),spacing=dp(12));panel(root)
    heading(root,'chest',subtitle=lang('Choose one of three non-Legendary relics · One reroll · Does not consume a floor','非传说遗物三选一 · 可重抽一次 · 不占用战斗楼层'))
    grid=choices(root,height=270);pop=Popup(title=lang('Bonus Supply','额外军需补给'),content=root,size_hint=(.9,.74),auto_dismiss=False)
    manager.slay_extra_supply_popup=pop;offers=extra_supply_offers(s,manager.ctx)
    def choose(name):
        if claim_extra_supply(s,manager.ctx,name):
            pop.dismiss();manager._slay_invalidate_shop_cache();manager.slay_chart_buttons=();manager.build_mission_table(0)
    for n in offers:reward_card(grid,s.shop_entry_display_name(n),s.shop_entry_description(n),local_icon(n,s.shop_entry_icon(n)),lang('Claim','领取'),lambda _,n=n:choose(n),height=270,item_name=n)
    if not offers:root.add_widget(control(lang('All eligible rewards owned · Continue','可用物品已全部拥有 · 继续'),lambda _:choose(None),size_hint_y=None,height=dp(36)))
    def reroll(*_):
        if reroll_extra_supply(s,manager.ctx):pop.dismiss();open_extra_supply(manager)
    b=control(lang('Reroll once','重新抽取（一次）'),reroll,size_hint_y=None,height=dp(36))
    b.disabled=s.state(manager.ctx)['rooms']['endless_supply'].get('rerolls',0)>=1;root.add_widget(b)
    pop.bind(on_dismiss=lambda *_:setattr(manager,'slay_extra_supply_popup',None));pop.open()

def disabled_items(s,ctx):
    values=[item for item in s.state(ctx).get('rooms',{}).get('disabled_items',[]) if not item.startswith('relic::')]
    from slay_commanders import definition,forbidden_items
    if ctx.slay_config.get('nightmare'):
        from slay_meta_tech import EXTRA_OPTION, SHOP_CODE
        values.extend((EXTRA_OPTION, SHOP_CODE))
    if definition(ctx):
        from slay_commanders import mercenary_contracts
        contracts = set(mercenary_contracts(s))
        values = [name for name in values if name not in contracts]
        foreign_gifts = s.state(ctx).get('rooms',{}).get('expedition',{}).get('overmind_stone_grants',())
        exceptions = contracts.union(foreign_gifts)
        values.extend(name for name in forbidden_items(s,ctx.slay_config.get('commander_id')) if name not in exceptions)
    return list(dict.fromkeys(values))

def toggle_disabled(s,ctx,name):
    if name.startswith("relic::"):return False
    from slay_expedition import transaction
    def action():
        values=s.state(ctx).setdefault('rooms',{}).setdefault('disabled_items',[])
        if name in values:values.remove(name)
        else:values.append(name)
        return True
    return transaction(s,ctx,action)

def disable_key(s,name):
    if name in s.EFFECT_BANK_BITS:return name
    return next((effect for effect,title in s.EFFECT_DISPLAY_NAMES.items() if title==name),name)

def install_disabling(s):
    old_augment=s.augment_network_items
    def augment(ctx,items,item_list):
        old_augment(ctx,items,item_list)
        disabled=set(disabled_items(s,ctx));codes={d.code for n,d in item_list.items() if n in disabled}
        items[:]=[item for item in items if item.item not in codes]
    s.augment_network_items=augment
    for function in ('_effective_blessings','_permanent_boon_effects'):
        native=getattr(s,function)
        def filtered(ctx,*args,_native=native,**kwargs):
            disabled=set(disabled_items(s,ctx))
            from slay_adventure_gear import gear_catalog,effect_parts
            for name in list(disabled):
                if name.startswith('relic::'):disabled.update(effect_parts(name.split('::',1)[1]))
            return [e for e in _native(ctx,*args,**kwargs) if e not in disabled]
        setattr(s,function,filtered)
    original=s.ui_signature
    s.ui_signature=lambda ctx:original(ctx)+(tuple(disabled_items(s,ctx)),)

def install(s):
    if getattr(s,'_run_options_installed',False):return
    s._run_options_installed=True
    old_init=s.initialize_context
    def initialize_context(ctx):
        old_init(ctx)
        if ctx.slay_config.get('game_mode')=='expedition':
            from slay_expedition import records
            from slay_battle_supplies import completed_battles
            if 'battle_supplies' not in records(s,ctx):
                records(s,ctx)['battle_supplies']={'claimed':completed_battles(s,ctx),'offers':{}}
                s._persist_state(ctx)
            if s.chosen_path(ctx):
                from slay_battle_supplies import expire
                expire(s,ctx,s.chosen_path(ctx)[-1])
        if s.endless_mode(ctx) and 'endless_supply' not in s.state(ctx).get('rooms',{}):
            s.state(ctx).setdefault('rooms',{})['endless_supply']={'claimed':len(s.state(ctx).get('endless',{}).get('history',[]))//2}
            s._persist_state(ctx)
        if s.enabled(ctx) and ctx.slay_config.get('game_speed','default') in ('default',None):
            ctx.game_speed=5
    s.initialize_context=initialize_context
    native_buy=s.can_buy_shop_item
    def can_buy(ctx,name):
        if ctx.slay_config.get('unlock_all') and name in s._item_table() and not s._is_nova_campaign_item(name,s._item_table()[name]):return s._eligible_to_buy(ctx,name)
        return native_buy(ctx,name)
    s.can_buy_shop_item=can_buy
    native_inventory=s.inventory_rows
    def inventory(ctx):
        result=native_inventory(ctx)
        from slay_adventure_gear import enabled,gear,title,description,icon_path,effect_parts,POTION,RELIC
        if not enabled(ctx):return result
        data=gear(s,ctx)
        # Relic effects are already described and controlled by their relic entry.
        # Keep independent boons/mutations; omit only the underlying blessing rows.
        represented={s.EFFECT_DISPLAY_NAMES.get(e,e) for relic in data['relics'] for e in effect_parts(relic)}
        result=[row for row in result if not (row.get('type') in ('Blessing','Boon') and row['name'] in represented)]
        for prefix,values,category in [(POTION,data['potions'],'Supplies'),(POTION,data['support'],'Support'),(RELIC,data['relics'],'Relics')]:
            for effect in dict.fromkeys(values):
                name=prefix+effect
                result.append(dict(name=name,display_name=title(s,name),section=category,category=category,type=category,
                    total=values.count(effect),shop_count=values.count(effect),ap_count=0,description=description(s,name),icon=str(icon_path(name))))
        return result
    s.inventory_rows=inventory
    old_stock=s.shop_stock
    def stock(ctx):
        if not ctx.slay_config.get('unlock_all'):return old_stock(ctx)
        from BaseClasses import ItemClassification
        from worlds.sc2.item.item_tables import key_item_table
        owned=s._owned_unlock_names(ctx)
        names={n for n,d in s._item_table().items() if d.code is not None and n not in key_item_table
            and not d.classification & ItemClassification.trap
            and s.shop_category_for_item(n,ctx,owned) not in ('Other','Blessings','Boons') and s.can_buy_shop_item(ctx,n)}
        custom={s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS,*s.PROTOSS_MERCENARY_ITEMS,s.KERRIGAN_UNLOCK,s.NOVA_UNLOCK,s.NOVA_BOYFRIEND,s.SPEAR_UNLOCK,*s.KERRIGAN_CUSTOM_ITEMS,*s.SPEAR_CUSTOM_ITEMS,*s.MERCENARY_CUSTOM_UPGRADE_ITEMS}
        names.update(n for n in custom if s.can_buy_shop_item(ctx,n))
        from slay_balance import track_available
        return sorted(n for n in names if shop_race_allowed(s,ctx,n) and track_available(s,ctx,n))
    s.shop_stock=stock
    def sales(ctx, *, preserve=True):
        if s.enabled(ctx) and s.state_ready(ctx):
            state = s.state(ctx)
            legacy = state.get('rooms', {}).pop('adventure_sales', None)
            if state.get('shop_sale_items') or legacy is not None:
                state['shop_sale_items'] = []
                s._persist_state(ctx)
        return []

    s.preview_shop_sales = lambda ctx, stock, *, reroll_nonce: []
    s.shop_sale_items = sales
    s._roll_shop_sales = sales
    s.is_shop_sale_item = lambda ctx, name, **kwargs: False
    install_shop_rules(s)
    install_disabling(s)

def install_saved_presets(manager,add_field,registry,custom,slider,refresh):
    """Mode-local presets and portable JSON sharing; imports are data, never code."""
    import json,os,copy
    from pathlib import Path
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.textinput import TextInput
    from kivy.uix.spinner import Spinner
    from kivy.uix.label import Label
    from kivy.uix.popup import Popup
    from kivy.metrics import dp
    from slay_expedition import lang
    from slay_command_ui import control
    from slay_theme import panel
    from worlds.sc2.slay_launcher import data_root
    path=(Path(os.environ['SLAY_RUN_DIR'])/'settings_presets.json') if os.environ.get('SLAY_UI_TEST') and os.environ.get('SLAY_RUN_DIR') else data_root()/'Config'/'settings_presets.json'
    mode_widget=registry['mode'];modes=('adventure','endless','expedition')
    scopes={'length':('adventure',),'supply':('adventure',),'signals':('adventure',),'checkpoint':('adventure','endless'),
      'minimum_mutators':('adventure','endless'),'minimum_blessings':('adventure','endless'),'endless':('endless',),
      'supply_count':('adventure','expedition'),'signal_count':('adventure','expedition'),
      'enable_potions':('adventure','endless'),'enable_relics':('adventure','endless'),'fog':('adventure','expedition'),
      'mutation_quality':('expedition',),'blessing_quality':('expedition',),'enable_shop_refresh':('expedition',),
      'adventure_start_three_units':('expedition',),'show_future_acts':('expedition',),'commander_mode':('expedition',)}
    for a in range(1,5):
        scopes['act_mutations_'+str(a)]=scopes['act_blessings_'+str(a)]=('expedition',)
    def active_keys(mode):return {k for k in registry if k!='mode' and mode in scopes.get(k,modes)}
    def read():
        if not path.exists():return {mode:{} for mode in modes}
        data=json.loads(path.read_text('utf-8'))
        if data.get('version')==2 and isinstance(data.get('modes'),dict):return {mode:data['modes'].get(mode,{}) for mode in modes}
        if data.get('version')==1 and isinstance(data.get('presets'),dict):
            result={mode:{} for mode in modes}
            for name,entry in data['presets'].items():
                mode=entry.get('settings',{}).get('mode','adventure')
                if mode in result:result[mode][name]=entry
            return result
        raise ValueError(lang('Unsupported preset file.','预设文件格式不受支持。'))
    def write(data):
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(dict(version=2,modes=data),ensure_ascii=False,indent=2),'utf-8');temp.replace(path)
    def capture():
        mode=mode_widget.slay_value;result={'mode':mode}
        for key in active_keys(mode):
            w=registry[key];result[key]=w.slay_value if hasattr(w,'slay_value') else bool(w.active) if hasattr(w,'active') else w.text
        return dict(settings=result,custom=custom.active,difficulty_preset=int(slider.value),loaded_name=getattr(manager,'slay_loaded_preset_name',None))
    defaults={mode:copy.deepcopy(capture()) for mode in modes}
    # Fresh defaults retain each mode's controls, even if currently hidden.
    for mode in modes:
        defaults[mode]['settings']={'mode':mode,**{key:(registry[key].slay_value if hasattr(registry[key],'slay_value') else bool(registry[key].active) if hasattr(registry[key],'active') else registry[key].text) for key in active_keys(mode)}}
        defaults[mode]['settings'].update({key:str(value) for key,value in shop_price_defaults(mode).items()})
        if mode in ('adventure','expedition'):
            defaults[mode]['settings'].update(supply_count='4',signal_count='4')
    drafts={mode_widget.slay_value:capture()};current=[mode_widget.slay_value];busy=[False]
    def validate(entry,mode):
        if not isinstance(entry,dict) or not isinstance(entry.get('settings'),dict):raise ValueError(lang('Invalid preset.','预设格式无效。'))
        values=dict(entry['settings'])
        values.setdefault('developer_mode',False)
        values.setdefault('show_future_acts',False)
        for key in list(shop_price_defaults(mode))+['shop_price_percent']:
            if key in values and not 1<=int(values[key])<=1000:raise ValueError(lang('Shop prices must be between 1% and 1000%.','商店价格倍率必须在1%至1000%之间。'))
        normalize_shop_prices(values,mode)
        if mode=='expedition':values.setdefault('enable_shop_refresh',True)
        if values.get('mode')!=mode:raise ValueError(lang('This preset belongs to another game mode.','该预设属于其他游戏模式，请先切换到对应模式。'))
        if not isinstance(entry.get('custom'),bool) or type(entry.get('difficulty_preset')) is not int or not 0<=entry['difficulty_preset']<=len(PRESETS)-1:raise ValueError(lang('Invalid difficulty preset.','难度预设无效。'))
        for key,value in values.items():
            if key=='mode' or key not in active_keys(mode):continue
            w=registry[key]
            if hasattr(w,'slay_labels'):
                if value not in w.slay_labels:raise ValueError(lang('Invalid selection: ','无效选项：')+key)
            elif hasattr(w,'active'):
                if type(value) is not bool:raise ValueError(lang('Invalid switch: ','无效开关：')+key)
            else:
                if key=='seed':
                    if str(value).strip():int(value)
                    continue
                number=float(value)
                if key not in ('mutation','blessing','victory') and number!=int(number):raise ValueError(lang('A whole number is required: ','必须填写整数：')+key)
                maximum=1000 if key in shop_price_defaults(mode) else 5 if key.endswith('_quality') else 6 if mode=='expedition' and key in ('supply_count','signal_count') else 20 if key.startswith(('act_','minimum_')) else 31 if key=='length' else 6 if key=='endless' else 100000
                if not 0<=number<=maximum or (key in ('length','endless') or key in shop_price_defaults(mode)) and number<(2 if key=='length' else 1):raise ValueError(lang('Value out of range: ','数值超出范围：')+key)
        if not any(values.get('race_'+r,True) for r in ('terran','zerg','protoss')):raise ValueError(lang('Select at least one race.','至少选择一个种族。'))
        return {k:v for k,v in values.items() if k=='mode' or k in active_keys(mode)}
    def apply_entry(entry):
        mode=mode_widget.slay_value;values=validate(entry,mode);busy[0]=True
        try:
            custom.active=True
            ordered=sorted((k,v) for k,v in values.items() if k!='mode')
            ordered.sort(key=lambda p:0 if p[0].startswith('race_') and p[1] else 1)
            for key,value in ordered:
                w=registry[key]
                if hasattr(w,'slay_labels'):w.text=w.slay_labels[value]
                elif hasattr(w,'active'):w.active=value
                else:w.text=str(value)
            slider.value=entry['difficulty_preset'];custom.active=entry['custom'];refresh()
            manager.slay_loaded_preset_name=entry.get('loaded_name')
        finally:busy[0]=False
        drafts[mode]=capture();return capture()
    def notify_loaded(name):
        manager.slay_loaded_preset_name=name;drafts[mode_widget.slay_value]=capture()
        for callback in ('slay_update_flow_caption','slay_refresh_difficulty_description','slay_refresh_quick_presets'):
            fn=getattr(manager,callback,None)
            if fn:fn()
    def default_names():return [lang(en,zh) for en,zh,*_ in PRESETS]
    def save(name):
        name=name.strip()
        if not name or len(name)>80 or name in default_names():raise ValueError(lang('Use a unique name of 1–80 characters.','请填写1至80字且不与默认难度重复的名称。'))
        entry=capture();validate(entry,mode_widget.slay_value)
        data=read();data[mode_widget.slay_value][name]=entry;write(data)
        fn=getattr(manager,'slay_refresh_quick_presets',None)
        if fn:fn()
        return name
    def load(name):
        if name in default_names():
            custom.active=False;slider.value=default_names().index(name);refresh()
        else:apply_entry(read()[mode_widget.slay_value][name])
        notify_loaded(name);return capture()
    def export_preset(name,destination):
        if name in default_names():
            before=capture();entry=load(name);apply_entry(before);notify_loaded(before.get('loaded_name'))
        else:entry=read()[mode_widget.slay_value][name]
        entry=copy.deepcopy(entry);entry['settings']=validate(entry,mode_widget.slay_value)
        target=Path(destination).expanduser();target=target if target.suffix.lower()=='.json' else target.with_suffix('.json')
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=target.with_suffix('.json.tmp');temp.write_text(json.dumps(dict(format='SlayTheStarCraft.SettingsPreset',version=1,name=name,mode=mode_widget.slay_value,preset=entry),ensure_ascii=False,indent=2),'utf-8');temp.replace(target);return str(target)
    def import_preset(source):
        source=Path(source).expanduser()
        if source.stat().st_size>1024*1024:raise ValueError(lang('Preset file is too large.','预设文件过大。'))
        data=json.loads(source.read_text('utf-8-sig'))
        if data.get('format')!='SlayTheStarCraft.SettingsPreset' or data.get('version')!=1:raise ValueError(lang('Unsupported share file.','不支持的分享文件格式。'))
        mode=mode_widget.slay_value
        if data.get('mode')!=mode:raise ValueError(lang('Switch to the preset’s game mode before importing.','请先切换到该预设对应的游戏模式再导入。'))
        entry=copy.deepcopy(data['preset']);entry['settings']=validate(entry,mode)
        name=str(data.get('name','')).strip()
        if not name or len(name)>80:raise ValueError(lang('Invalid preset name.','预设名称无效。'))
        if name in default_names():name+=lang(' (imported)','（导入）')
        presets=read();base=name;i=2
        while name in presets[mode]:name=f'{base} ({i})';i+=1
        presets[mode][name]=entry;write(presets)
        fn=getattr(manager,'slay_refresh_quick_presets',None)
        if fn:fn()
        return name
    def remember(*_):
        if not busy[0] and mode_widget.slay_value==current[0]:drafts[current[0]]=capture()
    def changed_mode(*_):
        mode=mode_widget.slay_value
        if mode==current[0] or busy[0]:return
        current[0]=mode;apply_entry(copy.deepcopy(drafts.get(mode,defaults[mode])))
        notify_loaded(getattr(manager,'slay_loaded_preset_name',None))
    def clear_loaded(*_):
        if not busy[0] and mode_widget.slay_value==current[0]:notify_loaded(None)
    for key,w in registry.items():
        if key!='mode':w.bind(**{'active' if hasattr(w,'active') else 'text':remember})
    custom.bind(active=remember);slider.bind(value=remember);mode_widget.bind(text=changed_mode)
    custom.bind(active=clear_loaded);slider.bind(value=clear_loaded)
    quick=BoxLayout(size_hint_y=None,height=dp(36),spacing=dp(8))
    placeholder=lang('Read a saved difficulty preset','读取已保存的难度预设')
    choice=Spinner(text=placeholder,size_hint_x=.72)
    status=Label(text='',size_hint_y=None,height=dp(0))
    def refresh_quick(*_):
        choice.values=default_names()+sorted(read()[mode_widget.slay_value])
        name=getattr(manager,'slay_loaded_preset_name',None)
        choice.text=name if name in choice.values else placeholder
    def read_quick(*_):
        try:
            if choice.text in choice.values:load(choice.text)
        except Exception as exc:
            manager.slay_difficulty_description.text=str(exc)
    quick.add_widget(choice);quick.add_widget(control(lang('Read preset','读取预设'),read_quick))
    manager.slay_preset_panel.add_widget(quick,index=1)
    manager.slay_refresh_quick_presets=refresh_quick;manager.slay_quick_preset_selector=choice;manager.slay_read_quick_preset=read_quick
    mode_widget.bind(text=refresh_quick);refresh_quick()
    def open_presets(*_,action='share'):
        root=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(10));panel(root)
        def names():return default_names()+sorted(read()[mode_widget.slay_value])
        choice=Spinner(text=names()[0],values=names(),size_hint_y=None,height=dp(36))
        name=TextInput(hint_text=lang('Preset name','预设名称'),multiline=False,size_hint_y=None,height=dp(36))
        file=TextInput(text=str(path.parent/'SharedPreset.json'),hint_text=lang('JSON file path to share','分享预设JSON文件路径'),multiline=False,size_hint_y=None,height=dp(36))
        from slay_theme import register_paint,palette
        for field in (name,file):
            def paint(w=field):
                w.background_normal=w.background_active='';w.background_color=palette()['base']
                w.foreground_color=palette()['text'];w.cursor_color=palette()['accent']
            register_paint(field,paint)
        status=Label(text=lang('Includes the current mode’s difficulty, additional settings and developer options.','保存当前模式的难度、额外设置与开发者选项，不含玩家名、存档名和进度。'),font_size=dp(13));status.bind(size=lambda w,v:setattr(w,'text_size',v))
        for w in ((name,status) if action=='save' else (choice,status) if action=='load' else (choice,file,status)):root.add_widget(w)
        def perform(action):
            try:
                if action=='save':choice.text=save(name.text);status.text=lang('Saved.','已保存。')
                elif action=='load':load(choice.text);status.text=lang('Loaded.','已读取。')
                elif action=='export':status.text=lang('Exported: ','已导出：')+export_preset(choice.text,file.text)
                else:choice.text=import_preset(file.text);status.text=lang('Imported. Select Load to apply.','已导入，点击读取后应用。')
                choice.values=names()
            except Exception as exc:status.text=str(exc)
        choices={'save':[(('Save current','保存当前','save'),)],'load':[(('Load selected','读取选中','load'),)],'share':[(('Export JSON','导出分享文件','export'),('Import JSON','导入分享文件','import'))]}
        for buttons in choices[action]:
            row=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(8))
            for en,zh,action in buttons:row.add_widget(control(lang(en,zh),lambda _,a=action:perform(a)))
            root.add_widget(row)
        pop=Popup(title=lang('Settings Presets · ','设置预设 · ')+mode_widget.text,content=root,size_hint=(.8,None),height=dp(430))
        root.add_widget(control(lang('Close','关闭'),pop.dismiss,size_hint_y=None,height=dp(36)));pop.open()
    module=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(8),size_hint_y=None,height=dp(96));panel(module)
    module.add_widget(Label(text=lang('Settings Presets','设置预设'),font_size=dp(17)))
    row=BoxLayout(spacing=dp(10));module.add_widget(row)
    for en,zh,action in [('Save preset','保存预设','save'),('Load preset','读取预设','load'),('Export / Import','导出 / 导入预设','share')]:
        row.add_widget(control(lang(en,zh),lambda _,a=action:open_presets(action=a)))
    manager.slay_settings_preset_module=module
    manager.slay_save_settings_preset=save;manager.slay_load_settings_preset=load;manager.slay_settings_preset_capture=capture
    manager.slay_export_settings_preset=export_preset;manager.slay_import_settings_preset=import_preset
    manager.slay_open_settings_presets=open_presets;manager.slay_settings_preset_path=path


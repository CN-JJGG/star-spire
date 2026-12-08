import inspect
from typing import *
import asyncio
import logging

from BaseClasses import ItemClassification
from NetUtils import JSONMessagePart
from kvui import GameManager, HoverBehavior, ServerToolTip, KivyJSONtoTextParser, LogtoUI
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.uix.gridlayout import GridLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.tooltip import MDTooltip
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.image import AsyncImage
from kivy.loader import Loader
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.graphics import Color, Line, Rectangle
from kivy.graphics.instructions import InstructionGroup

from .client import SC2Context, calc_unfinished_nodes, is_mission_available, compute_received_items, STARCRAFT2
from .item.item_descriptions import item_descriptions
from .item.item_annotations import ITEM_NAME_ANNOTATIONS
from .mission_order.entry_rules import RuleData, SubRuleRuleData, ItemRuleData
from .mission_tables import lookup_id_to_mission, campaign_race_exceptions, \
    SC2Mission, SC2Race
from .locations import LocationType, lookup_location_id_to_type, lookup_location_id_to_flags
from .options import LocationInclusion, MissionOrderScouting
from . import SC2World
from . import slay_the_starcraft as slay
from . import slay_launcher


class HoverableButton(HoverBehavior, Button):
    pass


class MissionButton(HoverableButton, MDTooltip):
    tooltip_text = StringProperty("Test")
    mission_id = NumericProperty(-1)
    is_exit = BooleanProperty(False)
    is_goal = BooleanProperty(False)
    showing_tooltip = BooleanProperty(False)

    def __init__(self, *args, **kwargs):
        super(HoverableButton, self).__init__(**kwargs)
        self._tooltip = ServerToolTip(text=self.text, markup=True)
        self._tooltip.padding = [5, 2, 5, 2]

    def on_enter(self):
        # Slay modal hover guard.
        if getattr(getattr(self.ctx, 'ui', None), 'slay_modal_open', False):
            self.remove_tooltip()
            return
        self._tooltip.text = self.tooltip_text

        if self.tooltip_text != "":
            self.display_tooltip()

    def on_leave(self):
        self.remove_tooltip()
    
    def display_tooltip(self, *args):
        self.showing_tooltip = True
        return super().display_tooltip(*args)
    
    def remove_tooltip(self, *args):
        self.showing_tooltip = False
        return super().remove_tooltip(*args)

    @property
    def ctx(self) -> SC2Context:
        return App.get_running_app().ctx

class CampaignScroll(ScrollView):
    border_on = BooleanProperty(False)

class MultiCampaignLayout(GridLayout):
    pass

class DownloadDataWarningMessage(Label):
    pass

class CampaignLayout(GridLayout):
    pass

class RegionLayout(GridLayout):
    pass

class ColumnLayout(GridLayout):
    pass

class MissionLayout(GridLayout):
    pass

class MissionCategory(GridLayout):
    pass


class SC2JSONtoKivyParser(KivyJSONtoTextParser):
    def _handle_item_name(self, node: JSONMessagePart):
        item_name = node["text"]
        if self.ctx.slot_info[node["player"]].game != STARCRAFT2 or item_name not in item_descriptions:
            return super()._handle_item_name(node)

        flags = node.get("flags", 0)
        item_types = []
        if flags & ItemClassification.progression:
            item_types.append("progression")
        if flags & ItemClassification.useful:
            item_types.append("useful")
        if flags & ItemClassification.trap:
            item_types.append("trap")
        if not item_types:
            item_types.append("normal")

        # TODO: Some descriptions are too long and get cut off. Is there a general solution or does someone need to manually check every description?
        desc = item_descriptions[item_name].replace(". \n", ".<br>").replace(". ", ".<br>").replace("\n", "<br>")
        annotation = ITEM_NAME_ANNOTATIONS.get(item_name)
        if annotation is not None:
            desc = f"{annotation}<br>{desc}"
        ref = "Item Class: " + ", ".join(item_types) + "<br><br>" + desc
        node.setdefault("refs", []).append(ref)
        return super(KivyJSONtoTextParser, self)._handle_item_name(node)

    def _handle_text(self, node: JSONMessagePart):
        if node.get("keep_markup", False):
            for ref in node.get("refs", []):
                node["text"] = f"[ref={self.ref_count}|{ref}]{node['text']}[/ref]"
                self.ref_count += 1
            return super(KivyJSONtoTextParser, self)._handle_text(node)
        else:
            return super()._handle_text(node)


class SC2Manager(GameManager):
    base_title = "Archipelago Starcraft 2 Client"

    campaign_panel: Optional[MultiCampaignLayout] = None
    campaign_scroll_panel: Optional[CampaignScroll] = None
    last_checked_locations: Set[int] = set()
    last_items_received: List[int] = []
    last_shown_tooltip: int = -1
    last_data_out_of_date = False
    mission_buttons: List[MissionButton] = []
    launching: Union[bool, int] = False  # if int -> mission ID
    refresh_from_launching = True
    first_check = True
    first_mission = ""
    button_colors: Dict[SC2Race, Tuple[float, float, float]] = {}
    ctx: SC2Context

    def __init__(self, ctx: SC2Context) -> None:
        super().__init__(ctx)
        self.json_to_kivy_parser = SC2JSONtoKivyParser(ctx)
        self.minimized = False
        # Slay the StarCraft v0.2 UI state.
        self.last_slay_signature = ()
        self.slay_edge_group = None
        self.slay_edge_retry_count = 0
        self.slay_edge_last_geometry = None
        self.slay_edge_stable_passes = 0
        self.slay_modal_open = False
        self.slay_modal_button_state = []
        self.slay_header = None
        self.slay_map_summary = None
        self.slay_credit_label = None
        self.slay_inventory_button = None
        self.slay_shop_button = None
        # v0.2.107 shop prewarm state. Keep the cache keyed by every
        # input that can change stock, prices, ownership, or metadata.
        self.slay_shop_cache_signature = None
        self.slay_shop_cache = None
        self.slay_shop_prewarm_event = None
        self.slay_shop_popup = None
        self.slay_shop_reopen_pending = False
        self.slay_initial_map_scroll_done = False

    def on_start(self) -> None:
        from . import gui_config
        warnings, window_width, window_height = gui_config.get_window_defaults()
        from kivy.core.window import Window
        original_size_x, original_size_y = Window.size
        Window.size = window_width, window_height
        Window.left -= max((window_width - original_size_x) // 2, 0)
        Window.top -= max((window_height - original_size_y) // 2, 0)
        # Add the logging handler manually here instead of using `logging_pairs` to avoid adding 2 unnecessary tabs
        logging.getLogger("Starcraft2").addHandler(LogtoUI(self.log_panels["All"].on_log))
        for startup_warning in warnings:
            logging.getLogger("Starcraft2").warning(f"Startup WARNING: {startup_warning}")
        for race in (SC2Race.TERRAN, SC2Race.PROTOSS, SC2Race.ZERG):
            errors, color = gui_config.get_button_color(race.name)
            self.button_colors[race] = color
            for error in errors:
                logging.getLogger("Starcraft2").warning(f"{race.name.title()} button color setting: {error}")

    def clear_tooltip(self) -> None:
        for button in self.mission_buttons:
            button.remove_tooltip()

    def shown_tooltip(self) -> int:
        for button in self.mission_buttons:
            if button.showing_tooltip:
                return button.mission_id
        return -1

    def build(self):
        container = super().build()

        # Slay the StarCraft v0.2.106 fixed launcher header.
        campaign_root = BoxLayout(orientation="vertical")
        panel = self.add_client_tab("Starcraft 2 Launcher", campaign_root)
        self.slay_mission_tab = panel  # Slay portable launcher
        self.slay_header = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=0,
            spacing=dp(8), padding=[dp(8), dp(4), dp(8), dp(4)], opacity=0,
        )
        self.slay_header.add_widget(Label(
            text="[b]SLAY THE STARCRAFT[/b]", markup=True,
            halign="left", size_hint_x=0.30,
        ))
        self.slay_credit_label = Label(text="", markup=True, size_hint_x=0.24)
        self.slay_header.add_widget(self.slay_credit_label)
        self.slay_inventory_button = Button(text="INVENTORY", size_hint_x=0.22, disabled=True)
        self.slay_inventory_button.bind(on_release=self.open_slay_inventory)
        self.slay_header.add_widget(self.slay_inventory_button)
        self.slay_shop_button = Button(text="SHOP", size_hint_x=0.24, disabled=True)
        self.slay_shop_button.bind(on_release=self.open_slay_shop)
        self.slay_header.add_widget(self.slay_shop_button)
        campaign_root.add_widget(self.slay_header)

        self.slay_mission_shell = BoxLayout(orientation="horizontal")
        self.slay_mission_shell.add_widget(Label(text="", size_hint_x=0.10))
        self.campaign_scroll_panel = CampaignScroll(size_hint_x=0.80)
        self.slay_mission_shell.add_widget(self.campaign_scroll_panel)
        self.slay_mission_shell.add_widget(Label(text="", size_hint_x=0.10))
        campaign_root.add_widget(self.slay_mission_shell)
        self.campaign_panel = MultiCampaignLayout()
        self.campaign_scroll_panel.add_widget(self.campaign_panel)
        slay_launcher.install_launcher_tab(self)  # Slay portable launcher

        Clock.schedule_interval(self.build_mission_table, 0.5)

        return container

    def build_mission_table(self, dt) -> None:
        self._slay_refresh_header()  # Slay fixed header
        if self.launching:
            assert self.campaign_panel is not None
            self.refresh_from_launching = False

            self.campaign_panel.clear_widgets()
            self.campaign_panel.add_widget(Label(
                text="Launching Mission: " + lookup_id_to_mission[self.launching].mission_name
            ))
            if self.ctx.ui:
                self.ctx.ui.clear_tooltip()
            return
        
        sorted_items_received = sorted([item.item for item in self.ctx.items_received])
        slay_signature = slay.ui_signature(self.ctx)  # Slay the StarCraft v0.2
        shown_tooltip = self.shown_tooltip()
        hovering_tooltip = (
            self.last_shown_tooltip != -1
            and self.last_shown_tooltip == shown_tooltip
        )
        data_changed = (
            self.last_checked_locations != self.ctx.checked_locations
            or self.last_items_received != sorted_items_received
            or self.last_slay_signature != slay_signature
        )
        needs_redraw = (
            data_changed
            and not hovering_tooltip
            or not self.refresh_from_launching
            or self.last_data_out_of_date != self.ctx.data_out_of_date
            or self.first_check
        )
        self.last_shown_tooltip = shown_tooltip
        if not needs_redraw:
            return

        assert self.campaign_panel is not None
        self.refresh_from_launching = True

        self.clear_tooltip()
        self.campaign_panel.clear_widgets()
        if self.ctx.data_out_of_date:
            self.campaign_panel.add_widget(Label(text="", padding=[0, 5, 0, 5]))
            warning_label = DownloadDataWarningMessage(
                text="Map/Mod data is out of date. Run /download_data in the client",
                padding=[0, 25, 0, 25],
            )
            self.campaign_scroll_panel.border_on = True
            self.campaign_panel.add_widget(warning_label)
        else:
            self.campaign_scroll_panel.border_on = False
        self.last_data_out_of_date = self.ctx.data_out_of_date
        if len(self.ctx.custom_mission_order) == 0:
            self.campaign_panel.add_widget(Label(text="Connect to a world to see a mission layout here."))
            return

        self.last_checked_locations = self.ctx.checked_locations.copy()
        self.last_items_received = sorted_items_received
        self.last_slay_signature = slay_signature
        self.first_check = False

        widget_run = (id(self.ctx.slay_config), self.ctx.slay_config.get('run_id')) if slay.enabled(self.ctx) else None
        if widget_run is None or getattr(self, '_slay_widget_run', None) != widget_run:
            self._slay_mission_widget_cache = {}
        self._slay_widget_run = widget_run
        self.mission_buttons = []

        available_missions, available_layouts, available_campaigns, unfinished_missions = calc_unfinished_nodes(self.ctx)

        # The MultiCampaignLayout widget needs a default height of 15 (set in the .kv) to display the above Labels correctly
        multi_campaign_layout_height = 15

        # Fetching IDs of all the locations with hints  
        self.hints_to_highlight = []
        hints = self.ctx.stored_data.get(f"_read_hints_{self.ctx.team}_{self.ctx.slot}")
        if hints:
            for hint in hints:
                if hint['finding_player'] == self.ctx.slot and not hint['found']:
                    self.hints_to_highlight.append(hint['location'])

        MISSION_BUTTON_HEIGHT = 50
        MISSION_BUTTON_PADDING = 6
        SLAY_MISSION_GAP = 36 if slay.enabled(self.ctx) else 0
        for campaign_idx, campaign in enumerate(self.ctx.custom_mission_order):
            longest_column = max(len(col) for layout in campaign.layouts for col in layout.missions)
            if longest_column == 1:
                campaign_layout_height = 115
            else:
                campaign_layout_height = (longest_column + 2) * (MISSION_BUTTON_HEIGHT + MISSION_BUTTON_PADDING) + max(0, longest_column - 1) * SLAY_MISSION_GAP
            multi_campaign_layout_height += campaign_layout_height
            campaign_layout = CampaignLayout(size_hint_y=None, height=campaign_layout_height)
            campaign_layout.add_widget(
                Label(text=campaign.name, size_hint_y=None, height=25, outline_width=1)
            )
            mission_layout = MissionLayout(padding=[10,0,10,0])
            for layout_idx, layout in enumerate(campaign.layouts):
                layout_panel = RegionLayout()
                layout_panel.add_widget(
                    Label(text=layout.name, size_hint_y=None, height=25, outline_width=1))
                column_panel = ColumnLayout()

                for column in layout.missions:
                    category_panel = MissionCategory(padding=[2,MISSION_BUTTON_PADDING,2,MISSION_BUTTON_PADDING], spacing=[0, SLAY_MISSION_GAP])
                    
                    for mission in column:
                        mission_id = mission.mission_id

                        # Empty mission slots
                        if mission_id == -1:
                            column_spacer = Label(text='', size_hint_y=None, height=MISSION_BUTTON_HEIGHT)
                            category_panel.add_widget(column_spacer)
                            continue

                        mission_obj = lookup_id_to_mission[mission_id]
                        mission_finished = self.ctx.is_mission_completed(mission_id)
                        is_layout_exit = mission_id in layout.exits and not mission_finished
                        is_campaign_exit = mission_id in campaign.exits and not mission_finished

                        text, tooltip = self.mission_text(
                            self.ctx, mission_id, mission_obj,
                            layout_idx, is_layout_exit, layout.name,
                            campaign_idx, is_campaign_exit, campaign.name,
                            available_missions, available_layouts, available_campaigns, unfinished_missions
                        )

                        mission_button = self._slay_mission_widget_cache.get(mission_id) if widget_run else None
                        if mission_button is None:
                            mission_button = MissionButton(text=text, size_hint_y=None, height=MISSION_BUTTON_HEIGHT)
                            mission_button.bind(on_press=self.mission_callback)
                            if widget_run:
                                self._slay_mission_widget_cache[mission_id] = mission_button
                        else:
                            if mission_button.parent:
                                mission_button.parent.remove_widget(mission_button)
                            mission_button.text = text
                        mission_button.is_goal = False
                        mission_button.is_exit = False

                        mission_button.mission_id = mission_id

                        if mission_id in self.ctx.final_mission_ids:
                            mission_button.is_goal = True
                        if is_layout_exit or is_campaign_exit:
                            mission_button.is_exit = True

                        mission_race = mission_obj.race
                        if mission_race == SC2Race.ANY:
                            mission_race = mission_obj.campaign.race
                        race = campaign_race_exceptions.get(mission_obj, mission_race)
                        if race in self.button_colors:
                            mission_button.background_color = self.button_colors[race]
                        # Slay route-state overlays and difficulty warning.
                        self._slay_add_route_state_overlay(mission_button, slay.node_status(self.ctx, mission_id))
                        if slay.mission_is_difficulty_outlier(self.ctx, mission_id):
                            self._slay_add_difficulty_outline(mission_button)
                        mission_button.tooltip_text = tooltip
                        self.mission_buttons.append(mission_button)
                        category_panel.add_widget(mission_button)

                    # layout_panel.add_widget(Label(text=""))
                    column_panel.add_widget(category_panel)
                layout_panel.add_widget(column_panel)
                mission_layout.add_widget(layout_panel)
            campaign_layout.add_widget(mission_layout)
            self.campaign_panel.add_widget(campaign_layout)
        # Slay the StarCraft v1.0.2.17 scrollable route-map summary.
        if slay.enabled(self.ctx):
            self.slay_map_summary = GridLayout(
                cols=3, size_hint_y=None, height=dp(190),
                spacing=dp(18), padding=[dp(10), dp(10), dp(10), dp(8)],
            )
            slay_map_summary_paragraphs = (
                "Once you choose a mission, you cannot change your path. Once you complete a mission, you cannot return to it. Mission credit rewards are adjusted based on number of mutations, number of blessings, and how difficult of a mission it is. Hover over each mission to see what rewards it has to plan your route.",
                "Don’t forget to click on the shop button to buy units and upgrades. You can also click on the inventory button to view what units and upgrades you already have.",
                "The missions with the light blue border are available to select. The missions with red borders are considered to be more difficult but yield higher credit rewards. The missions with check marks are the ones you have completed. The missions with “X” are missions that are no longer accessible from the path you are on.",
            )
            for paragraph in slay_map_summary_paragraphs:
                summary_box = BoxLayout(
                    orientation="vertical", padding=[dp(10), dp(8), dp(10), dp(8)],
                )
                with summary_box.canvas.before:
                    summary_box._slay_summary_bg_color = Color(0.055, 0.090, 0.145, 0.96)
                    summary_box._slay_summary_bg = Rectangle(pos=summary_box.pos, size=summary_box.size)
                    summary_box._slay_summary_border_color = Color(0.52, 0.55, 0.60, 1.0)
                    summary_box._slay_summary_border = Line(
                        rectangle=(summary_box.x, summary_box.y, summary_box.width, summary_box.height),
                        width=1.1,
                    )

                def _sync_summary_box(widget, _value, rect=summary_box._slay_summary_bg, line=summary_box._slay_summary_border) -> None:
                    rect.pos = widget.pos
                    rect.size = widget.size
                    line.rectangle = (widget.x, widget.y, widget.width, widget.height)

                summary_box.bind(pos=_sync_summary_box, size=_sync_summary_box)
                summary_label = Label(
                    text=paragraph, halign="left", valign="top", font_size="16sp",
                )
                summary_label.bind(
                    size=lambda label, size: setattr(
                        label, "text_size", (max(0, size[0] - dp(2)), max(0, size[1] - dp(2)))
                    )
                )
                summary_box.add_widget(summary_label)
                self.slay_map_summary.add_widget(summary_box)
            self.campaign_panel.add_widget(self.slay_map_summary)
            multi_campaign_layout_height += dp(190)
        else:
            self.slay_map_summary = None
        self.campaign_panel.height = multi_campaign_layout_height
        if slay.enabled(self.ctx):
            # The Slay route is bottom-to-top. Once real mission buttons exist,
            # force the first map view to the opening layer and then leave the
            # player's scroll position alone for the rest of the session.
            if self.mission_buttons and not getattr(self, "slay_initial_map_scroll_done", False):
                self.campaign_scroll_panel.scroll_y = 0.0
                Clock.schedule_once(lambda _dt: setattr(self.campaign_scroll_panel, "scroll_y", 0.0), 0)
                Clock.schedule_once(lambda _dt: setattr(self.campaign_scroll_panel, "scroll_y", 0.0), 0.20)
                self.slay_initial_map_scroll_done = True
            # Kivy can perform a late layout pass after the original bounded
            # startup samples. Bind route redraws directly to mission-button
            # geometry so connectors follow that final layout without waiting
            # for an unrelated Shop purchase to trigger another refresh.
            if not hasattr(self, "slay_edge_geometry_trigger"):
                self.slay_edge_geometry_trigger = Clock.create_trigger(self.draw_slay_edges, 0.08)
            for button in self.mission_buttons:
                try:
                    if not getattr(button, "slay_edge_geometry_bound", False):
                        button.bind(pos=lambda *_args: self.slay_edge_geometry_trigger())
                        button.bind(size=lambda *_args: self.slay_edge_geometry_trigger())
                        button.slay_edge_geometry_bound = True
                except Exception:
                    pass
            Clock.schedule_once(self.draw_slay_edges, 0.10)
            Clock.schedule_once(self.draw_slay_edges, 0.35)
            Clock.schedule_once(self.draw_slay_edges, 0.75)
            Clock.schedule_once(self.draw_slay_edges, 1.50)
            Clock.schedule_once(self.draw_slay_edges, 3.00)
            Clock.schedule_once(self.draw_slay_edges, 5.00)
            Clock.schedule_once(self.draw_slay_edges, 8.00)

        # For some reason the AP HoverBehavior won't send an enter event if a button spawns under the cursor,
        # so manually send an enter event if a button is hovered immediately
        for button in self.mission_buttons:
            if button.hovered:
                button.dispatch("on_enter")
                break

    def mission_text(
        self, ctx: SC2Context, mission_id: int, mission_obj: SC2Mission,
        layout_id: int, is_layout_exit: bool, layout_name: str, campaign_id: int, is_campaign_exit: bool, campaign_name: str,
        available_missions: List[int], available_layouts: Dict[int, List[int]], available_campaigns: List[int],
        unfinished_missions: List[int]
    ) -> Tuple[str, str]:
        COLOR_MISSION_IMPORTANT = "6495ED" # blue
        COLOR_MISSION_UNIMPORTANT = "A0BEF4" # lighter blue
        COLOR_MISSION_CLEARED = "FFFFFF" # white
        COLOR_MISSION_LOCKED = "A9A9A9" # gray
        COLOR_PARENT_LOCKED = "848484" # darker gray
        COLOR_MISSION_FINAL = "FFBC95" # orange
        COLOR_MISSION_FINAL_LOCKED = "D0C0BE" # gray + orange
        COLOR_FINAL_PARENT_LOCKED = "D0C0BE" # gray + orange
        COLOR_FINAL_MISSION_REMINDER = "FF5151" # light red
        COLOR_VICTORY_LOCATION = "FFC156" # gold
        COLOR_TOOLTIP_DONE = "51FF51" # light green
        COLOR_TOOLTIP_NOT_DONE = "FF5151" # light red

        text = mission_obj.mission_name
        tooltip: str = ""
        mission_remaining_locations, plando_locations, remaining_count = self.sort_unfinished_locations(mission_id)
        remaining_goal_missions_locations_by_mission = [
            mission_locations for mission_locations, _, _ in [
                self.sort_unfinished_locations(final_mission_id)
                for final_mission_id in self.ctx.final_mission_ids
            ]
        ]
        remaining_goal_victory_locations = [
            location for mission_locations
            in remaining_goal_missions_locations_by_mission
            for location in mission_locations
            if location[0] == LocationType.VICTORY
        ]
        campaign_locked = campaign_id not in available_campaigns
        layout_locked = layout_id not in available_layouts[campaign_id]

        # Map has uncollected locations
        if mission_id in unfinished_missions:
            if self.any_valuable_locations(mission_remaining_locations):
                text = f"[color={COLOR_MISSION_IMPORTANT}]{text}[/color]"
            else:
                text = f"[color={COLOR_MISSION_UNIMPORTANT}]{text}[/color]"
        elif mission_id in available_missions:
            text = f"[color={COLOR_MISSION_CLEARED}]{text}[/color]"
        # Map requirements not met
        else:
            mission_rule, layout_rule, campaign_rule = ctx.mission_id_to_entry_rules[mission_id]
            mission_has_rule = mission_rule.amount > 0
            layout_has_rule = layout_rule.amount > 0
            extra_reqs = False
            if campaign_locked:
                text = f"[color={COLOR_PARENT_LOCKED}]{text}[/color]"
                tooltip += "To unlock this campaign, "
                shown_rule = campaign_rule
                extra_reqs = layout_has_rule or mission_has_rule
            elif layout_locked:
                text = f"[color={COLOR_PARENT_LOCKED}]{text}[/color]"
                tooltip += "To unlock this questline, "
                shown_rule = layout_rule
                extra_reqs = mission_has_rule
            else:
                text = f"[color={COLOR_MISSION_LOCKED}]{text}[/color]"
                tooltip += "To unlock this mission, "
                shown_rule = mission_rule
            rule_tooltip = shown_rule.tooltip(0, lookup_id_to_mission, COLOR_TOOLTIP_DONE, COLOR_TOOLTIP_NOT_DONE)
            tooltip += rule_tooltip.replace(rule_tooltip[0], rule_tooltip[0].lower(), 1)
            extra_word = "are"
            if shown_rule.shows_single_rule():
                extra_word = "is"
                tooltip += "."
            if extra_reqs:
                tooltip += f"\nThis mission has additional requirements\nthat will be shown once the above {extra_word} met."

        # Mark exit missions
        exit_for: str = ""
        if is_layout_exit:
            exit_for += layout_name if layout_name else "this questline"
        if is_campaign_exit:
            if exit_for:
                exit_for += " and "
            exit_for += campaign_name if campaign_name else "this campaign"
        if exit_for:
            if tooltip:
                tooltip += "\n\n"
            tooltip += f"Required to beat {exit_for}"

        # Mark goal missions
        if mission_id in self.ctx.final_mission_ids:
            if mission_id in available_missions:
                text = f"[color={COLOR_MISSION_FINAL}]{mission_obj.mission_name}[/color]"
            elif campaign_locked or layout_locked:
                text = f"[color={COLOR_FINAL_PARENT_LOCKED}]{mission_obj.mission_name}[/color]"
            else:
                text = f"[color={COLOR_MISSION_FINAL_LOCKED}]{mission_obj.mission_name}[/color]"
            if tooltip and not exit_for:
                tooltip += "\n\n"
            elif exit_for:
                tooltip += "\n"
            if any(location_type == LocationType.VICTORY for (location_type, _, _) in mission_remaining_locations):
                tooltip += f"[color={COLOR_FINAL_MISSION_REMINDER}]Required to beat the world[/color]"
            else:
                if len(remaining_goal_victory_locations) > 0:
                    tooltip += inspect.cleandoc("""
                        This goal mission is already beaten.
                        Beat the remaining goal missions to beat the world.
                        """)
                elif not self.ctx.finished_game:
                    # All goal locations may have been collected. Beat any goal mission to beat the world then.
                    tooltip += inspect.cleandoc("""
                        This is a goal mission.
                        Beat any goal mission to beat the world.
                        """
                    )

        # Populate remaining location list
        if remaining_count > 0:
            if tooltip:
                tooltip += "\n\n"
            tooltip += f"[b][color={COLOR_MISSION_IMPORTANT}]Uncollected locations[/color][/b]"
            last_location_type = LocationType.VICTORY
            victory_printed = False

            if self.ctx.mission_order_scouting != MissionOrderScouting.option_none:
                mission_available =  mission_id in available_missions

                scoutable = self.is_scoutable(mission_remaining_locations, mission_available, layout_locked, campaign_locked)
            else:
                scoutable = False

            for location_type, location_name, _ in mission_remaining_locations:
                if location_type in (LocationType.VICTORY, LocationType.VICTORY_CACHE) and victory_printed:
                    continue
                if location_type != last_location_type:
                    tooltip += f"\n[color={COLOR_MISSION_IMPORTANT}]{self.get_location_type_title(location_type)}:[/color]"
                    last_location_type = location_type
                if location_type == LocationType.VICTORY:
                    victory_count = len([loc for loc in mission_remaining_locations if loc[0] in (LocationType.VICTORY, LocationType.VICTORY_CACHE)])
                    victory_loc = location_name.replace(":", f":[color={COLOR_VICTORY_LOCATION}]")
                    if victory_count > 1:
                        victory_loc += f' ({victory_count})'
                    tooltip += f"\n- {victory_loc}[/color]"
                    victory_printed = True
                else:
                    tooltip += f"\n- {location_name}"
                if scoutable:
                    tooltip += self.handle_scout_display(location_name)
            if len(plando_locations) > 0:
                tooltip += "\n[b]Plando:[/b]\n- "
                tooltip += "\n- ".join(plando_locations)

        tooltip = f"[b]{text}[/b]\n" + tooltip
        # Slay the StarCraft v0.2 adds deterministic mission effects and exact scouted rewards.
        slay_section = slay.mission_tooltip_section(ctx, mission_id, mission_remaining_locations)
        if slay_section:
            tooltip = slay_section
            text = slay.decorate_mission_text(ctx, mission_id, text)

        #If the mission has any hints pointing to a check, add asterisks around the mission name
        if any(tuple(x in self.hints_to_highlight for x in self.ctx.locations_for_mission_id(mission_id))):
            text = "* " + text + " *"

        return text, tooltip
        

    # ----- Slay the StarCraft v0.2 UI -----
    def _slay_update_route_state_overlay(self, button, *_args) -> None:
        status = getattr(button, "slay_route_status", "")
        blue = getattr(button, "slay_available_outline", None)
        if blue is not None:
            inset = dp(5.0)
            blue.rectangle = (
                button.x + inset, button.y + inset,
                max(0, button.width - 2 * inset), max(0, button.height - 2 * inset),
            )
        x1 = getattr(button, "slay_abandoned_x1", None)
        x2 = getattr(button, "slay_abandoned_x2", None)
        check = getattr(button, "slay_completed_check", None)
        # Completed/abandoned markers sit on the left side of the mission box,
        # vertically centered and inset enough that the full stroke remains inside
        # both the outer danger border and the mission button itself.
        inset = dp(11.0)
        icon = min(dp(14.0), max(dp(10.0), button.height * 0.24))
        left = button.x + inset
        right = left + icon
        bottom = button.center_y - (icon * 0.5)
        top = button.center_y + (icon * 0.5)
        if x1 is not None:
            x1.points = [left, bottom, right, top]
        if x2 is not None:
            x2.points = [left, top, right, bottom]
        if check is not None:
            check.points = [
                left, bottom + icon * 0.48,
                left + icon * 0.35, bottom + icon * 0.18,
                right, top - icon * 0.12,
            ]

    def _slay_add_route_state_overlay(self, button, status: str) -> None:
        button.slay_route_status = str(status)
        if status in {"available", "selected"} and getattr(button, "slay_available_outline", None) is None:
            with button.canvas.after:
                # Inset farther than the red danger outline so both remain visible.
                button.slay_available_outline_color = Color(0.35, 0.76, 1.0, 0.95)
                button.slay_available_outline = Line(rectangle=(0, 0, 0, 0), width=1.8)
        elif status == "abandoned" and getattr(button, "slay_abandoned_x1", None) is None:
            with button.canvas.after:
                button.slay_abandoned_x_color = Color(0.95, 0.12, 0.12, 0.90)
                button.slay_abandoned_x1 = Line(points=[0, 0, 0, 0], width=2.0)
                button.slay_abandoned_x2 = Line(points=[0, 0, 0, 0], width=2.0)
        elif status == "completed" and getattr(button, "slay_completed_check", None) is None:
            with button.canvas.after:
                button.slay_completed_check_color = Color(0.20, 0.92, 0.34, 0.95)
                button.slay_completed_check = Line(points=[0, 0, 0, 0, 0, 0], width=2.2)
        self._slay_update_route_state_overlay(button)
        if not getattr(button, "slay_route_overlay_bound", False):
            button.bind(pos=self._slay_update_route_state_overlay, size=self._slay_update_route_state_overlay)
            button.slay_route_overlay_bound = True

    def _slay_update_difficulty_outline(self, button, *_args) -> None:
        line = getattr(button, "slay_difficulty_outline", None)
        if line is None:
            return
        inset = dp(1.5)
        line.rectangle = (
            button.x + inset, button.y + inset,
            max(0, button.width - 2 * inset), max(0, button.height - 2 * inset),
        )

    def _slay_add_difficulty_outline(self, button) -> None:
        if getattr(button, "slay_difficulty_outline", None) is not None:
            return
        with button.canvas.after:
            # A bright-but-not-neon red remains legible against all race button
            # colors and does not replace AP's normal background/status colors.
            button.slay_difficulty_outline_color = Color(0.93, 0.12, 0.12, 1.0)
            button.slay_difficulty_outline = Line(rectangle=(0, 0, 0, 0), width=2.2)
        self._slay_update_difficulty_outline(button)
        button.bind(pos=self._slay_update_difficulty_outline, size=self._slay_update_difficulty_outline)

    def _slay_refresh_header(self) -> None:
        header = getattr(self, "slay_header", None)
        if header is None:
            return
        active = slay.enabled(self.ctx)
        header.height = dp(48) if active else 0
        header.opacity = 1 if active else 0
        credit_label = getattr(self, "slay_credit_label", None)
        inventory_button = getattr(self, "slay_inventory_button", None)
        shop_button = getattr(self, "slay_shop_button", None)
        if inventory_button is not None:
            inventory_button.disabled = not active
        if shop_button is not None:
            shop_button.disabled = not active
        if not active:
            if credit_label is not None:
                credit_label.text = ""
            if shop_button is not None:
                shop_button.text = "SHOP"
            return
        if slay.state_ready(self.ctx):
            if credit_label is not None:
                credit_label.text = f"[b]Credits: {slay.credits(self.ctx)}[/b]"
            if shop_button is not None:
                shop_button.text = "SHOP"
            self._slay_schedule_shop_prewarm()
        else:
            if credit_label is not None:
                credit_label.text = "[b]Credits: loading...[/b]"
            if shop_button is not None:
                shop_button.text = "SHOP"

    def _slay_shop_cache_signature(self):
        """Hashable snapshot of every input used to paint the shop.

        State persistence can replace ctx.slay_state, so this deliberately reads
        the current state object each time rather than retaining a dictionary.
        """
        if not slay.enabled(self.ctx) or not slay.state_ready(self.ctx):
            return None
        state = slay.state(self.ctx)
        received = tuple(sorted(
            (int(getattr(item, "item", 0)), int(getattr(item, "location", 0)), int(getattr(item, "player", 0)))
            for item in getattr(self.ctx, "items_received", ())
        ))
        return (
            slay.victory_count(self.ctx),
            int(state.get("shop_cycle", -1)),
            int(state.get("shop_reroll_nonce", 0)),
            int(state.get("shop_expansion", 0)),
            int(state.get("shop_rerolls_this_cycle", 0)),
            int(state.get("spent", 0)),
            slay.credits(self.ctx),
            tuple(state.get("shop_stock", ())),
            tuple(state.get("shop_sale_items", ())),
            tuple(sorted(state.get("shop_cycle_purchases", {}).items())),
            tuple(sorted(state.get("purchases", {}).items())),
            tuple(state.get("permanent_blessings", ())),
            tuple(state.get("permanent_boons", ())),
            tuple(sorted(state.get("duplicate_replacements", {}).items())),
            received,
        )

    def _slay_prewarm_shop(self, *_args) -> None:
        self.slay_shop_prewarm_event = None
        if not slay.enabled(self.ctx) or not slay.state_ready(self.ctx):
            self.slay_shop_cache_signature = None
            self.slay_shop_cache = None
            return
        # SALE identities are persisted here, before price/render-state lookup.
        # This also avoids the old detached-state bug where UI and wallet could
        # disagree after a state-persisting helper replaced ctx.slay_state.
        sale_items = set(slay.shop_sale_items(self.ctx, preserve=True))
        sections = slay.shop_sections(self.ctx)
        names = [item for _category, entries in sections for item in entries]
        render_states = slay.shop_render_states(self.ctx, names)
        entry_data = {}
        for item_name in names:
            description = slay.shop_entry_description(item_name)
            display_name = slay.shop_entry_display_name(item_name)
            icon_url = slay.shop_entry_icon(item_name)
            entry_data[item_name] = (description, display_name, icon_url)
            if icon_url:
                try:
                    # Start Kivy's remote image fetch while the player is still
                    # looking at the route map; AsyncImage then hits Loader cache.
                    Loader.image(icon_url) if not icon_url.startswith(("https://", "http://")) else None
                except Exception:
                    pass

        # Precompute the *next* deterministic Reroll Shop stock as well. A reroll
        # can then promote this data immediately instead of doing category rolls,
        # descriptions, and remote icon fetches in the button-click handler.
        next_reroll_stock = slay.preview_next_shop_reroll(self.ctx)
        next_reroll_sections = slay.shop_sections(self.ctx, next_reroll_stock) if next_reroll_stock else []
        next_names = [item for _category, entries in next_reroll_sections for item in entries]
        next_reroll_nonce = int(slay.state(self.ctx).get("shop_reroll_nonce", 0)) + 1
        next_reroll_sale_items = set(
            slay.preview_shop_sales(self.ctx, next_reroll_stock, reroll_nonce=next_reroll_nonce)
        ) if next_reroll_stock else set()
        next_reroll_render_states = slay.shop_render_states(
            self.ctx, next_names, sale_items_override=next_reroll_sale_items
        ) if next_names else {}
        next_entry_data = {}
        for item_name in next_names:
            if item_name in entry_data:
                next_entry_data[item_name] = entry_data[item_name]
                continue
            description = slay.shop_entry_description(item_name)
            display_name = slay.shop_entry_display_name(item_name)
            icon_url = slay.shop_entry_icon(item_name)
            next_entry_data[item_name] = (description, display_name, icon_url)
            if icon_url:
                try:
                    Loader.image(icon_url) if not icon_url.startswith(("https://", "http://")) else None
                except Exception:
                    pass

        inventory_rows = slay.inventory_rows(self.ctx)
        for inventory_item in inventory_rows:
            inventory_icon = str(inventory_item.get("icon", "") or "")
            if inventory_icon:
                try:
                    Loader.image(inventory_icon) if not inventory_icon.startswith(("https://", "http://")) else None
                except Exception:
                    pass

        signature = self._slay_shop_cache_signature()
        self.slay_shop_cache_signature = signature
        self.slay_shop_cache = {
            "signature": signature,
            "sale_items": sale_items,
            "sections": sections,
            "render_states": render_states,
            "entry_data": entry_data,
            "next_reroll_stock": list(next_reroll_stock),
            "next_reroll_sections": next_reroll_sections,
            "next_reroll_sale_items": next_reroll_sale_items,
            "next_reroll_render_states": next_reroll_render_states,
            "next_reroll_entry_data": next_entry_data,
            "inventory_rows": inventory_rows,
        }

    def _slay_schedule_shop_prewarm(self, delay=0.08) -> None:
        if not slay.enabled(self.ctx) or not slay.state_ready(self.ctx):
            return
        signature = self._slay_shop_cache_signature()
        cache = getattr(self, "slay_shop_cache", None)
        if cache is not None and self.slay_shop_cache_signature == signature:
            return
        old_event = getattr(self, "slay_shop_prewarm_event", None)
        if old_event is not None:
            try:
                old_event.cancel()
            except Exception:
                pass
        self.slay_shop_prewarm_event = Clock.schedule_once(self._slay_prewarm_shop, delay)

    def _slay_invalidate_shop_cache(self, delay=0.12) -> None:
        self.slay_shop_cache_signature = None
        self.slay_shop_cache = None
        # Do not make the purchase click compete with a full cache rebuild in the
        # same frame. Rewarm shortly after the UI has reacted to the purchase.
        self._slay_schedule_shop_prewarm(delay)

    def _slay_begin_modal(self) -> None:
        if self.slay_modal_open:
            return
        self.slay_modal_open = True
        self.clear_tooltip()
        old_event = getattr(self, "slay_modal_tooltip_event", None)
        if old_event is not None:
            try:
                old_event.cancel()
            except Exception:
                pass
        # HoverBehavior is driven by the global mouse even underneath Popups.
        # Keep clearing any late/scheduled mission tooltip while a Slay modal is
        # open so the map cannot paint hover text through the Shop/Inventory.
        self.slay_modal_tooltip_event = Clock.schedule_interval(
            lambda _dt: self.clear_tooltip(), 0.05
        )
        self.slay_modal_button_state = []
        self.slay_edge_retry_count = 0
        for button in self.mission_buttons:
            try:
                self.slay_modal_button_state.append((button, button.disabled, button.tooltip_text))
                button.tooltip_text = ""
                button.disabled = True
            except Exception:
                pass

    def _slay_end_modal(self, *_args) -> None:
        event = getattr(self, "slay_modal_tooltip_event", None)
        if event is not None:
            try:
                event.cancel()
            except Exception:
                pass
        self.slay_modal_tooltip_event = None
        saved = list(self.slay_modal_button_state)
        self.slay_modal_button_state = []
        self.slay_modal_open = False
        for button, was_disabled, tooltip_text in saved:
            try:
                button.disabled = was_disabled
                button.tooltip_text = tooltip_text
            except Exception:
                pass
        self.clear_tooltip()

    def _slay_shop_dismissed(self, popup: Popup, *_args) -> None:
        # Only one shop Popup may exist at a time. The old buy path dismissed and
        # scheduled a fresh Popup on every click, so rapid purchases/rerolls could
        # queue several windows and make Close appear to require repeated clicks.
        if getattr(self, "slay_shop_popup", None) is popup:
            self.slay_shop_popup = None
        reopen = bool(getattr(self, "slay_shop_reopen_pending", False))
        self.slay_shop_reopen_pending = False
        self._slay_end_modal()
        if reopen:
            Clock.schedule_once(lambda _dt: self.open_slay_shop(preserve_sale=True), 0)

    def _slay_refresh_shop_controls(self, popup: Popup) -> None:
        buttons = getattr(popup, "slay_purchase_buttons", {})
        names = list(buttons.keys())
        if not names:
            return
        render_states = slay.shop_render_states(self.ctx, names)
        balance = slay.credits(self.ctx)
        credit_label = getattr(popup, "slay_credit_label", None)
        if credit_label is not None:
            credit_label.text = f"[b]Credits: {balance}[/b]    Shop stock refreshes after every victory."
        for item_name, button in buttons.items():
            bought, can_buy, price = render_states[item_name]
            if bought and not can_buy:
                button.text = "PURCHASED"
                button.disabled = True
            else:
                button.text = f"Buy Again - {price} cr" if bought else f"Buy - {price} cr"
                button.disabled = (not can_buy) or balance < price

    def _slay_promote_reroll_cache(self, old_cache, new_stock) -> bool:
        if not old_cache:
            return False
        cached_stock = list(old_cache.get("next_reroll_stock", ()))
        if list(new_stock) != cached_stock:
            return False
        sections = old_cache.get("next_reroll_sections", ())
        entry_data = old_cache.get("next_reroll_entry_data", {})
        names = [item for _category, entries in sections for item in entries]
        # Stock/icons are safe to promote, but prices are stateful. The reroll
        # purchase has just incremented shop_rerolls_this_cycle; prewarmed render
        # states were priced before that increment and would therefore lag one
        # step (100 -> 150 -> still 150 until another rebuild). Recompute only
        # the cheap render states against the newly persisted purchase count.
        sale_items = set(slay.shop_sale_items(self.ctx, preserve=True))
        render_states = slay.shop_render_states(self.ctx, names)
        signature = self._slay_shop_cache_signature()
        self.slay_shop_cache_signature = signature
        self.slay_shop_cache = {
            "signature": signature,
            "sale_items": sale_items,
            "sections": sections,
            "render_states": render_states,
            "entry_data": entry_data,
            # The next-next roll can be prepared after this frame; the current
            # reroll opens immediately from the already-warm promoted cache.
            "next_reroll_stock": [],
            "next_reroll_sections": [],
            "next_reroll_sale_items": set(),
            "next_reroll_render_states": {},
            "next_reroll_entry_data": {},
        }
        self._slay_schedule_shop_prewarm(0.15)
        return True

    def _slay_show_purchase_reveal(self, reveal) -> None:
        if not isinstance(reveal, dict):
            return
        rows = list(reveal.get("rows", ()))
        if not rows:
            return
        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        scroll = ScrollView()
        content = GridLayout(cols=1, size_hint_y=None, spacing=dp(7), padding=[dp(4), dp(4), dp(4), dp(4)])
        content.bind(minimum_height=content.setter("height"))
        for entry in rows:
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(78), spacing=dp(8), padding=[dp(4), dp(4), dp(4), dp(4)])
            icon_url = str(entry.get("icon", "") or "")
            if icon_url:
                row.add_widget(AsyncImage(source=icon_url, size_hint_x=None, width=dp(64), allow_stretch=True, keep_ratio=True))
            label_text = f"[b]{entry.get('name', '')}[/b]"
            description = str(entry.get("description", "") or "").strip()
            if description:
                label_text += f"\n[color=AAAAAA]{description}[/color]"
            label = Label(text=label_text, markup=True, halign="left", valign="middle")
            label.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0], None)))
            label.bind(texture_size=lambda widget, size, target=row: setattr(target, "height", max(dp(78), size[1] + dp(18))))
            row.add_widget(label)
            content.add_widget(row)
        scroll.add_widget(content)
        root.add_widget(scroll)
        close = Button(text="Close", size_hint_y=None, height=dp(44))
        reward_popup = Popup(
            title=str(reveal.get("title", "Shop Reward")),
            content=root,
            size_hint=(0.72, min(0.82, 0.34 + 0.13 * len(rows))),
        )
        close.bind(on_release=reward_popup.dismiss)
        root.add_widget(close)
        reward_popup.open()

    def _slay_buy(self, item_name: str, popup: Popup) -> None:
        try:
            self.slay_shop_scroll_y = popup.slay_scroll.scroll_y
        except Exception:
            pass
        structural_purchase = slay.shop_purchase_changes_stock(item_name)
        old_stock = tuple(slay.shop_stock(self.ctx)) if structural_purchase else ()
        old_cache = getattr(self, "slay_shop_cache", None)
        preview = None
        if (
            slay.is_reroll_shop_item(item_name)
            and old_cache is not None
            and self.slay_shop_cache_signature == self._slay_shop_cache_signature()
        ):
            preview = old_cache.get("next_reroll_stock") or None
        success, message = slay.purchase(
            self.ctx, item_name, precomputed_reroll_stock=preview
        )
        logging.getLogger("Starcraft2").info(message)
        if not success:
            return
        reveal = slay.consume_shop_purchase_reveal(self.ctx)
        self.refresh_from_launching = False
        new_stock = tuple(slay.shop_stock(self.ctx)) if structural_purchase else old_stock

        promoted = False
        if preview is not None and slay.is_reroll_shop_item(item_name):
            promoted = self._slay_promote_reroll_cache(old_cache, new_stock)
        if not promoted:
            self._slay_invalidate_shop_cache()

        if not structural_purchase or new_stock == old_stock:
            # Ordinary purchases never tear down/rebuild the whole shop anymore.
            # Updating just the credit label and buy buttons avoids the old lag
            # and eliminates the disorienting scroll-to-top / restore flash.
            self._slay_refresh_shop_controls(popup)
            if reveal:
                Clock.schedule_once(lambda _dt, data=reveal: self._slay_show_purchase_reveal(data), 0)
            return

        # Rerolls, contracts/unlocks, and Shop Expansion genuinely change which
        # rows exist. Rebuild exactly once, after the current Popup has dismissed.
        self.slay_shop_reopen_pending = True
        popup.dismiss()
        if reveal:
            Clock.schedule_once(lambda _dt, data=reveal: self._slay_show_purchase_reveal(data), 0)

    def open_slay_shop(self, *_args, preserve_sale=False) -> None:
        if not slay.enabled(self.ctx):
            logging.getLogger("Starcraft2").info("No Slay the StarCraft run is active.")
            return
        if getattr(self, "slay_shop_popup", None) is not None:
            return
        self._slay_begin_modal()
        root = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        if not slay.state_ready(self.ctx):
            root.add_widget(Label(text="Run state is loading. Try again in a moment."))
            popup = Popup(title="Slay the StarCraft Shop", content=root, size_hint=(0.80, 0.50))
            self.slay_shop_popup = popup
            popup.bind(on_dismiss=lambda pop: self._slay_shop_dismissed(pop))
            popup.open()
            return

        # Resolve/persist the current SALE set before trusting any cache. This is
        # cheap and prevents first-open frames where an old prewarm had stock but
        # not the newly persisted sale identities/prices; reopening used to fix it.
        live_sale_items = set(slay.shop_sale_items(self.ctx, preserve=True))
        # Normally everything below is already computed while the route map was
        # open. Fall back synchronously if state or SALE identity changed.
        signature = self._slay_shop_cache_signature()
        cache = getattr(self, "slay_shop_cache", None)
        if (
            cache is None
            or self.slay_shop_cache_signature != signature
            or set(cache.get("sale_items", ())) != live_sale_items
        ):
            self._slay_prewarm_shop()
            cache = getattr(self, "slay_shop_cache", None)
        if cache is None:
            sale_items = set(slay.shop_sale_items(self.ctx, preserve=True))
            sections = slay.shop_sections(self.ctx)
            names = [item for _category, entries in sections for item in entries]
            render_states = slay.shop_render_states(self.ctx, names)
            entry_data = {
                item: (slay.shop_entry_description(item), slay.shop_entry_display_name(item), slay.shop_entry_icon(item))
                for item in names
            }
        else:
            sale_items = set(cache["sale_items"])
            sections = cache["sections"]
            render_states = cache["render_states"]
            entry_data = cache["entry_data"]

        credit_label = Label(
            text=f"[b]Credits: {slay.credits(self.ctx)}[/b]    Shop stock refreshes after every victory.",
            markup=True, size_hint_y=None, height=dp(38),
        )
        root.add_widget(credit_label)
        scroll = ScrollView()

        # Four persistent columns keep each category together instead of allowing
        # a category to spill horizontally across columns. The three race columns
        # stay on the left; cross-race progression lives in the right column.
        shop_grid = GridLayout(cols=4, size_hint_y=None, spacing=dp(10), padding=[0, dp(4), 0, dp(4)])
        columns = []
        for _index in range(4):
            column = GridLayout(cols=1, size_hint_y=1, spacing=dp(10))
            columns.append(column)
            shop_grid.add_widget(column)

        def _sync_shop_grid_height(*_args) -> None:
            shop_grid.height = max((column.minimum_height for column in columns), default=0)

        for column in columns:
            column.bind(minimum_height=_sync_shop_grid_height)

        section_columns = {
            "Terran Units": 0,
            "Terran Upgrades": 0,
            "Defensive Structures & Detectors": 0,
            "Zerg Units": 1,
            "Zerg Upgrades": 1,
            "General Upgrades": 1,
            "Protoss Units": 2,
            "Protoss Upgrades": 2,
            "Mercenary Contracts": 3,
            "Mercenaries": 3,
            "Kerrigan": 3,
            "Spear of Adun": 3,
            "Boons": 2,
        }
        section_palette = {
            "Terran Units": (0.155, 0.178, 0.198, 1.0),
            "Terran Upgrades": (0.170, 0.191, 0.211, 1.0),
            "Defensive Structures & Detectors": (0.155, 0.190, 0.188, 1.0),
            "Zerg Units": (0.184, 0.158, 0.194, 1.0),
            "Zerg Upgrades": (0.198, 0.170, 0.206, 1.0),
            "General Upgrades": (0.184, 0.184, 0.184, 1.0),
            "Protoss Units": (0.199, 0.190, 0.158, 1.0),
            "Protoss Upgrades": (0.211, 0.201, 0.170, 1.0),
            "Mercenary Contracts": (0.145, 0.175, 0.215, 1.0),
            "Mercenaries": (0.160, 0.190, 0.168, 1.0),
            "Kerrigan": (0.198, 0.164, 0.181, 1.0),
            "Spear of Adun": (0.225, 0.195, 0.120, 1.0),
            "Boons": (0.215, 0.145, 0.150, 1.0),
        }

        popup = Popup(title="Slay the StarCraft Shop", size_hint=(0.98, 0.94))
        self.slay_shop_popup = popup
        popup.slay_purchase_buttons = {}
        popup.slay_credit_label = credit_label
        popup.bind(on_dismiss=lambda pop: self._slay_shop_dismissed(pop))
        if not sections:
            columns[0].add_widget(Label(text="No eligible shop items.", size_hint_y=None, height=dp(48)))

        for category, entries in sections:
            section = GridLayout(
                cols=1, size_hint_y=None, spacing=dp(4),
                padding=[dp(6), dp(5), dp(6), dp(7)],
            )
            section.bind(minimum_height=section.setter("height"))
            shade = section_palette.get(category, (0.18, 0.18, 0.18, 1.0))
            with section.canvas.before:
                section._slay_bg_color = Color(*shade)
                section._slay_bg_rect = Rectangle(pos=section.pos, size=section.size)

            def _sync_section_bg(widget, _value, rect=section._slay_bg_rect) -> None:
                rect.pos = widget.pos
                rect.size = widget.size

            section.bind(pos=_sync_section_bg, size=_sync_section_bg)
            section.add_widget(Label(
                text=f"[b]{category}[/b]", markup=True,
                size_hint_y=None, height=dp(30), halign="left", valign="middle",
            ))

            for item_name in entries:
                description, display_name, icon_url = entry_data[item_name]
                row = BoxLayout(
                    orientation="horizontal", size_hint_y=None, height=dp(62),
                    spacing=dp(6), padding=[dp(2), dp(3), dp(2), dp(3)],
                )
                on_sale = item_name in sale_items
                if on_sale:
                    with row.canvas.before:
                        row._slay_sale_color = Color(0.11, 0.27, 0.15, 0.90)
                        row._slay_sale_rect = Rectangle(pos=row.pos, size=row.size)
                    def _sync_sale_bg(widget, _value, rect=row._slay_sale_rect) -> None:
                        rect.pos = widget.pos
                        rect.size = widget.size
                    row.bind(pos=_sync_sale_bg, size=_sync_sale_bg)

                bought, can_buy, price = render_states[item_name]
                if bought and not can_buy:
                    buy_text = "PURCHASED"
                    buy_disabled = True
                else:
                    buy_text = f"Buy Again - {price} cr" if bought else f"Buy - {price} cr"
                    buy_disabled = (not can_buy) or slay.credits(self.ctx) < price
                purchase_widget = Button(
                    text=buy_text, size_hint_x=None, width=dp(96), disabled=buy_disabled,
                )
                if not buy_disabled:
                    purchase_widget.bind(
                        on_release=lambda _button, name=item_name, pop=popup: self._slay_buy(name, pop)
                    )
                popup.slay_purchase_buttons[item_name] = purchase_widget
                row.add_widget(purchase_widget)

                if icon_url:
                    row.add_widget(AsyncImage(
                        source=icon_url, size_hint_x=None, width=dp(52),
                        allow_stretch=True, keep_ratio=True,
                    ))

                label_text = display_name
                if on_sale:
                    label_text += "  [color=7CFF9B][b]SALE![/b][/color]"
                if description:
                    label_text += f"\n[color=AAAAAA]{description}[/color]"
                item_label = Label(text=label_text, markup=True, halign="left", valign="middle")
                item_label.bind(size=lambda label, size: setattr(label, "text_size", (size[0], None)))
                item_label.bind(
                    texture_size=lambda label, size, target=row: setattr(target, "height", max(dp(62), size[1] + dp(14)))
                )
                row.add_widget(item_label)
                section.add_widget(row)

            columns[section_columns.get(category, 2)].add_widget(section)

        _sync_shop_grid_height()
        scroll.add_widget(shop_grid)
        root.add_widget(scroll)
        close = Button(text="Close", size_hint_y=None, height=dp(44))
        close.bind(on_release=popup.dismiss)
        root.add_widget(close)
        popup.content = root
        popup.slay_scroll = scroll
        saved_scroll_y = getattr(self, "slay_shop_scroll_y", 1.0)
        # Set before opening so the first painted frame is already at the saved
        # location; retain the scheduled assignment for Kivy's late layout pass.
        scroll.scroll_y = saved_scroll_y
        popup.open()
        Clock.schedule_once(lambda _dt, view=scroll, y=saved_scroll_y: setattr(view, "scroll_y", y), 0)

    def open_slay_inventory(self, *_args) -> None:
        if not slay.enabled(self.ctx):
            logging.getLogger("Starcraft2").info("No Slay the StarCraft run is active.")
            return
        self._slay_begin_modal()
        root = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        scroll = ScrollView()

        inventory_grid = GridLayout(cols=4, size_hint_y=None, spacing=dp(10), padding=[0, dp(4), 0, dp(4)])
        columns = []
        for _index in range(4):
            column = GridLayout(cols=1, size_hint_y=1, spacing=dp(10))
            columns.append(column)
            inventory_grid.add_widget(column)

        def _sync_inventory_grid_height(*_args) -> None:
            inventory_grid.height = max((column.minimum_height for column in columns), default=0)

        for column in columns:
            column.bind(minimum_height=_sync_inventory_grid_height)

        # Mirror the shop's stable category layout. Boons intentionally live
        # under Protoss in column three; global progression occupies column four.
        section_columns = {
            "Terran Units": 0,
            "Terran Upgrades": 0,
            "Defensive Structures & Detectors": 0,
            "Zerg Units": 1,
            "Zerg Upgrades": 1,
            "General Upgrades": 1,
            "Protoss Units": 2,
            "Protoss Upgrades": 2,
            "Boons": 2,
            "Blessings": 2,
            "Mutations": 2,
            "Mercenary Contracts": 3,
            "Mercenaries": 3,
            "Kerrigan": 3,
            "Spear of Adun": 3,
        }
        section_palette = {
            "Terran Units": (0.155, 0.178, 0.198, 1.0),
            "Terran Upgrades": (0.170, 0.191, 0.211, 1.0),
            "Defensive Structures & Detectors": (0.155, 0.190, 0.188, 1.0),
            "Zerg Units": (0.184, 0.158, 0.194, 1.0),
            "Zerg Upgrades": (0.198, 0.170, 0.206, 1.0),
            "General Upgrades": (0.184, 0.184, 0.184, 1.0),
            "Protoss Units": (0.199, 0.190, 0.158, 1.0),
            "Protoss Upgrades": (0.211, 0.201, 0.170, 1.0),
            "Boons": (0.215, 0.145, 0.150, 1.0),
            "Blessings": (0.180, 0.155, 0.205, 1.0),
            "Mutations": (0.205, 0.150, 0.160, 1.0),
            "Mercenary Contracts": (0.145, 0.175, 0.215, 1.0),
            "Mercenaries": (0.160, 0.190, 0.168, 1.0),
            "Kerrigan": (0.198, 0.164, 0.181, 1.0),
            "Spear of Adun": (0.225, 0.195, 0.120, 1.0),
        }
        section_order = tuple(section_columns)

        rows = []
        if slay.state_ready(self.ctx):
            signature = self._slay_shop_cache_signature()
            cache = getattr(self, "slay_shop_cache", None)
            if cache is not None and cache.get("signature") == signature:
                rows = list(cache.get("inventory_rows", ()))
            else:
                rows = slay.inventory_rows(self.ctx)
        if not slay.state_ready(self.ctx):
            columns[0].add_widget(Label(text="Run state is loading. Try again in a moment.", size_hint_y=None, height=dp(48)))
        elif not rows:
            columns[0].add_widget(Label(text="No items received or purchased yet.", size_hint_y=None, height=dp(48)))
        else:
            by_section = {name: [] for name in section_order}
            for item in rows:
                section_name = item.get("section", "General Upgrades")
                by_section.setdefault(section_name, []).append(item)

            for section_name in section_order:
                entries = by_section.get(section_name, [])
                if not entries:
                    continue
                section = GridLayout(
                    cols=1, size_hint_y=None, spacing=dp(4),
                    padding=[dp(6), dp(5), dp(6), dp(7)],
                )
                section.bind(minimum_height=section.setter("height"))
                shade = section_palette.get(section_name, (0.18, 0.18, 0.18, 1.0))
                with section.canvas.before:
                    section._slay_bg_color = Color(*shade)
                    section._slay_bg_rect = Rectangle(pos=section.pos, size=section.size)

                def _sync_inventory_section_bg(widget, _value, rect=section._slay_bg_rect) -> None:
                    rect.pos = widget.pos
                    rect.size = widget.size

                section.bind(pos=_sync_inventory_section_bg, size=_sync_inventory_section_bg)
                section.add_widget(Label(
                    text=f"[b]{section_name}[/b]", markup=True,
                    size_hint_y=None, height=dp(30), halign="left", valign="middle",
                ))

                for item in entries:
                    sources = []
                    if item["ap_count"]:
                        sources.append(f"AP {item['ap_count']}")
                    if item["shop_count"]:
                        sources.append(f"Shop {item['shop_count']}")
                    source_text = ", ".join(sources) or "Owned"
                    count_text = f"x{item['total']}"

                    row = BoxLayout(
                        orientation="horizontal", size_hint_y=None, height=dp(62),
                        spacing=dp(6), padding=[dp(2), dp(3), dp(2), dp(3)],
                    )
                    badge = Label(
                        text=f"[b]{count_text}[/b]\n[color=AAAAAA]{source_text}[/color]", markup=True,
                        size_hint_x=None, width=dp(104), halign="center", valign="middle",
                    )
                    badge.bind(size=lambda label, size: setattr(label, "text_size", size))
                    row.add_widget(badge)

                    icon_url = str(item.get("icon", "") or "")
                    if icon_url:
                        row.add_widget(AsyncImage(
                            source=icon_url, size_hint_x=None, width=dp(52),
                            allow_stretch=True, keep_ratio=True,
                        ))

                    label_text = str(item["name"])
                    description = str(item.get("description", "") or "").strip()
                    if description:
                        label_text += f"\n[color=AAAAAA]{description}[/color]"
                    item_label = Label(text=label_text, markup=True, halign="left", valign="middle")
                    item_label.bind(size=lambda label, size: setattr(label, "text_size", (size[0], None)))
                    item_label.bind(
                        texture_size=lambda label, size, target=row: setattr(target, "height", max(dp(62), size[1] + dp(14)))
                    )
                    row.add_widget(item_label)
                    section.add_widget(row)

                columns[section_columns.get(section_name, 1)].add_widget(section)

        _sync_inventory_grid_height()
        scroll.add_widget(inventory_grid)
        root.add_widget(scroll)
        close = Button(text="Close", size_hint_y=None, height=dp(44))
        popup = Popup(title="Slay the StarCraft Inventory", content=root, size_hint=(0.98, 0.94))
        popup.bind(on_dismiss=self._slay_end_modal)
        close.bind(on_release=popup.dismiss)
        root.add_widget(close)
        popup.open()

    def draw_slay_edges(self, *_args) -> None:
        if self.campaign_panel is None:
            return
        if self.slay_edge_group is not None:
            try:
                self.campaign_panel.canvas.after.remove(self.slay_edge_group)
            except Exception:
                pass
            self.slay_edge_group = None
        if not slay.enabled(self.ctx) or not self.mission_buttons:
            return

        by_id = {int(button.mission_id): button for button in self.mission_buttons}

        def panel_point(button, x, y):
            # x/y are BUTTON-PARENT coordinates (button.x/center_x/top/etc).
            # Kivy documents initial=True as parent -> window, which avoids the
            # previous mixture of local/relative transforms and all fixed scale
            # correction factors.
            wx, wy = button.to_window(x, y, initial=True)
            return self.campaign_panel.to_widget(wx, wy, relative=True)

        def button_rect(button):
            cx, cy = panel_point(button, button.center_x, button.center_y)
            lx, _ = panel_point(button, button.x, button.center_y)
            rx, _ = panel_point(button, button.right, button.center_y)
            _, by = panel_point(button, button.center_x, button.y)
            _, ty = panel_point(button, button.center_x, button.top)
            return (cx, cy, abs(rx - lx) / 2.0, abs(ty - by) / 2.0)

        # Smooth branch/merge geometry without changing the generated graph.
        # Once the first fully stable map has been drawn, its normalized mission
        # centers are persisted in slay_state.json and reused verbatim on later
        # tab rebuilds/mission returns. This prevents Kivy layout timing from
        # nudging the display-only merge smoothing after a run has started.
        saved_route_layout = {}
        try:
            panel_width = max(1.0, float(self.campaign_panel.width))
            saved_route_layout = slay.route_layout_x_fractions(self.ctx)
            if saved_route_layout and panel_width > dp(100):
                for mid, button in by_id.items():
                    fraction = saved_route_layout.get(mid)
                    if fraction is None:
                        continue
                    current_cx = button_rect(button)[0]
                    target_cx = float(fraction) * panel_width
                    delta = target_cx - current_cx
                    if abs(delta) > 0.05:
                        button.x += delta
                    # A saved layout is an absolute target, not another smoothing
                    # offset. Keep these attributes neutral for compatibility with
                    # buttons created before the layout was first persisted.
                    button.slay_route_x_offset = 0.0
                    button.slay_route_last_shifted_x = float(button.x)
            else:
                route_x = slay.route_horizontal_positions(self.ctx)
                samples = []
                sample_rows = []
                for mid, button in by_id.items():
                    data = slay.node(self.ctx, mid) or {}
                    lane = float(data.get("lane", 0))
                    current_cx = button_rect(button)[0]
                    previous_offset = float(getattr(button, "slay_route_x_offset", 0.0))
                    last_shifted_x = getattr(button, "slay_route_last_shifted_x", None)
                    # GridLayout may reset a child's x on a later resize/layout pass.
                    # If that happened, treat the current geometry as nominal instead
                    # of subtracting an offset that is no longer physically applied.
                    offset_is_applied = (
                        last_shifted_x is not None
                        and abs(float(button.x) - float(last_shifted_x)) <= 0.5
                    )
                    effective_offset = previous_offset if offset_is_applied else 0.0
                    nominal_cx = current_cx - effective_offset
                    samples.append((lane, nominal_cx))
                    sample_rows.append((mid, button, lane, effective_offset))

                unique_lanes = {lane for lane, _cx in samples}
                if len(unique_lanes) >= 2:
                    count = float(len(samples))
                    mean_lane = sum(lane for lane, _cx in samples) / count
                    mean_cx = sum(cx for _lane, cx in samples) / count
                    denominator = sum((lane - mean_lane) * (lane - mean_lane) for lane, _cx in samples)
                    if denominator > 0.0001:
                        lane_step = sum((lane - mean_lane) * (cx - mean_cx) for lane, cx in samples) / denominator
                        if abs(lane_step) > dp(8):
                            for mid, button, lane, effective_offset in sample_rows:
                                desired_offset = lane_step * (float(route_x.get(mid, lane)) - lane)
                                delta = desired_offset - effective_offset
                                if abs(delta) > 0.05:
                                    button.x += delta
                                button.slay_route_x_offset = desired_offset
                                button.slay_route_last_shifted_x = float(button.x)
        except Exception:
            # Position smoothing is cosmetic; never let it prevent the map from
            # rendering if an upstream Kivy geometry detail changes.
            pass

        # Do not draw against Kivy's transient startup layout. Require two
        # consecutive geometry samples to agree before painting connectors.
        try:
            rects = {mid: button_rect(button) for mid, button in by_id.items()}
            geometry = tuple(
                (mid,) + tuple(round(v, 1) for v in rects[mid])
                for mid in sorted(rects)
            )
            xs = [r[0] for r in rects.values()]
            widths = [max(1.0, r[2] * 2.0) for r in rects.values()]
            collapsed = (
                len(xs) >= 3
                and (max(xs) - min(xs)) < max(widths) * 1.5
            )

            if collapsed:
                self.slay_edge_last_geometry = geometry
                self.slay_edge_stable_passes = 0
                if self.slay_edge_retry_count < 24:
                    self.slay_edge_retry_count += 1
                    Clock.schedule_once(self.draw_slay_edges, 0.20)
                return

            if self.slay_edge_last_geometry != geometry:
                self.slay_edge_last_geometry = geometry
                self.slay_edge_stable_passes = 0
                if self.slay_edge_retry_count < 24:
                    self.slay_edge_retry_count += 1
                    Clock.schedule_once(self.draw_slay_edges, 0.15)
                return

            self.slay_edge_stable_passes += 1
            if self.slay_edge_stable_passes < 2:
                Clock.schedule_once(self.draw_slay_edges, 0.15)
                return
            self.slay_edge_retry_count = 0

            # Freeze the first stable display geometry. Save only after the same
            # full map geometry has survived the existing stability checks so a
            # transient startup layout can never become the permanent route map.
            if not saved_route_layout:
                panel_width = max(1.0, float(self.campaign_panel.width))
                if panel_width > dp(100):
                    remembered = slay.remember_route_layout_x_fractions(
                        self.ctx,
                        {mid: float(rects[mid][0]) / panel_width for mid in rects},
                    )
                    if remembered:
                        saved_route_layout = remembered
        except Exception:
            return

        group = InstructionGroup()
        lines = 0
        traversed_edges = slay.traversed_edge_pairs(self.ctx)

        for source_id, dest_id in slay.edge_pairs(self.ctx):
            source = by_id.get(source_id)
            dest = by_id.get(dest_id)
            if source is None or dest is None:
                continue
            try:
                scx, scy, shw, shh = rects[source_id]
                dcx, dcy, dhw, dhh = rects[dest_id]

                vx = dcx - scx
                vy = dcy - scy
                length = (vx * vx + vy * vy) ** 0.5
                if length < 2.0:
                    continue

                # Intersect the center-to-center ray with each mission button's
                # rectangle. This means connectors dynamically begin/end on the
                # side of each button that actually faces the other mission,
                # including diagonal edges.
                avx = abs(vx)
                avy = abs(vy)
                source_t = min(
                    shw / avx if avx > 0.001 else 999999.0,
                    shh / avy if avy > 0.001 else 999999.0,
                )
                dest_t = min(
                    dhw / avx if avx > 0.001 else 999999.0,
                    dhh / avy if avy > 0.001 else 999999.0,
                )

                sx = scx + vx * source_t
                sy = scy + vy * source_t
                dx = dcx - vx * dest_t
                dy = dcy - vy * dest_t

                line_vx = dx - sx
                line_vy = dy - sy
                line_len = (line_vx * line_vx + line_vy * line_vy) ** 0.5
                if line_len < 2.0:
                    continue
                ux = line_vx / line_len
                uy = line_vy / line_len

                # Chosen route history is green; untraveled possible connections
                # retain the normal cyan/blue graph color.
                if (int(source_id), int(dest_id)) in traversed_edges:
                    group.add(Color(0.20, 0.92, 0.34, 1.00))
                else:
                    group.add(Color(0.30, 0.88, 1.00, 1.00))
                group.add(Line(points=[sx, sy, dx, dy], width=1.8))

                # Arrow head is aligned to the connector's real angle instead of
                # always pointing vertically.
                arrow_len = dp(10)
                arrow_half = dp(6)
                bx = dx - ux * arrow_len
                by = dy - uy * arrow_len
                px = -uy
                py = ux
                left_x = bx + px * arrow_half
                left_y = by + py * arrow_half
                right_x = bx - px * arrow_half
                right_y = by - py * arrow_half
                group.add(Line(
                    points=[left_x, left_y, dx, dy, right_x, right_y],
                    width=1.8,
                ))
                lines += 1
            except Exception:
                continue

        if lines:
            self.campaign_panel.canvas.after.add(group)
            self.slay_edge_group = group
        else:
            logging.getLogger("Starcraft2").warning(
                "Slay graph found no drawable route connectors; a later redraw will retry."
            )
    # ----- end Slay the StarCraft v0.2 UI -----

    def mission_callback(self, button: MissionButton) -> None:
        # Slay the StarCraft v0.2 modal click-through guard.
        if getattr(self, "slay_modal_open", False):
            return
        if button.last_touch.button == 'right':
            self.open_mission_menu(button)
            return
        if not self.launching:
            mission_id: int = button.mission_id
            if self.ctx.play_mission(mission_id):
                self.launching = mission_id
                Clock.schedule_once(self.finish_launching, 10)

    def open_mission_menu(self, button: MissionButton) -> None:
        # Will be assigned later, used to close menu in callbacks
        menu = None
        mission_id = button.mission_id

        def copy_mission_name():
            Clipboard.copy(lookup_id_to_mission[mission_id].mission_name)
            menu.dismiss()

        menu_items = [
            {
                "text": "Copy Mission Name",
                "on_release": copy_mission_name,
            }
        ]
        width_override = None

        hinted_item_ids = Counter()
        hints = self.ctx.stored_data.get(f"_read_hints_{self.ctx.team}_{self.ctx.slot}")
        if hints:
            for hint in hints:
                if hint['receiving_player'] == self.ctx.slot and not hint['found']:
                    hinted_item_ids[hint['item']] += 1

        if not self.ctx.is_mission_completed(mission_id) and not is_mission_available(self.ctx, mission_id):
            # Uncompleted and inaccessible missions can have items hinted if they're needed
            # The inaccessible restriction is to ensure users don't waste hints on missions that they can already access
            items_needed = self.resolve_items_needed(mission_id)
            received_items = compute_received_items(self.ctx)
            for item_id, amount in items_needed.items():
                # If we have already received or hinted enough of this item, skip it
                if received_items[item_id] + hinted_item_ids[item_id] >= amount:
                    continue
                if width_override is None:
                    width_override = dp(500)
                item_name = self.ctx.item_names.lookup_in_game(item_id)
                label_text = f"Hint Required Item: {item_name}"

                def hint_and_close():
                    self.ctx.command_processor(self.ctx)(f"!hint {item_name}")
                    menu.dismiss()

                menu_items.append({
                    "text": label_text,
                    "on_release": hint_and_close,
                })

        menu = MDDropdownMenu(
            caller=button,
            items=menu_items,
            **({"width": width_override} if width_override else {}),
        )
        menu.open()

    def resolve_items_needed(self, mission_id: int) -> Counter[int]:
        def resolve_rule_to_items(rule: RuleData) -> Counter[int]:
            if isinstance(rule, SubRuleRuleData):
                all_items = Counter()
                for sub_rule in rule.sub_rules:
                    # Take max of each item across all sub-rules
                    all_items |= resolve_rule_to_items(sub_rule)
                return all_items
            elif isinstance(rule, ItemRuleData):
                return Counter(rule.item_ids)
            else:
                return Counter()

        rules = self.ctx.mission_id_to_entry_rules[mission_id]
        # Take max value of each item across all rules using '|'
        return (resolve_rule_to_items(rules.mission_rule) |
                resolve_rule_to_items(rules.layout_rule) |
                resolve_rule_to_items(rules.campaign_rule))

    def finish_launching(self, dt):
        self.launching = False
    
    def sort_unfinished_locations(self, mission_id: int) -> Tuple[List[Tuple[LocationType, str, int]], List[str], int]:
        locations: List[Tuple[LocationType, str, int]] = []
        location_name_to_index: Dict[str, int] = {}
        for loc in self.ctx.locations_for_mission_id(mission_id):
            if loc in self.ctx.missing_locations:
                location_name = self.ctx.location_names.lookup_in_game(loc)
                location_name_to_index[location_name] = len(locations)
                locations.append((
                    lookup_location_id_to_type[loc],
                    location_name,
                    loc,
                ))
        count = len(locations)

        plando_locations = []
        elements_to_remove: Set[Tuple[LocationType, str, int]] = set()
        for plando_loc_name in self.ctx.plando_locations:
            if plando_loc_name in location_name_to_index:
                elements_to_remove.add(locations[location_name_to_index[plando_loc_name]])
                plando_locations.append(plando_loc_name)
        for element in elements_to_remove:
            locations.remove(element)

        return sorted(locations), plando_locations, count

    def any_valuable_locations(self, locations: List[Tuple[LocationType, str, int]]) -> bool:
        for location_type, _, location_id in locations:
            if (self.ctx.location_inclusions[location_type] == LocationInclusion.option_enabled
                and all(
                    self.ctx.location_inclusions_by_flag[flag] == LocationInclusion.option_enabled
                    for flag in lookup_location_id_to_flags[location_id].values()
                )
            ):
                return True
        return False

    def get_location_type_title(self, location_type: LocationType) -> str:
        title = location_type.name.title().replace("_", " ")
        if self.ctx.location_inclusions[location_type] == LocationInclusion.option_disabled:
            title += " (Nothing)"
        elif self.ctx.location_inclusions[location_type] == LocationInclusion.option_filler:
            title += " (Filler)"
        else:
            title += ""
        return title
    
    def is_scoutable(self, remaining_locations, mission_available: bool, layout_locked: bool, campaign_locked: bool) -> bool:
        if self.ctx.mission_order_scouting == MissionOrderScouting.option_all:
            return True
        elif self.ctx.mission_order_scouting == MissionOrderScouting.option_campaign and not campaign_locked:
            return True
        elif self.ctx.mission_order_scouting == MissionOrderScouting.option_layout and not layout_locked:
            return True
        elif self.ctx.mission_order_scouting == MissionOrderScouting.option_available and mission_available:
            return True
        elif self.ctx.mission_order_scouting == MissionOrderScouting.option_completed and len([loc for loc in remaining_locations if loc[0] in (LocationType.VICTORY, LocationType.VICTORY_CACHE)]) == 0:
            # Assuming that when a mission is completed, all victory location are removed 
            return True
        else:
            return False

    def handle_scout_display(self, location_name: str) -> str:
        if self.ctx.mission_item_classification is None:
            return ""
        # Only one information is provided for the victory locations of a mission
        if " Cache (" in location_name:
            location_name = location_name.split(" Cache")[0]
        item_classification_key = self.ctx.mission_item_classification[location_name]
        if ((ItemClassification.progression & item_classification_key)
            and (ItemClassification.useful & item_classification_key)
        ):
            # Uncommon, but some games do this to show off that an item is super-important
            # This can also happen on a victory display if the cache holds both progression and useful
            return " [color=AF99EF](Useful+Progression)[/color]"
        if ItemClassification.progression & item_classification_key:
            return " [color=AF99EF](Progression)[/color]"
        if ItemClassification.useful & item_classification_key:
            return " [color=6D8BE8](Useful)[/color]"
        if SC2World.settings.show_traps and ItemClassification.trap & item_classification_key:
            return " [color=FA8072](Trap)[/color]"
        return " [color=00EEEE](Filler)[/color]"


def start_gui(context: SC2Context):
    context.ui = SC2Manager(context)
    context.ui_task = asyncio.create_task(context.ui.async_run(), name="UI")
    import pkgutil
    data = pkgutil.get_data(SC2World.__module__, "starcraft2.kv").decode()
    Builder.load_string(data)

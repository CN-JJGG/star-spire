import { describe, expect, it } from "vitest";
import type { ChoicesFrame, Frame } from "../../protocol/frames";
import { routeFrame, type ViewState } from "../frameRoutes";
import { applyPanels, INITIAL_PANELS, isCards, panelBox, TOOLBAR_HEIGHT, closePanels } from "../panels";
import { INITIAL_STATUS, nextBattleLock, statusText } from "../status";
import { dockActive } from "../dock";

let seq = 0;
const route = (running = false): Frame => ({ event: "route", seq: ++seq, running } as unknown as Frame);
const choices = (over: Partial<ChoicesFrame> = {}): Frame =>
  ({ event: "choices", seq: ++seq, mission: 3, title: "t", options: [], ...over } as unknown as Frame);
const launch = (accepted: boolean): Frame => ({ event: "launch", seq: ++seq, accepted } as unknown as Frame);
const onRoute: ViewState = { screen: "route", overlay: null };

describe("routeFrame / route", () => {
  it("switches to the route screen and closes the sibling panels", () => {
    const parked: ViewState = { screen: "home", overlay: "market" };
    expect(routeFrame(route(), parked)).toEqual({ screen: "route", overlay: null, effectsVisible: false });
    expect(applyPanels({ ...INITIAL_PANELS, market: true, bag: true, room: true }, route())).toEqual(INITIAL_PANELS);
  });

  it("running only affects the battle lock and the status bar", () => {
    expect(routeFrame(route(true), onRoute)).toEqual(routeFrame(route(false), onRoute));
    expect(nextBattleLock(route(true), false)).toBe(true);
    expect(statusText(route(false), INITIAL_STATUS)).toBe("");
    expect(statusText(route(true), INITIAL_STATUS)).toBe("关卡启动中或进行中");
  });
});

describe("routeFrame / choices", () => {
  it("layout=cards is the reward-card room", () => {
    const frame = choices({ layout: "cards", command: "reward" });
    expect(isCards(frame as ChoicesFrame)).toBe(true);
    expect(routeFrame(frame, onRoute)).toEqual({ screen: "story", overlay: "room", effectsVisible: false });
    const panels = applyPanels({ ...INITIAL_PANELS, market: true }, frame);
    expect(panels.room).toBe(true);
    expect(panels.main).toBe(false); // :143 —— 奖励卡收起 Route
    expect(panels.market).toBe(false);
  });

  it("list layout is the options room", () => {
    const frame = choices({ layout: "list" });
    expect(isCards(frame as ChoicesFrame)).toBe(false);
    expect(routeFrame(frame, onRoute)).toEqual({ screen: "story", overlay: "room", effectsVisible: false });
    expect(applyPanels(INITIAL_PANELS, frame).room).toBe(true);
  });

  it("a scene (gift/event/outcome) goes to the story encounter instead of the room", () => {
    const frame = choices({ scene: "gift" });
    expect(routeFrame(frame, onRoute)).toEqual({ screen: "story", overlay: "story", effectsVisible: true });
    const panels = applyPanels(INITIAL_PANELS, frame);
    expect(panels.story).toBe(true);
    expect(panels.room).toBe(false);
  });
});

describe("routeFrame / launch", () => {
  it("accepted=false does not change the screen", () => {
    expect(routeFrame(launch(false), onRoute)).toEqual({ screen: "route", overlay: null, effectsVisible: false });
    expect(routeFrame(launch(false), { screen: "story", overlay: "room" })).toEqual({
      screen: "story",
      overlay: "room",
      effectsVisible: false,
    });
    expect(nextBattleLock(launch(false), true)).toBe(false);
    expect(statusText(launch(false), INITIAL_STATUS)).toBeNull();
  });

  it("accepted=true locks the battle but still does not change the screen", () => {
    expect(routeFrame(launch(true), onRoute).screen).toBe("route");
    expect(nextBattleLock(launch(true), false)).toBe(true);
  });
});

describe("panels", () => {
  it("shop / inventory / facility / mengsk follow the Show*() closing order", () => {
    const shop = applyPanels(INITIAL_PANELS, { event: "shop", seq: ++seq } as unknown as Frame);
    expect(shop).toMatchObject({ market: true, facility: false, bag: false });
    const bag = applyPanels(shop, { event: "inventory", seq: ++seq } as unknown as Frame);
    expect(bag).toMatchObject({ market: false, bag: true });
    const fiscal = applyPanels(bag, { event: "mengsk_fiscal", seq: ++seq } as unknown as Frame);
    expect(fiscal).toMatchObject({ facility: true, bag: false, market: false });
    expect(routeFrame({ event: "mengsk_policy", seq: ++seq } as unknown as Frame, onRoute).overlay).toBe("facility");
  });

  it("briefing stacks over the main view; session end closes everything", () => {
    const brief = applyPanels({ ...INITIAL_PANELS, market: true }, { event: "briefing", seq: ++seq } as unknown as Frame);
    expect(brief.briefing).toBe(true);
    expect(brief.market).toBe(true);
    expect(closePanels()).toEqual(INITIAL_PANELS);
  });

  it("panels yield the 54px toolbar (xaml: Margin 0,54,0,0)", () => {
    expect(panelBox("market").top).toBe(TOOLBAR_HEIGHT);
    expect(panelBox("room").top).toBe(TOOLBAR_HEIGHT);
    expect(panelBox("briefing").top).toBe(0);
  });
});

describe("dock", () => {
  it("every screen that keeps Route alive keeps the RaceDock (xaml:466)", () => {
    expect(dockActive("shop")).toBe("shop");
    expect(dockActive("inventory")).toBe("inventory");
    expect(dockActive("facility")).toBe("facility");
    expect(dockActive("mengsk")).toBe("fiscal");
    expect(dockActive("story")).toBe("map");
    expect(dockActive("home")).toBeNull();
    expect(dockActive("setup")).toBeNull();
  });
});

describe("status", () => {
  it("connection / generation phases win over frames", () => {
    expect(statusText(route(), { ...INITIAL_STATUS, phase: "connecting" })).toBe("正在连接本局群岛服务器…");
    expect(statusText(route(), { ...INITIAL_STATUS, phase: "generating" })).toBe("群岛正在生成种子与服务器文件…");
  });

  it("notice / unknown frames leave the status alone", () => {
    expect(statusText({ event: "notice", seq: ++seq } as unknown as Frame, INITIAL_STATUS)).toBeNull();
    expect(statusText({ event: "closed", seq: ++seq } as unknown as Frame, INITIAL_STATUS)).toBeNull();
  });

  it("battle lock survives unrelated frames", () => {
    expect(nextBattleLock({ event: "notice", seq: ++seq } as unknown as Frame, true)).toBe(true);
  });
});

import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { deck } from "../../audio";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { frames, latestOf, useFrames } from "../../session/store";
import {
  AssetImage,
  CommandSkin,
  DefaultAction,
  FactionButton,
  PanelFrame,
  Tile,
  overlay,
  pub,
} from "../../ui";
import { openDeveloperShop } from "./developer";
import { fitTechWidth } from "./fit";
import { ItemIcon, ItemTip, rankColor, rankName } from "./parts";
import type { ShopOption, ShopRow } from "./types";

/** Market.cs:94-101 —— 指挥官 → 皮肤前缀。 */
const FACTION: Record<string, string> = {
  dehaka: "primal",
  kerrigan: "swarm",
  stukov: "infested",
  mengsk: "dominion",
  artanis: "protoss",
};
const factionPrefix = (id: string) => FACTION[id] ?? "terran";
/** Market.cs:206 / :254 —— 按钮皮肤前缀：primal 没有 btn 贴图，退回 terran。 */
const buttonPrefix = (prefix: string) => (prefix === "primal" ? "terran" : prefix);

/** Market.cs:259 —— 军需官显示名。 */
const OFFICER: Record<string, string> = {
  raynor: "雷诺",
  kerrigan: "凯瑞甘",
  artanis: "阿塔尼斯",
  mengsk: "蒙斯克",
  stukov: "斯托科夫",
  dehaka: "德哈卡",
};

/** Market.cs:138-142 —— ShopBust 的裁切比例（原图 1024 宽）。 */
const BUST: Record<string, [number, number, number, number]> = {
  raynor: [0.1, 0.0, 0.91, 0.53],
  kerrigan: [0.32, 0.15, 0.85, 0.62],
  artanis: [0.16, 0.0, 0.8, 0.58],
  mengsk: [0.31, 0.12, 0.7, 0.58],
  stukov: [0.21, 0.05, 0.72, 0.56],
};

type FactionActionProps = {
  prefix: string;
  disabled?: boolean;
  style?: CSSProperties;
  onClick?: () => void;
  children: ReactNode;
};

/**
 * 商店里的 FactionButton。ui 的 FactionButton 只有 up/over 两层皮肤、没有 disabled 图，
 * 而 ActionButton 会给每个禁用钮打 data-disabled —— base.css 于是把所有层压成 0，按钮只剩文字。
 * 这里按 Facility.cs:62-64 的写法（禁用仍是 up 图 + 整块 Opacity .45）在商店内补上这一态。
 */
function FactionAction({ prefix, disabled, style, onClick, children }: FactionActionProps) {
  return (
    <FactionButton
      skin={prefix + "-btn-up"}
      disabled={disabled}
      style={disabled ? { ...style, opacity: 0.45, cursor: "default" } : style}
      onClick={onClick}
    >
      {children}
    </FactionButton>
  );
}

/** BridgeWindow.xaml:198-203 —— 底栏四钮：Height 38 · Margin 0,0,0,6（末项 0），满宽。 */
const ACTIONS: CSSProperties = { width: "100%", height: "38px", minHeight: "38px", marginBottom: "6px", padding: 0, fontSize: "13.5px" };
const LAST_ACTION: CSSProperties = { ...ACTIONS, marginBottom: 0 };
/** OptionsDialog.cs:14-17 —— ActionButton：Height 34 · Padding 12,3 · Margin 3 · 默认按钮皮肤。 */
const DIALOG_ACTION: CSSProperties = { height: "34px", minHeight: "34px", padding: "3px 12px", margin: "3px", fontSize: "13.5px" };

const useStyles = makeStyles({
  /** BridgeWindow.xaml:171 —— Market：Margin 0,54,0,0 · Background #061019 */
  screen: { background: "#061019" },
  loading: { display: "grid", placeItems: "center", height: "calc(100% - 51px)" },
  /**
   * BridgeWindow.xaml:171 / :466-470 —— 内容盒上让 54 顶栏、下让 51 RaceDock（RaceDock 由 shell 叠在
   * 同一块区域上，这里只把高度留出来，等价基线 Market 是 Route 的兄弟面板）。
   */
  grid: { display: "grid", gridTemplateColumns: "264px minmax(0, 1fr)", height: "calc(100% - 51px)" },

  /* ── 左栏：军需官 ── */
  /** BridgeWindow.xaml:174 —— Grid Margin 12,10,6,12 */
  left: { position: "relative", display: "flex", flexDirection: "column", margin: "10px 6px 12px 12px", minHeight: 0, overflow: "hidden" },
  /** BridgeWindow.xaml:176 —— DockPanel Margin 12 */
  leftDock: { position: "relative", display: "flex", flexDirection: "column", flex: 1, minHeight: 0, margin: "12px" },
  /** BridgeWindow.xaml:177 —— 立绘框 215 高 · Margin 0,0,0,10 · Border #496F8A 1 · CornerRadius 4 · Background #091520 */
  portrait: {
    position: "relative",
    height: "215px",
    marginBottom: "10px",
    flexShrink: 0,
    overflow: "hidden",
    border: "1px solid #496f8a",
    borderRadius: "4px",
    background: "#091520",
    backgroundRepeat: "no-repeat",
  },
  /** BridgeWindow.xaml:180 —— 底部 74 高渐变：Transparent → #EE07121C 于 .9 */
  portraitShade: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    height: "74px",
    background: "linear-gradient(to bottom, transparent 0, #ee07121c 90%)",
  },
  /** BridgeWindow.xaml:181 —— StackPanel Margin 10,0,10,8 */
  officer: { position: "absolute", left: "10px", right: "10px", bottom: "8px" },
  /** BridgeWindow.xaml:182 —— 「军需官」12 #98C0D6 */
  officerLabel: { display: "block", fontSize: "12px", color: "#98c0d6" },
  /** BridgeWindow.xaml:183 —— 名字 20 Bold #F6FBFF */
  officerName: { display: "block", fontSize: "20px", fontWeight: 700, color: "#f6fbff" },
  /** BridgeWindow.xaml:188 —— Margin 0,0,0,12 · Padding 12,8 · CornerRadius 4 · Background #B00A1926 · Border #758F6A */
  wallet: {
    display: "flex",
    alignItems: "center",
    marginBottom: "12px",
    padding: "8px 12px",
    flexShrink: 0,
    border: "1px solid #758f6a",
    borderRadius: "4px",
    background: "#b00a1926",
  },
  /** BridgeWindow.xaml:190 —— 矿图标 22×22 · Margin 0,0,9,0 */
  walletIcon: { marginRight: "9px" },
  /** BridgeWindow.xaml:192 —— 「可用军费」12 #A8C7D9 */
  walletLabel: { display: "block", fontSize: "12px", color: "#a8c7d9" },
  /** BridgeWindow.xaml:193 —— 余额 17 Bold #F7D88E（Market.cs:247 余额为负时 #FF8E82） */
  walletValue: { display: "block", fontSize: "17px", fontWeight: 700 },
  /** BridgeWindow.xaml:198-203 —— 底栏 StackPanel 贴底（没有上边距，中间靠空 Grid 占位） */
  actions: { marginTop: "auto", display: "flex", flexDirection: "column", alignItems: "stretch" },

  /* ── 右栏：三段货架 ── */
  /** BridgeWindow.xaml:209 —— Grid Margin 4,10,12,12 */
  right: { position: "relative", display: "flex", flexDirection: "column", margin: "10px 12px 12px 4px", minHeight: 0 },
  /** BridgeWindow.xaml:211 —— TechShelf Margin 10 · 纵向滚动、横向禁用 */
  shelf: { position: "relative", flex: 1, minHeight: 0, margin: "10px", overflowY: "auto", overflowX: "hidden" },
  /** BridgeWindow.xaml:212 —— StackPanel Margin 6,2,6,6 */
  stack: { margin: "2px 6px 6px" },
  /** BridgeWindow.xaml:213 —— 科技标题 17 Bold #AEE0F8 Margin 4,2,0,6 */
  heading: { margin: "2px 0 6px 4px", fontSize: "17px", fontWeight: 700, color: "#aee0f8" },
  /** BridgeWindow.xaml:219 —— 遗物标题 16 Bold #E9CB85 */
  headingRelic: { fontSize: "16px", color: "#e9cb85" },
  /** BridgeWindow.xaml:223 —— 消耗品标题 16 Bold #A7D5E9 */
  headingSupply: { fontSize: "16px", color: "#a7d5e9" },
  /** BridgeWindow.xaml:214 —— WrapPanel Margin 0,0,0,14 */
  /* 同一排卡片等高（WPF 的 UniformGrid / 行内 ItemContainer 量到行高最高者）；卡里的按钮于是能沾满卡宽 */
  cards: { display: "flex", flexWrap: "wrap", alignContent: "flex-start", alignItems: "stretch", marginBottom: "14px" },
  /** BridgeWindow.xaml:216-226 —— 两列 1* / 1.45*，左列 Margin 0,0,12,0 */
  lower: { display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.45fr)" },
  lowerLeft: { marginRight: "12px", minWidth: 0 },
  /** Market.cs:305 —— 「本轮暂无商品」13 LightSlateGray */
  empty: { fontSize: "13px", color: "lightslategray", margin: "2px 3px" },

  /* ── 商品卡 ── */
  /** Market.cs:196 —— Width 230/186/142 · Height 284/248/156 · Margin 0,0,8,8 · ClipToBounds */
  card: {
    position: "relative",
    display: "flex",
    flexDirection: "column",
    flexShrink: 0,
    margin: "0 8px 8px 0",
    overflow: "hidden",
  },
  /** Market.cs:200 —— 顶部品质条 Height 3 · Margin 4,3,4,0 · CornerRadius 1 */
  bar: { position: "absolute", top: "3px", left: "4px", right: "4px", height: "3px", borderRadius: "1px" },
  /** Market.cs:203 —— DockPanel Margin 10,12,10,10 */
  cardBody: { position: "absolute", inset: 0, display: "flex", flexDirection: "column", padding: "12px 10px 10px" },
  /** Market.cs:213 —— 卡头 Dock.Top */
  head: { display: "flex", flexDirection: "column", alignItems: "center", flexShrink: 0 },
  /** Market.cs:213 —— 非科技卡标题区 VerticalAlignment Center */
  headCenter: { display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", flex: 1, minHeight: 0 },
  /** Market.cs:77 CardText —— Margin 3,2,3,2 · Wrap */
  cardTitle: { display: "block", margin: "2px 3px", textAlign: "center", fontWeight: 600, color: "aliceblue" },
  /** Market.cs:228-233 —— 科技卡的说明区（DockPanel 最后一个子项，占满剩余高度） */
  desc: {
    flex: "1 1 auto",
    minHeight: 0,
    overflowY: "auto",
    overflowX: "hidden",
    scrollbarWidth: "none",
    "::-webkit-scrollbar": { display: "none" },
  },
  descContents: { display: "flex", flexDirection: "column" },
  /** Market.cs:220 —— 品质行 11.5 居中 */
  rankLine: { display: "block", margin: "2px 3px", fontSize: "11.5px", textAlign: "center" },
  /** Market.cs:227 —— 科技说明 12.8 LightSteelBlue */
  techDesc: { display: "block", margin: "2px 3px", fontSize: "12.8px", color: "lightsteelblue" },
  /** Market.cs:223-225 —— 器官逐行 12.8 LightSteelBlue · LineHeight 18 · Margin 3 */
  organLine: { display: "block", margin: "3px", fontSize: "12.8px", lineHeight: "18px", color: "lightsteelblue" },
  /** Market.cs:204-211 —— 购买 / 锁定钮 Dock.Bottom：贴底、卡片整宽、Padding 4,0 */
  cardActions: { display: "flex", flexDirection: "column", flexShrink: 0 },
  /** Market.cs:208 —— 已锁定科技的金框 Border Brush Gold 2 · CornerRadius 4 */
  lockFrame: {
    position: "absolute",
    inset: 0,
    border: "2px solid gold",
    borderRadius: "4px",
    pointerEvents: "none",
  },

  /* ── 移除 / 丢弃选择框 ── */
  /** Market.cs:172 —— OverlayPanel 内容 Margin 18 */
  dialog: { display: "flex", flexDirection: "column", margin: "18px", flex: 1, minHeight: 0 },
  dialogHint: { fontSize: "15px", color: "lightsteelblue" },       // Market.cs:173
  /** Market.cs:174 —— 选择器 Margin 0,12,0,18 · MinHeight 34 */
  picker: { display: "flex", flexDirection: "column", gap: "2px", margin: "12px 0 18px", minHeight: "34px", flex: "1 1 auto", overflowY: "auto" },
});

/** Market.cs:134-146 —— ShopBust：按 id 裁原图（1024 宽）再 UniformToFill 到 215 高，X 居中 / Y 靠上。 */
function Portrait({ commander, alt, children }: { commander: string; alt: string; children?: React.ReactNode }) {
  const s = useStyles();
  const ref = useRef<HTMLDivElement>(null);
  const [source, setSource] = useState<{ w: number; h: number } | null>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });

  useEffect(() => {
    setSource(null);
    const image = new Image();
    // Market.cs:136 —— 文件不存在时整块为空（只剩外框底色），不画占位图。
    image.onload = () => setSource({ w: image.naturalWidth, h: image.naturalHeight });
    image.src = pub(`assets/commanders/${commander}.png`);
  }, [commander]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setBox({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const style: CSSProperties = {};
  if (source && box.w > 0 && box.h > 0) {
    const [left, top, right, bottom] = BUST[commander] ?? [0, 0, 1, 0.64];
    const cropW = (right - left) * source.w;
    const cropH = (bottom - top) * source.h;
    const scale = Math.max(box.w / cropW, box.h / cropH);   // Stretch=UniformToFill（xaml:179）
    style.backgroundImage = `url("${pub(`assets/commanders/${commander}.png`)}")`;
    style.backgroundSize = `${source.w * scale}px ${source.h * scale}px`;
    style.backgroundPosition = `${box.w / 2 - (left * source.w + cropW / 2) * scale}px ${-top * source.h * scale}px`;
  }
  return (
    <div ref={ref} className={s.portrait} style={style} role="img" aria-label={alt}>
      {children}
    </div>
  );
}

/**
 * Market.cs:190-236 —— 一张商品卡。卡本身不是按钮（WPF 版是 Grid + 悬停换肤），
 * 动作只在「购买 / 锁定」两个钮上。
 */
function MarketCard({
  row,
  faction,
  buttons,
  techWidth,
  running,
  credits,
  floor,
  onCommand,
}: {
  row: ShopRow;
  faction: string;
  buttons: string;
  techWidth: number;
  running: boolean;
  credits: number;
  floor: number;
  onCommand: (action: "buy" | "lock_tech", token: string) => void;
}) {
  const s = useStyles();
  const organ = row.category === "organ";
  // Market.cs:191 —— tech 只是「有没有说明区」；锁定钮只有 technology 才有（:207 / shop.py:102）。
  const tech = row.category === "technology" || organ;
  const lockable = row.category === "technology";
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  const quality = row.quality;
  const canAfford = credits - row.price >= floor; // Market.cs:282
  const buyLabel =
    (!row.eligible ? "不可购买" : !canAfford ? (floor < 0 ? "超出透支线" : "军费不足") : "购买") + "\u3000" + row.price;
  const holdLabel = row.locked ? "取消锁定" : row.lockUsed ? "已保留一次" : "锁定科技"; // Market.cs:287
  const width = organ ? 230 : tech ? 186 : 142;   // Market.cs:196
  const height = organ ? 284 : tech ? 248 : 156;
  return (
    <ItemTip name={row.name} detail={row.description} quality={quality}>
      <div
        className={s.card}
        style={{ width: tech ? techWidth : width, height }}
        onMouseEnter={() => {
          setHover(true);
          deck.click("Hover");   // Market.cs:201
        }}
        onMouseLeave={() => setHover(false)}
        onFocus={() => setFocus(true)}
        onBlur={() => setFocus(false)}
      >
        <CommandSkin state={faction + "-card" + (hover || focus ? "-hover" : "")} />
        <span className={s.bar} style={{ background: rankColor(quality) }} />
        <div className={s.cardBody}>
          <div className={tech ? s.head : s.headCenter}>
            <ItemIcon icon={row.icon} quality={quality} size={tech ? 50 : 34} />
            <span className={s.cardTitle} style={{ fontSize: tech ? "14px" : "13px" }}>{row.name}</span>
          </div>
          {tech && (
            <div className={s.desc}>
              <div className={s.descContents}>
                <span className={s.rankLine} style={{ color: rankColor(quality) }}>
                  {rankName(quality) + "\u3000\u00b7\u3000" + row.group}
                </span>
                {organ ? (
                  row.description
                    .split("\n")
                    .filter((line) => line.trim().length > 0)
                    .map((line, i) => (
                      <span key={i} className={s.organLine}>{line.trim()}</span>
                    ))
                ) : (
                  <span className={s.techDesc}>{row.description}</span>
                )}
              </div>
            </div>
          )}
          <div className={s.cardActions}>
            {lockable && (
              <FactionAction
                prefix={buttons}
                style={{ width: "100%", minHeight: "26px", marginTop: "4px", padding: "0 4px", fontSize: "13.5px" }}
                disabled={running || !row.canLock}
                onClick={() => onCommand("lock_tech", row.token)}
              >
                {holdLabel}
              </FactionAction>
            )}
            <FactionAction
              prefix={buttons}
              style={{
                width: "100%",
                minHeight: tech ? "30px" : "27px",
                marginTop: "3px",
                padding: "0 4px",
                fontSize: "13.5px",
              }}
              disabled={running || !row.eligible || !canAfford}
              onClick={() => onCommand("buy", row.token)}
            >
              {buyLabel}
            </FactionAction>
          </div>
        </div>
        {row.locked && <span className={s.lockFrame} />}
      </div>
    </ItemTip>
  );
}

/**
 * Market.cs:166-187 —— 移除单位 / 丢弃物品的选择浮窗。
 * 源码用 ComboBox，控件层没有下拉框，改用 Tile 列表（同一套「选中一格」语义）。
 */
function ServicePicker({
  title,
  hint,
  options,
  onConfirm,
  onBack,
}: {
  title: string;
  hint: string;
  options: ShopOption[];
  onConfirm: (token: string) => void;
  onBack: () => void;
}) {
  const s = useStyles();
  const [selected, setSelected] = useState<string | null>(null);
  return (
    <div className={s.dialog}>
      <span className={s.dialogHint}>{hint}</span>
      <div className={s.picker}>
        {options.map((option) => (
          <Tile key={option.token} selected={selected === option.token} onClick={() => setSelected(option.token)}>
            {option.name}
          </Tile>
        ))}
      </div>
      {/* Market.cs:178-185 —— ActionButton（默认按钮皮肤），整宽、高 34 */}
      <DefaultAction
        style={DIALOG_ACTION}
        disabled={!selected}
        onClick={() => selected && onConfirm(selected)}
      >
        {title}
      </DefaultAction>
      <DefaultAction style={DIALOG_ACTION} onClick={onBack}>返回</DefaultAction>
    </div>
  );
}

/** Market.cs:238-310 —— 商店屏。 */
export default function ShopScreen() {
  const s = useStyles();
  const session = useSession();
  const state = useFrames();
  const shop = latestOf(state, "shop");
  const route = latestOf(state, "route");
  const requestedAfter = useRef<number | null>(null);
  const freshQuote = requestedAfter.current !== null && shop && shop.seq > requestedAfter.current;
  const frame = session.status === "fixtures" || freshQuote ? shop : null;
  // callback ref：货架节点在帧到达后才挂上，空依赖的 useEffect 永远看不到它。
  const [shelf, setShelf] = useState<HTMLDivElement | null>(null);
  const pending = useRef(false);          // Market.cs:154 marketPending
  const developerOpen = useRef(false);
  const [techWidth, setTechWidth] = useState(186);

  // 每次进入只请求一份新报价。旧帧的价格和令牌可能已失效。
  useEffect(() => {
    if (!state.connected || session.status === "fixtures" || requestedAfter.current !== null) return;
    requestedAfter.current = latestOf(frames.getSnapshot(), "shop")?.seq ?? -1;
    session.send({ action: "shop" });
  }, [session, state.connected]);

  // Market.cs:240 —— 收到新帧就放开 pending
  useEffect(() => {
    pending.current = false;
  }, [frame?.seq]);

  // Market.cs:308 / :312 / :313-319 —— FitTechCards：货架挂上（帧到达）后先算一次，再跟 SizeChanged 走。
  useEffect(() => {
    if (!shelf) return;
    const fit = () => {
      // Market.cs:314 —— 宽度 <=0 直接不算；Market.cs:315 用的 ActualWidth 含纵向滚动条，等价 offsetWidth
      const available = shelf.offsetWidth;
      if (available <= 0) return;
      setTechWidth(fitTechWidth(available));
    };
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(shelf);
    return () => observer.disconnect();
  }, [shelf]);

  // Market.cs:157-163 —— 一次只放一个动作出去；token 由后端给，前端不造。
  const command = (action: "buy" | "lock_tech" | "reroll_shop" | "shop_service", token: string | undefined) => {
    if (pending.current || !token) return;
    if (action === "buy") deck.click("Reward");   // Market.cs:159
    pending.current = true;
    session.send({ action, token } as Action);
  };

  const openService = (kind: "remove" | "discard") => {
    if (!frame) return;
    const remove = kind === "remove";
    const options = remove ? frame.removeOptions : frame.discardOptions;
    if (options.length === 0) return;
    const title = remove ? "移除单位" : "丢弃物品";
    overlay.push({
      title,
      width: 470,   // Market.cs:171
      height: 480,
      render: (handle) => (
        <ServicePicker
          title={title}
          hint={remove ? "本次移除花费 " + frame.removePrice + " 军费，下次增加 100 军费。" : "选择要免费丢弃的一件物品。"}
          options={options}
          onConfirm={(token) => {
            command("shop_service", token);
            handle.close();
          }}
          onBack={handle.close}
        />
      ),
    });
  };

  if (!frame) {
    return (
      <div data-screen="shop">
        <PanelFrame className={s.screen}>
          <div className={s.loading} role="status">正在读取商店商品…</div>
        </PanelFrame>
      </div>
    );
  }

  const running = frame.running;                 // session.py:588 含 battle_committed
  const wallet = frame.credits;
  // shop.py:128-130 —— 两个键与 canRefresh 在同一个 return dict 里，价格由后端定（非远征时后端自己给 250）
  const floor = frame.creditFloor;
  const refreshPrice = frame.refreshPrice;
  const removeCost = frame.removePrice;
  const faction = factionPrefix(frame.commander);
  const buttons = buttonPrefix(faction);   // Market.cs:206 / :254
  // DeveloperMarket.cs:67 —— 开发者商店的卡片皮肤按 dockRace 取：protoss / swarm / terran。
  const race = route?.race === "protoss" ? "protoss" : route?.race === "zerg" ? "swarm" : "terran";
  const officer = OFFICER[frame.commander] ?? "";
  const dehaka = frame.commander === "dehaka";   // Market.cs:255-257

  const rows = frame.rows;
  const tech = rows.filter((r) => r.category === "technology" || r.category === "organ");
  const relics = rows.filter((r) => r.category === "relic" || r.category === "primal");
  const supplies = rows.filter((r) => !["technology", "organ", "relic", "primal"].includes(r.category));

  const removeOptions = frame.removeOptions;
  const discardOptions = frame.discardOptions;
  const canRemove = !running && wallet - removeCost >= floor && removeOptions.length > 0; // Market.cs:268
  const canDiscard = !running && discardOptions.length > 0;                              // Market.cs:269
  const canRefresh = !running && Boolean(frame.canRefresh);                              // Market.cs:263

  // Market.cs:276 —— 卡片按整条 Offer（类别 + id）区分，不只用 itemId。
  const card = (row: ShopRow) => (
    <MarketCard
      key={row.category + ":" + row.itemId}
      row={row}
      faction={faction}
      buttons={buttons}
      techWidth={techWidth}
      running={running}
      credits={wallet}
      floor={floor}
      onCommand={command}
    />
  );

  return (
    <div data-screen="shop">
      <PanelFrame className={s.screen}>
        <div className={s.grid}>
          {/* 左栏：军需官 */}
          <div className={s.left}>
            <CommandSkin state={faction + "-panel"} />
            <div className={s.leftDock}>
              <Portrait commander={frame.commander} alt={officer}>
                <span className={s.portraitShade} />
                <div className={s.officer}>
                  {/* BridgeWindow.xaml:182 —— 普通 TextBlock（不是 Caption：XAML 的 Caption 样式带 0,6,0,6 外边距） */}
                <span className={s.officerLabel}>军需官</span>
                  <span className={s.officerName}>{officer}</span>
                </div>
              </Portrait>

              <div className={s.wallet}>
                <AssetImage className={s.walletIcon} path="theme/Blizzard/Factions/icon_minerals.png" width={22} height={22} fit="contain" />
                <div>
                  {/* BridgeWindow.xaml:192 —— 同上，普通 TextBlock */}
                  <span className={s.walletLabel}>可用军费</span>
                  <span className={s.walletValue} style={{ color: wallet < 0 ? "#ff8e82" : "#f7d88e" }}>
                    {floor < 0 ? wallet + " 军费（底线 " + floor + "）" : wallet + " 军费"}
                  </span>
                </div>
              </div>

              <div className={s.actions}>
                <FactionAction
                  prefix={buttons}
                  style={ACTIONS}
                  disabled={!canRefresh}
                  onClick={() => command("reroll_shop", frame.refreshToken)}
                >
                  {"刷新\u3000" + refreshPrice + " 军费"}
                </FactionAction>
                <FactionAction prefix={buttons} style={ACTIONS} disabled={!canRemove} onClick={() => openService("remove")}>
                  {"移除单位\u3000" + removeCost + " 军费"}
                </FactionAction>
                {frame.developerShop && (
                  <FactionAction
                    prefix={buttons}
                    style={ACTIONS}
                    disabled={running}
                    onClick={() => {
                      if (developerOpen.current) return;   // DeveloperMarket.cs:19
                      developerOpen.current = true;
                      openDeveloperShop(race, () => {
                        developerOpen.current = false;
                      });
                    }}
                  >
                    全商品商店
                  </FactionAction>
                )}
                <FactionAction prefix={buttons} style={LAST_ACTION} disabled={!canDiscard} onClick={() => openService("discard")}>
                  丢弃物品
                </FactionAction>
              </div>
            </div>
          </div>

          {/* 右栏：三段货架 */}
          <div className={s.right}>
            <CommandSkin state={faction + "-panel"} />
            <div className={s.shelf} ref={setShelf}>
              <div className={s.stack}>
                <div className={s.heading}>{dehaka ? "器官" : "科技"}</div>
                <div className={s.cards}>{tech.length ? tech.map(card) : <span className={s.empty}>本轮暂无商品</span>}</div>

                <div className={s.lower}>
                  <div className={s.lowerLeft}>
                    <div className={s.heading + " " + s.headingRelic}>{dehaka ? "原始单位" : "遗物"}</div>
                    <div className={s.cards}>{relics.length ? relics.map(card) : <span className={s.empty}>本轮暂无商品</span>}</div>
                  </div>
                  <div>
                    <div className={s.heading + " " + s.headingSupply}>{dehaka ? "基因" : "消耗品"}</div>
                    <div className={s.cards}>{supplies.length ? supplies.map(card) : <span className={s.empty}>本轮暂无商品</span>}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </PanelFrame>
    </div>
  );
}

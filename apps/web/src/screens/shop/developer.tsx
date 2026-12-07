import { Dropdown, Input, Option, makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { deck } from "../../audio";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { useLatest } from "../../session/store";
import { DefaultAction, SkinBox, overlay } from "../../ui";
import { ItemIcon, rankColor } from "./parts";
import type { DeveloperFrame } from "./types";

/** DeveloperMarket.cs:24 —— 分组下拉的七个选项。 */
const GROUPS = ["全部", "科技", "单位与建筑", "遗物", "消耗品", "效果", "组合"];

/**
 * DeveloperMarket.cs:15 / :45 —— developerSerial 是**窗口**字段，关窗时 ++。
 * 这里放在模块级：序号跨窗口单调，上一窗口的旧帧永远对不上新窗口的 request（审计 a14 M6）。
 */
let serial = 0;

/** OptionsDialog.cs:14-17 —— ActionButton：Height 34 · Padding 12,3 · Margin 3 · 不设 Style。 */
const BUTTON: CSSProperties = { height: "34px", minHeight: "34px", padding: "3px 12px", margin: "3px", fontSize: "13.5px" };

const useStyles = makeStyles({
  /**
   * DeveloperMarket.cs:22 —— layout DockPanel Margin 18，内容贴在 17px 的 DockPanel 内边距、居中标题之下。
   * height 100% 会把 18 的上下边距再撑出去一节，浮窗被撑高、底部裁掉；让 Dock.Bottom 的底栏贴底才是基线行为。
   */
  root: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0, margin: "18px" },
  /** DeveloperMarket.cs:23 —— filters Margin 0,0,0,10 */
  filters: { display: "flex", alignItems: "center", marginBottom: "10px", flexShrink: 0 },
  /** DeveloperMarket.cs:27 —— 「搜索」Margin 0,0,8,0 */
  searchLabel: { fontSize: "13.5px", whiteSpace: "nowrap", marginRight: "8px" },
  /** DeveloperMarket.cs:28 —— TextBox MinHeight 30 · Margin 0,0,12,0（DockPanel 最后一个子项，吃掉剩余宽度） */
  search: { flex: 1, marginRight: "12px", minWidth: 0 },
  /** DeveloperMarket.cs:24-25 —— ComboBox Width 120 · Dock.Right；Fluent 的根节点套了一层，宽度得落在按钮上 */
  // Griffel 的 width 会顺带写 min-width，而 Fluent 的 Dropdown 自带 min-width: 250 —— 必须显式压掉
  group: { width: "120px", minWidth: 0, flexShrink: 0, "& > button": { width: "100%" } },
  /** DeveloperMarket.cs:40 —— 行列表纵向滚动 */
  rows: { flex: 1, minHeight: 0, overflowY: "auto" },
  /** DeveloperMarket.cs:31 —— footer Margin 0,8,0,0 */
  footer: { display: "flex", alignItems: "center", marginTop: "8px", flexShrink: 0 },
  /** DeveloperMarket.cs:37 / :63 —— 计数 13 LightSteelBlue（CardText Margin 3,2） */
  count: { fontSize: "13px", color: "lightsteelblue", margin: "2px 3px" },
  spacer: { flex: 1 },
  /** DeveloperMarket.cs:82 —— 外层 Grid Margin 0,2,0,4 */
  row: { position: "relative", display: "flex", alignItems: "center", margin: "2px 0 4px" },
  /** DeveloperMarket.cs:70 —— 行内 DockPanel Margin 8,6,8,6 */
  rowBody: { position: "relative", display: "flex", alignItems: "center", flex: 1, minWidth: 0, margin: "6px 8px" },
  /** DeveloperMarket.cs:78 —— 文字块 Margin 10,0,10,0，占满图标与购买钮之间的剩余宽度 */
  rowText: { display: "flex", flexDirection: "column", flex: 1, minWidth: 0, margin: "0 10px" },
  /** DeveloperMarket.cs:79 —— 名字 15 品质色（CardText Margin 3,2） */
  rowName: { fontSize: "15px", margin: "2px 3px" },
  /** DeveloperMarket.cs:80 —— 说明 12.5 LightSteelBlue（CardText Margin 3,2） */
  rowDesc: { fontSize: "12.5px", color: "lightsteelblue", whiteSpace: "pre-wrap", margin: "2px 3px" },
  /** DeveloperMarket.cs:74 —— 购买钮 MinWidth 96 · Dock.Right（Width=Auto，按内容走） */
  buy: { minWidth: "96px", width: "auto", flexShrink: 0 },
  /** DeveloperMarket.cs:66 —— 「没有匹配的商品」15 LightSteelBlue */
  empty: { fontSize: "15px", color: "lightsteelblue", margin: "2px 3px" },
});

/**
 * DeveloperMarket.cs:17-47 —— 全商品商店浮窗（820×690）。
 * 打开 / 关闭都走浮窗栈；关闭时补发一次 shop（:45），让商店回到最新快照。
 */
export function openDeveloperShop(skinPrefix: string, onClosed?: () => void) {
  overlay.push({
    title: "全商品商店",   // DeveloperMarket.cs:20
    width: 820,
    height: 690,
    render: (handle) => <DeveloperShop handle={handle} skinPrefix={skinPrefix} onClosed={onClosed} />,
  });
}

function DeveloperShop({
  handle,
  skinPrefix,
  onClosed,
}: {
  handle: { close(): void };
  skinPrefix: string;
  onClosed?: () => void;
}) {
  const s = useStyles();
  const session = useSession();
  const latest = useLatest("developer_shop");
  const [page, setPage] = useState<DeveloperFrame | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState(GROUPS[0]);
  const [busy, setBusy] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const closed = useRef(false);
  const search = useRef<HTMLInputElement>(null);
  const debounce = useRef<number | undefined>(undefined);
  const spec = useRef({ query: "", group: GROUPS[0] });

  /** DeveloperMarket.cs:49-56 —— 拉一页；带 token 时是 developer_buy。 */
  const fetchPage = (target: number, token?: string) => {
    if (closed.current) return;
    const request = ++serial;
    setBusy(true);
    session.send({
      action: token ? "developer_buy" : "developer_shop",
      request,
      query: spec.current.query,
      group: spec.current.group,
      page: Math.max(0, target),
      ...(token ? { token } : {}),
    } as unknown as Action);
  };
  const fetchRef = useRef(fetchPage);
  fetchRef.current = fetchPage;

  // DeveloperMarket.cs:46 —— 打开即拉第 0 页，并把焦点放进搜索框。
  useEffect(() => {
    closed.current = false;
    fetchRef.current(0);
    search.current?.focus();
    // DeveloperMarket.cs:45 —— 关闭时通知商店刷新。
    return () => {
      closed.current = true;
      window.clearTimeout(debounce.current);
      session.send({ action: "shop" } as Action);
      onClosed?.();
    };
    // 只在挂载 / 卸载时执行
  }, []);

  // DeveloperMarket.cs:58-64 —— 只认最近一次请求的回包（窗口已关时一律丢弃）。
  useEffect(() => {
    if (closed.current || !latest || latest.request !== serial) return;
    setPage(latest);
    setLoaded(true);
    setBusy(false);
  }, [latest]);

  // DeveloperMarket.cs:41-43 —— 搜索输入 220ms 防抖。
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    window.clearTimeout(debounce.current);
    debounce.current = window.setTimeout(() => fetchRef.current(0), 220);
    return () => window.clearTimeout(debounce.current);
  }, [query]);

  /** DeveloperMarket.cs:44 —— 换组先停表，再立刻回第 0 页。 */
  const pickGroup = (name: string) => {
    window.clearTimeout(debounce.current);
    spec.current.group = name;
    setGroup(name);
    fetchPage(0);
  };

  const current = page?.page ?? 0;
  const pages = page?.pages ?? 1;
  const total = page?.total ?? 0;
  const rows = page?.rows ?? [];

  return (
    <div className={s.root}>
      <div className={s.filters}>
        <span className={s.searchLabel}>搜索</span>
        {/* BridgeWindow.xaml:44 —— 单行 TextBox：Background #080F19 · Foreground #E6F5FF ·
            BorderBrush #406279 · Padding 9,6 · CaretBrush White · 13.5 */}
        <Input
          ref={search}
          // BridgeWindow.xaml:44 —— 默认 TextBox 的 Padding 9,6；Fluent 的 input 默认 0 左距，补上 9
          className={s.search}
          aria-label="搜索"
          value={query}
          onChange={(_, data) => {
            spec.current.query = data.value;
            setQuery(data.value);
          }}
          style={{ minHeight: "30px", background: "#080f19", borderColor: "#406279" }}
          input={{ style: { padding: "0 9px", fontSize: "13.5px", color: "#e6f5ff", caretColor: "#ffffff" } }}
        />
        {/* DeveloperMarket.cs:24-25 —— Width 120 的分组下拉，Dock.Right */}
        <Dropdown
          className={s.group}
          aria-label="分组"
          value={group}
          selectedOptions={[group]}
          onOptionSelect={(_, data) => pickGroup(data.optionValue ?? GROUPS[0])}
          style={{ minHeight: "30px" }}
        >
          {GROUPS.map((name) => (
            <Option key={name} value={name}>
              {name}
            </Option>
          ))}
        </Dropdown>
      </div>

      {/* DeveloperMarket.cs:52 —— 在途时整块行容器禁用（含悬停） */}
      <div className={s.rows} style={{ pointerEvents: busy ? "none" : undefined }}>
        {loaded && total === 0 ? (   // DeveloperMarket.cs:65-66 —— 拿到回包才判空
          <span className={s.empty}>没有匹配的商品</span>
        ) : (
          rows.map((row) => (
            <div
              key={row.token}
              className={s.row}
              onMouseEnter={() => setHovered(row.token)}
              onMouseLeave={() => setHovered((value) => (value === row.token ? null : value))}
            >
              <SkinBox state={skinPrefix + "-card" + (hovered === row.token ? "-hover" : "")} stretch style={{ position: "absolute", inset: 0 }} />
              <div className={s.rowBody}>
                <ItemIcon icon={row.icon} quality={row.quality} size={40} />
                <div className={s.rowText}>
                  <span className={s.rowName} style={{ color: rankColor(row.quality) }}>{row.name}</span>
                  <span className={s.rowDesc}>{row.description}</span>
                </div>
                <DefaultAction
                  className={s.buy}
                  style={BUTTON}
                  disabled={!row.eligible || busy}
                  onClick={() => {
                    deck.click("Reward");   // DeveloperMarket.cs:73
                    fetchPage(current, row.token);
                  }}
                >
                  {row.eligible ? "购买\u3000" + row.price : "不可购买"}
                </DefaultAction>
              </div>
            </div>
          ))
        )}
      </div>

      <div className={s.footer}>
        <DefaultAction style={BUTTON} disabled={busy || current <= 0} onClick={() => fetchPage(current - 1)}>
          上一页
        </DefaultAction>
        <DefaultAction style={BUTTON} disabled={busy || current + 1 >= pages} onClick={() => fetchPage(current + 1)}>
          下一页
        </DefaultAction>
        <span className={s.count}>{"  " + (current + 1) + " / " + pages + " 页\u3000共 " + total + " 件"}</span>
        <span className={s.spacer} />
        <DefaultAction style={BUTTON} onClick={handle.close}>返回</DefaultAction>
      </div>
    </div>
  );
}

import { highlightDescription } from "../../ui/textHighlights";
import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState } from "react";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { useLatest } from "../../session/store";
import { overlay } from "../../ui/overlay";
import { Button, Card, CommanderScope, EmptyState, ItemIcon, rankColor } from "../../ui/commander";
import { FilterInput, FilterSelect } from "./controls";
import type { DeveloperFrame } from "./types";

/** DeveloperMarket.cs:24 —— 分组下拉的七个选项。 */
const GROUPS = ["全部", "科技", "单位与建筑", "遗物", "消耗品", "效果", "组合"];

/**
 * DeveloperMarket.cs:15 / :45 —— developerSerial 是**窗口**字段，关窗时 ++。
 * 这里放在模块级：序号跨窗口单调，上一窗口的旧帧永远对不上新窗口的 request（审计 a14 M6）。
 */
let serial = 0;

const useStyles = makeStyles({
  /**
   * DeveloperMarket.cs:22 —— layout DockPanel Margin 18，内容贴在 17px 的 DockPanel 内边距、居中标题之下。
   * height 100% 会把 18 的上下边距再撑出去一节，浮窗被撑高、底部裁掉；让 Dock.Bottom 的底栏贴底才是基线行为。
   */
  root: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0, margin: "18px" },
  /** DeveloperMarket.cs:23 —— filters Margin 0,0,0,10 */
  filters: { display: "flex", alignItems: "center", marginBottom: "10px", flexShrink: 0 },
  /** DeveloperMarket.cs:27 —— 「搜索」Margin 0,0,8,0 */
  searchLabel: { fontSize: "var(--ss-type-body)", whiteSpace: "nowrap", marginRight: "8px" },
  /** DeveloperMarket.cs:28 —— TextBox MinHeight 30 · Margin 0,0,12,0（DockPanel 最后一个子项，吃掉剩余宽度） */
  search: { flex: 1, marginRight: "12px", minWidth: 0 },
  /** DeveloperMarket.cs:24-25 —— 分组下拉 Width 120 · Dock.Right */
  group: { width: "120px", minWidth: 0, flexShrink: 0 },
  /** DeveloperMarket.cs:40 —— 行列表纵向滚动 */
  rows: { flex: 1, minHeight: 0, overflowY: "auto" },
  /** DeveloperMarket.cs:31 —— footer Margin 0,8,0,0 */
  footer: { display: "flex", alignItems: "center", gap: "8px", marginTop: "8px", flexShrink: 0 },
  /** DeveloperMarket.cs:37 / :63 —— 计数 13（CardText Margin 3,2） */
  count: { fontSize: "var(--ss-type-detail)", color: "var(--ck-fg-dim)", margin: "2px 3px" },
  spacer: { flex: 1 },
  /** DeveloperMarket.cs:82 —— 外层 Grid Margin 0,2,0,4 */
  row: { margin: "2px 0 4px" },
  /** DeveloperMarket.cs:70 —— 行内 DockPanel（卡片自带内边距，这里不再叠一层） */
  rowBody: { display: "flex", alignItems: "center", flex: 1, minWidth: 0 },
  /** DeveloperMarket.cs:78 —— 文字块 Margin 10,0,10,0，占满图标与购买钮之间的剩余宽度 */
  rowText: { display: "flex", flexDirection: "column", flex: 1, minWidth: 0, margin: "0 10px" },
  /** DeveloperMarket.cs:79 —— 名字 15 品质色（CardText Margin 3,2） */
  rowName: { fontSize: "var(--ss-type-emphasis)", margin: "2px 3px" },
  /** DeveloperMarket.cs:80 —— 说明 12.5（CardText Margin 3,2） */
  rowDesc: { fontSize: "var(--ss-type-detail)", color: "var(--ck-fg-dim)", whiteSpace: "pre-wrap", margin: "2px 3px" },
  /** DeveloperMarket.cs:74 —— 购买钮 MinWidth 96 · Dock.Right（Width=Auto，按内容走） */
  buy: { minWidth: "96px", flexShrink: 0 },
});

/**
 * DeveloperMarket.cs:17-47 —— 全商品商店浮窗（820×690）。
 * 打开 / 关闭都走浮窗栈；关闭时补发一次 shop（:45），让商店回到最新快照。
 * 浮窗在 HUD 皮肤里，行与按钮换成指挥官控件（CommanderScope 给主题色与种族造型）。
 */
export function openDeveloperShop(commander: string, onClosed?: () => void) {
  overlay.push({
    title: "全商品商店",   // DeveloperMarket.cs:20
    width: 820,
    height: 690,
    picker: true,
    render: (handle) => <DeveloperShop handle={handle} commander={commander} onClosed={onClosed} />,
  });
}

function DeveloperShop({
  handle,
  commander,
  onClosed,
}: {
  handle: { close(): void };
  commander: string;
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
  const closed = useRef(false);
  const search = useRef<HTMLInputElement>(null);
  const debounce = useRef<number | undefined>(undefined);
  const spec = useRef({ query: "", group: GROUPS[0] });

  /** DeveloperMarket.cs:49-56 —— 拉一页；带 token 时是 developer_buy。 */
  const fetchPage = (target: number, token?: string) => {
    if (closed.current) return;
    const request = ++serial;
    setBusy(true);
    void session.send({
      action: token ? "developer_buy" : "developer_shop",
      request,
      query: spec.current.query,
      group: spec.current.group,
      page: Math.max(0, target),
      ...(token ? { token } : {}),
    } as unknown as Action).catch(() => {
      if (!closed.current && request === serial) setBusy(false);
    });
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
    <CommanderScope id={commander} className={s.root}>
      <div className={s.filters}>
        <span className={s.searchLabel}>搜索</span>
        {/* 输入与下拉都取商店屏自己的控件（controls.tsx），与行、按钮同一套 --ck-* 令牌，不再混 Fluent */}
        <FilterInput
          ref={search}
          className={s.search}
          ariaLabel="搜索"
          value={query}
          onChange={(value) => {
            spec.current.query = value;
            setQuery(value);
          }}
        />
        {/* DeveloperMarket.cs:24-25 —— Width 120 的分组下拉，Dock.Right */}
        <FilterSelect className={s.group} ariaLabel="分组" value={group} options={GROUPS} onChange={pickGroup} />
      </div>

      {/* DeveloperMarket.cs:52 —— 在途时整块行容器禁用（含悬停） */}
      <div className={s.rows} style={{ pointerEvents: busy ? "none" : undefined }}>
        {loaded && total === 0 ? (   // DeveloperMarket.cs:65-66 —— 拿到回包才判空
          <EmptyState text="没有匹配的商品" />
        ) : (
          rows.map((row) => (
            <Card key={row.token} interactive className={s.row}>
              <div className={s.rowBody}>
                <ItemIcon icon={row.icon} quality={row.quality} size={40} />
                <div className={s.rowText}>
                  <span className={s.rowName} style={{ color: rankColor(row.quality) }}>{row.name}</span>
                  <span className={s.rowDesc}>{highlightDescription(row.description)}</span>
                </div>
                {/* DeveloperMarket.cs:73 —— 购买前响 Reward */}
                <Button
                  className={s.buy}
                  sound="Reward"
                  disabled={!row.eligible || busy}
                  onClick={() => fetchPage(current, row.token)}
                >
                  {row.eligible ? "购买\u3000" + row.price : "不可购买"}
                </Button>
              </div>
            </Card>
          ))
        )}
      </div>

      <div className={s.footer}>
        <Button disabled={busy || current <= 0} onClick={() => fetchPage(current - 1)}>
          上一页
        </Button>
        <Button disabled={busy || current + 1 >= pages} onClick={() => fetchPage(current + 1)}>
          下一页
        </Button>
        <span className={s.count}>{"  " + (current + 1) + " / " + pages + " 页\u3000共 " + total + " 件"}</span>
        <span className={s.spacer} />
        <Button onClick={handle.close}>返回</Button>
      </div>
    </CommanderScope>
  );
}

import { Input, makeStyles } from "@fluentui/react-components";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import type { SavePromptFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { api, type JourneySummary } from "../../session/http";
import { useLatest } from "../../session/store";
import { AssetImage, CommandSkin, DefaultAction, LobbyListItem } from "../../ui";
import { overlay } from "../../ui/overlay";

/**
 * SaveBrowser.cs —— 读取旅程（BridgeWindow.xaml:303-329 的 x:Name="SaveBrowser"）。
 * 三栏：左 110 筛选 / 中 1.2* 旅程列表 / 右 * 预览（上 0.65* 图 + 中信息 + 下存档槽）。
 * 尺寸、字号、颜色全部照 XAML 那一行；行为照 SaveBrowser.cs 的行号。
 */

/** SaveBrowser.cs:58-60 —— 四组筛选 */
const SAVE_GROUPS = [
  { key: "all", title: "最近旅程" },
  { key: "expedition", title: "冒险模式" },
  { key: "adventure", title: "标准模式" },
  { key: "endless", title: "无尽模式" },
] as const;
type GroupKey = (typeof SAVE_GROUPS)[number]["key"];

/** SaveBrowser.cs:91 —— 只有这四位指挥官有立绘 */
const PORTRAIT_COMMANDERS = ["raynor", "kerrigan", "artanis", "mengsk"];

/** CommandDeck.cs:163-168 Reveal —— 0→1，220ms */
const REVEAL_MS = 220;

interface JourneySlot {
  id: string;
  name: string;
  kind: string;
  time: string;
}

const pad = (value: number) => String(value).padStart(2, "0");

/** SaveBrowser.cs:10 —— 「自动/手动　名字　MM-dd HH:mm:ss」；id 为空的是合成行「继续当前进度」 */
function slotLabel(slot: JourneySlot): string {
  if (!slot.id) return "继续当前进度";
  const when = new Date(slot.time);
  const clock = Number.isNaN(when.getTime())
    ? ""
    : pad(when.getMonth() + 1) + "-" + pad(when.getDate()) + " " + pad(when.getHours()) + ":" + pad(when.getMinutes()) + ":" + pad(when.getSeconds());
  return (slot.kind === "auto" ? "自动" : "手动") + "　" + slot.name + "　" + clock;
}

/** SaveBrowser.cs:61-63 —— 存档时间：先 lastPlayed，再 created，都认不出按最小值处理 */
function saveTime(save: JourneySummary): number | null {
  const raw = save.lastPlayed || save.created;
  const value = Date.parse(raw);
  return Number.isFinite(value) ? value : null;
}

function sortJourneys(items: JourneySummary[]): JourneySummary[] {
  return [...items].sort((a, b) => (saveTime(b) ?? -Infinity) - (saveTime(a) ?? -Infinity));
}

const useStyles = makeStyles({
  /** BridgeWindow.xaml:303 —— 全屏遮罩 #B4000000 */
  root: {
    position: "absolute",
    inset: 0,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "rgba(0, 0, 0, 0.706)",
  },
  /** BridgeWindow.xaml:304 —— Margin 24 · MaxWidth 1080 · MaxHeight 645 · Background #F9071424 */
  panel: {
    position: "relative",
    display: "flex",
    flexDirection: "column",
    width: "100%",
    height: "100%",
    maxWidth: "min(1080px, calc(100% - 48px))",
    maxHeight: "min(645px, calc(100% - 48px))",
    margin: "24px",
    background: "rgba(7, 20, 36, 0.976)",
    transitionProperty: "opacity",
  },
  /** BridgeWindow.xaml:306 —— Grid Margin 24,18，三行 Auto / * / Auto */
  inner: { position: "relative", display: "grid", gridTemplateRows: "auto 1fr auto", margin: "18px 24px", flex: 1, minHeight: 0 },
  /** BridgeWindow.xaml:307 —— 读取旅程 · 居中 · FontSize 25（Heading20 两倍行距 → 行高 27）· Margin 0,0,0,18 */
  heading: { textAlign: "center", fontSize: "25px", margin: "0 0 18px 0" },
  /** BridgeWindow.xaml:308 —— 110 / 1.2* / * */
  columns: { display: "grid", gridTemplateColumns: "110px 1.2fr 1fr", minHeight: 0 },
  /** BridgeWindow.xaml:309 */
  filters: { display: "flex", flexDirection: "column", minWidth: 0 },
  /** BridgeWindow.xaml:310 —— Background #D304101D · Margin 9,0 */
  mid: { display: "flex", flexDirection: "column", background: "rgba(4, 16, 29, 0.827)", margin: "0 9px", minHeight: 0 },
  /** BridgeWindow.xaml:310 —— 表头 Background #152D45 · Padding 10,7 */
  midHeader: { background: "#152d45", padding: "7px 10px" },
  /** BridgeWindow.xaml:311 —— ScrollViewer.VerticalScrollBarVisibility / HorizontalScrollBarVisibility 都是 Hidden */
  midList: { flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden", scrollbarWidth: "none" },
  /** BridgeWindow.xaml:313 —— TextBlock Margin 12,0 · TextTrimming CharacterEllipsis · 不换行 */
  saveRowTitle: {
    display: "block",
    margin: "0 12px",
    overflow: "hidden",
    whiteSpace: "nowrap",
    textOverflow: "ellipsis",
  },
  /** BridgeWindow.xaml:316 —— Background #DB07111F · 1px #305570 · 行 0.65* / Auto / * */
  right: {
    display: "grid",
    gridTemplateRows: "0.65fr auto 1fr",
    background: "rgba(7, 17, 31, 0.859)",
    border: "1px solid #305570",
    minHeight: 0,
  },
  preview: { position: "relative", overflow: "hidden", minHeight: 0 },
  /** BridgeWindow.xaml:318 —— Padding 14,7 */
  info: { padding: "7px 14px", overflow: "auto" },
  /** BridgeWindow.xaml:318 —— SaveTitle #D6EAF7 · FontSize 20（Heading20 两倍行距 → 行高 27） */
  title: { color: "#d6eaf7", fontSize: "20px", whiteSpace: "pre-wrap" },
  /** BridgeWindow.xaml:318 —— SaveDetail LineHeight 24 · #AAC7DB · Margin 0,6,0,0 */
  detail: { color: "#aac7db", lineHeight: "24px", whiteSpace: "pre-wrap", marginTop: "6px" },
  /** BridgeWindow.xaml:319 —— DockPanel Margin 12,4,12,10 */
  slotPane: { display: "flex", flexDirection: "column", margin: "4px 12px 10px", minHeight: 0 },
  /** BridgeWindow.xaml:319 —— 旅程存档 #BFEAFF · Margin 0,0,0,5 */
  slotHeader: { color: "#bfeaff", marginBottom: "5px" },
  /** BridgeWindow.xaml:320 —— ListBox Background #0A1928 · Foreground #D6EAF7 */
  slotList: { flex: 1, minHeight: 0, margin: 0, padding: 0, listStyle: "none", overflowY: "auto", background: "#0a1928", color: "#d6eaf7" },
  /** BridgeWindow.xaml:320 —— ListBoxItem：CommandSkin row-normal / row-selected，TextBlock Padding 4 */
  slotRow: {
    position: "relative",
    display: "block",
    width: "100%",
    padding: "4px",
    border: "none",
    background: "transparent",
    color: "#d6eaf7",
    font: "inherit",
    textAlign: "left",
    whiteSpace: "normal",
    overflowWrap: "anywhere",
    cursor: "pointer",
    boxSizing: "border-box",
  },
  /** BridgeWindow.xaml:320 —— 选中是 ListBoxItem 的系统高亮（WPF 默认 #3D26A0DA，底层无透明度的背景处最明显） */
  slotRowSelected: { position: "absolute", inset: 0, background: "rgba(38, 160, 218, 0.239)" },
  /** BridgeWindow.xaml:320 —— TextBlock 无 Margin，Padding 4 在模板里；不裁不换行 */
  slotSpan: { position: "relative", display: "block", margin: 0, whiteSpace: "normal", overflowWrap: "anywhere" },
  slotLabel: { position: "relative" },
  /** BridgeWindow.xaml:324-326 —— 底部 StackPanel Orientation=Horizontal HorizontalAlignment=Right，Margin 0,14,0,0 */
  bottom: { display: "flex", alignItems: "center", justifyContent: "flex-end", marginTop: "14px" },
  /** BridgeWindow.xaml:325 —— 两颗 145×36 的默认按钮（隐含 Button 样式 = CommandSkin 三态） */
  action: {
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    width: "145px",
    height: "36px",
    margin: 0,
    padding: 0,
    border: "none",
    background: "transparent",
    color: "var(--ss-button-fg)",
    font: "inherit",
    cursor: "pointer",
  },
  /** SaveBrowser.cs:29-42 手动存档：StackPanel Margin 16,8 → 内容宽 = 480 - 17×2（浮窗 DockPanel）- 32 */
  /** 内容宽 = 480（浮窗）- 17×2（DockPanel）- 16×2（本 StackPanel）= 414，与 WPF Stretch + MaxWidth 480 一致 */
  manual: { display: "flex", flexDirection: "column", margin: "8px 16px" },
  /** SaveBrowser.cs:33 —— Margin 0,0,0,6 */
  manualLabel: { margin: "0 0 6px" },
  /** SaveBrowser.cs:36-38 —— UniformGrid Rows=1 Columns=2：两格 185，按钮各 185-6-3（默认 Button Margin 0,0,6,0） */
  manualButtons: { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", marginTop: "10px" },
  /** BridgeWindow.xaml:44 —— 隐式 TextBox：Height 32 · Padding 9,6 · BorderThickness 1 · 无圆角 */
  manualInput: { height: "32px" },
});

/** SaveBrowser.cs:37-38 —— OptionsDialog.cs:14-16 的 ActionButton：Height 34 · Padding 12,3 · Margin 3 */
const ACTION_BUTTON = { height: 34, padding: "3px 12px", margin: 3, minWidth: 0 };

/** SaveBrowser.cs:29-42 —— 手动存档（480 宽，标题「手动存档」）。 */
function openManualSave(suggested: string, onSave: (name: string) => void) {
  overlay.push({
    title: "手动存档",
    width: 480,
    render: (handle) => (
      <ManualSaveForm
        suggested={suggested}
        onCancel={handle.close}
        onSave={(name) => {
          handle.close(); // SaveBrowser.cs:35 —— 先关窗再发 save_slot
          onSave(name);
        }}
      />
    ),
  });
}

function ManualSaveForm({
  suggested,
  onSave,
  onCancel,
}: {
  suggested: string;
  onSave: (name: string) => void;
  onCancel: () => void;
}) {
  const s: Record<string, string> = useStyles();
  const [name, setName] = useState(suggested);
  const field = useRef<HTMLInputElement>(null);
  /** SaveBrowser.cs:40 —— input.Focus(); input.SelectAll() */
  useEffect(() => {
    field.current?.focus();
    field.current?.select();
  }, []);
  return (
    <div className={s.manual}>
      <div className={s.manualLabel}>存档名称</div>
      {/* BridgeWindow.xaml:44 —— 隐式 TextBox 样式：Padding 9,6 · BorderThickness 1 · 无圆角 */}
      <Input
        className={s.manualInput}
        style={{ borderRadius: 0, borderWidth: "1px", padding: "2px 12px 2px 9px" }}
        maxLength={100}
        value={name}
        input={{ ref: field }}
        onChange={(_, data) => setName(data.value)}
        onKeyDown={(event) => {
          if (event.key !== "Enter") return;
          event.preventDefault();
          onSave(name);
        }}
      />
      <div className={s.manualButtons}>
        {/* SaveBrowser.cs:37-38 —— ActionButton：默认 Button（TaskbarSmall 三态），不是 BlueAction */}
        <DefaultAction style={ACTION_BUTTON} onClick={() => onSave(name)}>
          保存
        </DefaultAction>
        <DefaultAction style={ACTION_BUTTON} onClick={onCancel}>
          取消
        </DefaultAction>
      </div>
    </div>
  );
}

export default function SavesScreen() {
  const s = useStyles();
  const navigate = useNavigate();
  const session = useSession();

  const [journeys, setJourneys] = useState<JourneySummary[]>(() =>
    sortJourneys(isFixturesEnabled() ? FIXTURE_JOURNEYS.items : []),
  );
  const [group, setGroup] = useState<GroupKey>("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [slots, setSlots] = useState<JourneySlot[]>([]);
  /** SaveBrowser.cs:89 —— SlotRows.SelectedIndex：合成行（"") 是 0，其余是存档 id */
  const [slotIndex, setSlotIndex] = useState(0);
  const cache = useRef(new Map<string, JourneySlot[]>());
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(id);
  }, []);

  /** SaveBrowser.cs:66 —— 旅程列表按存档时间倒序 */
  useEffect(() => {
    if (isFixturesEnabled()) return;
    const ctl = new AbortController();
    api
      .journeys(ctl.signal)
      .then((res) => setJourneys(sortJourneys(res.items)))
      .catch(() => setJourneys([]));
    return () => ctl.abort();
  }, []);

  /** SaveBrowser.cs:80 */
  const rows = useMemo(
    () => journeys.filter((row) => group === "all" || row.mode === group),
    [journeys, group],
  );

  /** SaveBrowser.cs:81 —— 换分类后选中第一行 */
  useEffect(() => {
    setSelected((current) => (current && rows.some((row) => row.id === current) ? current : rows[0]?.id ?? null));
  }, [rows]);

  const save = rows.find((row) => row.id === selected) ?? null;

  /** SaveBrowser.cs:12-26 / 88 —— 选中的旅程去取存档槽；取不到就是空列表 */
  useEffect(() => {
    if (!selected) {
      setSlots([]);
      return;
    }
    const cached = cache.current.get(selected);
    if (cached) {
      setSlots(cached);
      return;
    }
    let alive = true;
    const ctl = new AbortController();
    const request = isFixturesEnabled()
      ? Promise.resolve({ items: [] as JourneySlot[] })
      : api.slots(selected, ctl.signal).then((res) => ({
          items: res.items.map((item) => ({
            id: item.id,
            name: item.name,
            kind: typeof item.kind === "string" ? item.kind : "",
            time: typeof item.time === "string" ? item.time : "",
          })),
        }));
    request
      .then((res) => {
        const ordered = [...res.items].sort((a, b) => (Date.parse(b.time) || 0) - (Date.parse(a.time) || 0));
        cache.current.set(selected, ordered);
        if (alive) setSlots(ordered);
      })
      .catch(() => alive && setSlots([]));
    return () => {
      alive = false;
      ctl.abort();
    };
  }, [selected]);

  /** BridgeWindow.xaml.cs:93 —— save_prompt 帧带建议名，弹手动存档 */
  const prompt = useLatest("save_prompt") as SavePromptFrame | null;
  const promptSeq = prompt?.seq;
  useEffect(() => {
    if (!prompt) return;
    openManualSave(prompt.name, (name) => {
      session.send({ action: "save_slot", name });
    });
  }, [promptSeq]);

  /** SaveBrowser.cs:88 —— 存档槽列表首行是合成的「继续当前进度」 */
  const slotRows: JourneySlot[] = save ? [{ id: "", name: "", kind: "", time: "" }, ...slots] : [];

  /** SaveBrowser.cs:89 —— SlotRows.SelectedIndex = save==null ? -1 : 0 */
  useEffect(() => {
    setSlotIndex(0);
  }, [selected]);

  /** SaveBrowser.cs:93-98 */
  const detailLines: string[] = [];
  if (save) {
    detailLines.push(SAVE_GROUPS.find((item) => item.key === save.mode)?.title ?? save.mode);
    if (save.player.length > 0) detailLines.push("玩家　" + save.player);
    if (save.seed !== null && String(save.seed).length > 0) detailLines.push("地图种子　" + save.seed);
    const time = saveTime(save);
    if (time !== null) {
      const when = new Date(time);
      detailLines.push(
        "存档时间　" +
          when.getFullYear() +
          "-" +
          pad(when.getMonth() + 1) +
          "-" +
          pad(when.getDate()) +
          " " +
          pad(when.getHours()) +
          ":" +
          pad(when.getMinutes()),
      );
    }
  }

  /** SaveBrowser.cs:91 */
  const portrait =
    save && PORTRAIT_COMMANDERS.includes(save.commander) ? "/assets/commanders/" + save.commander + ".png" : null;

  const slot = slotRows[slotIndex] ?? null;

  /**
   * SaveBrowser.cs:100-103 —— 读取选中的旅程，并把选中槽位的 id 一起带进会话。
   * 浏览器里 /saves 是独立路由、会话要到进入旅程才建，所以槽位先记在 ss:pendingSlot，
   * 由 SessionProvider 建会话时取走（PORT-CONTRACT 会话槽位交接）。
   */
  const open = () => {
    if (!save) return;
    localStorage.setItem("ss:pendingSlot", slot?.id ?? "");
    navigate("/session/" + encodeURIComponent(save.id) + "/route");
  };

  /** SaveBrowser.cs:104-106 —— 关掉读取旅程，主菜单的「读取旅程」重新拿到焦点 */
  const dismiss = () => {
    navigate("/home");
  };

  return (
    <div className={s.root} data-screen="saves">
      <div className={s.panel} style={{ opacity: shown ? 1 : 0, transitionDuration: REVEAL_MS + "ms" }}>
        <CommandSkin state="panel" />
        <div className={s.inner}>
          <div className={s.heading}>读取旅程</div>

          <div className={s.columns}>
            <div className={s.filters}>
              {SAVE_GROUPS.map((item) => (
                // SaveBrowser.cs:69 —— 默认 Button（BridgeWindow.xaml:11-15 的隐式样式）：height 36 · 下边距 5 · 内边距 4
                <DefaultAction
                  key={item.key}
                  style={{ height: 36, margin: "0 0 5px", padding: 4, fontSize: "13.5px", lineHeight: "16px", whiteSpace: "normal" }}
                  onClick={() => setGroup(item.key)}
                >
                  {/* SaveBrowser.cs:79 —— 选中 FontWeights.Bold（700） */}
                  <span style={{ fontWeight: group === item.key ? 700 : 400 }}>{item.title}</span>
                </DefaultAction>
              ))}
            </div>

            <div className={s.mid}>
              <div className={s.midHeader}>旅程名称</div>
              <div className={s.midList}>
                {rows.map((row) => (
                  // BridgeWindow.xaml:312-314 —— 39 高、无外边距、TextBlock Margin 12,0 + CharacterEllipsis、选中不改字色/字重
                  <LobbyListItem
                    key={row.id}
                    selected={row.id === selected}
                    style={{ margin: 0, width: "100%", height: 39, padding: 0, fontSize: "13.5px", color: "#cadef0", fontWeight: 400 }}
                    onClick={() => setSelected(row.id)}
                    onDoubleClick={() => row.id === selected && open()} // BridgeWindow.xaml:311 MouseDoubleClick
                  >
                    <span className={s.saveRowTitle}>{row.name}</span>
                  </LobbyListItem>
                ))}
              </div>
            </div>

            <div className={s.right}>
              <div className={s.preview}>
                <AssetImage
                  path="/theme/Blizzard/coop-lobby-camera.jpg"
                  fit="cover"
                  style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
                />
                {portrait && (
                  <AssetImage
                    path={portrait}
                    fit="contain"
                    style={{ position: "absolute", right: 0, top: 0, height: "100%", width: "480px" }}
                  />
                )}
              </div>

              <div className={s.info}>
                <div className={s.title}>{save?.name ?? "此分类没有存档"}</div>
                <div className={s.detail}>{detailLines.join("\n")}</div>
              </div>

              <div className={s.slotPane}>
                <div className={s.slotHeader}>旅程存档</div>
                <ul className={s.slotList} role="listbox" aria-label="旅程存档">
                  {slotRows.map((row, index) => (
                    <li key={index}>
                      <button
                        type="button"
                        role="option"
                        aria-selected={index === slotIndex}
                        className={[s.slotRow, index === slotIndex && s.slotRowSelected].filter(Boolean).join(" ")}
                        style={{ padding: 4, background: index === slotIndex ? "rgba(38, 160, 218, 0.239)" : undefined }}
                        onClick={() => setSlotIndex(index)}
                      >
                        {/* BridgeWindow.xaml:320 —— 槽位是默认 ListBoxItem：选中是系统高亮，不换 CommandSkin 皮肤 */}
                        <span className={s.slotSpan}>{slotLabel(row)}</span>

                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className={s.bottom}>
            <DefaultAction style={{ width: 145, height: 36 }} disabled={!save} onClick={open}>
              读取
            </DefaultAction>
            <DefaultAction style={{ width: 145, height: 36 }} onClick={dismiss}>
              取消
            </DefaultAction>
          </div>
        </div>
      </div>
    </div>
  );
}

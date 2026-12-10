import { useEffect, useRef, useState } from "react";
import type { GenericFrame, MengskFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { CommanderScreen, Wallet } from "../../ui/commander";
import { deck } from "../../audio";
import { Fiscal } from "./Fiscal";
import { Policy, type PolicyFilter } from "./Policy";
import { num } from "./parts";
import type { Obj } from "./parts";
import "./mengsk.css";

/**
 * 蒙斯克屏 —— 同一个人的两页：帝国账房（财政）与帝国法典（政策）。
 *
 * 设计意图
 * - 帝国财政：推开账房的门。视觉重心是金库双读数（当前军费 / 透支底线）与稳定度；
 *   往下是四块带刻度的拨款仪表（可操作），账目明细、批示与记录退到侧栏。
 * - 帝国政策：翻开一本法典。政体是扉页（立绘 + 政体名 + 阶层），政策槽是编号卷宗（带状态印记），
 *   政策库是法条（卷宗标签筛选）。
 * - 两屏共用蒙斯克的暗红金帝国视觉：横幅、背景美术与主题色都由 CommanderScreen(id="mengsk") 给。
 *
 * 行为照旧（BridgeWindow.xaml.cs:103-104、MengskStatecraft.cs:115 / :413）：
 * 页签由帧决定（mengsk_fiscal / mengsk_policy 谁新显示谁）；没有帧时面板是 Collapsed（xaml:231），
 * 这里也不发动作、不画空态文案；换页时滚动区回到顶部（:43）；running 跟着 route 帧走（:79）。
 */

/**
 * 帧对象 → 宽容读取器（字段见 Backend/slay_mengsk_statecraft.py:1670-1711）。
 * 帧本身已经是 MengskFrame（展开拷一份，键集不变）；这一层只把键交给 Fiscal / Policy 按名取字段。
 */
const asObj = (frame: MengskFrame | null): Obj | null => (frame ? ({ ...frame } as Obj) : null);

const HEADER = {
  fiscal: { owner: "泰伦帝国 · 克哈中央财政与治安署", name: "帝国财政" },
  policy: { owner: "泰伦帝国 · 奥古斯特格勒政体与立法局", name: "帝国政策" },
} as const;

type Tab = keyof typeof HEADER;

export default function MengskScreen() {
  const { send } = useSession();
  const state = useFrames();

  /** 出图用：地址带 ?page=fiscal|policy 时进屏就要那一页的帧（正常游玩由底栏发动作）。 */
  useEffect(() => {
    if (!state.connected) return;
    const page = new URLSearchParams(window.location.search).get("page");
    if (page === "fiscal") send({ action: "mengsk_fiscal" });
    else if (page === "policy") send({ action: "mengsk_policy" });
  }, [state.connected, send]);

  // 页 = 最近到达的那帧 mengsk_*（BridgeWindow.xaml.cs:103-104）；seq 是到达序，其他帧到达时页签与面板都不变。
  /** xaml:231 —— 面板在帧到之前是 Collapsed；进这一屏前收过的旧帧不算（基线 route 帧会把它关掉） */
  const atMount = useRef(state.count);
  const fresh = (frame: GenericFrame | null) => (frame && frame.seq > atMount.current ? frame : null);
  // 事件名是两个字面量而不是拼出来的字符串 —— 这样 latestOf 才拿得到 MengskFrame（否则只有 GenericFrame）
  const policyFrame = fresh(latestOf(state, "mengsk_policy"));
  const fiscalFrame = fresh(latestOf(state, "mengsk_fiscal"));
  const tab: Tab | null =
    !fiscalFrame && !policyFrame
      ? null
      : policyFrame && (!fiscalFrame || policyFrame.seq > fiscalFrame.seq)
        ? "policy"
        : "fiscal";
  const snap = tab ? asObj(latestOf(state, tab === "policy" ? "mengsk_policy" : "mengsk_fiscal")) : null;
  const [filter, setFilter] = useState<PolicyFilter>("全部");
  const body = useRef<HTMLDivElement>(null);

  /** MengskStatecraft.cs:43 —— 换页时 FacilityScroll.ScrollToTop() */
  useEffect(() => {
    if (body.current) body.current.scrollTop = 0;
  }, [tab]);

  /** BridgeWindow.xaml.cs:79 —— 战斗锁跟着 route 帧走（面板内的禁用态本身读的是 mengsk 快照） */
  // session.py:394 —— route 帧的 running 每帧都发；没有 route 帧 = 还没连上星图
  const running = latestOf(state, "route")?.running === true;
  useEffect(() => {
    deck.setBattle(running);
  }, [running]);

  // xaml:231 —— Visibility 绑第一个 mengsk 帧；没帧就整块不画（基线是 Collapsed）
  if (!tab || !snap) {
    return <CommanderScreen id="mengsk" dataScreen="mengsk" banner={null} raw>{null}</CommanderScreen>;
  }

  const head = HEADER[tab];
  const credits = num(snap, "credits");
  const floor = num(snap, "creditFloor");

  return (
    <CommanderScreen
      id="mengsk"
      dataScreen="mengsk"
      title={head.name}
      owner={head.owner}
      backdrop="assets/commanders/background_void.png"
      backdropOpacity={0.42}
      raw
      right={
        <Wallet
          label="可用军费"
          value={credits + " 军费（底线 " + floor + "）"}
          negative={credits < 0}
        />
      }
    >
      <div className="mk-scroll" ref={body}>
        <div className="mk-page" data-race="terran">
          {tab === "policy" ? (
            <Policy snap={snap} filter={filter} onFilter={setFilter} />
          ) : (
            <Fiscal
              snap={snap}
              onSlider={(key, level) => send({ action: "mengsk_slider", key, level })}
              /* 面板顶上的「帝国政策」页签（RouteHud.cs:19-22）：发帧，页由回来的 mengsk_policy 决定 */
              onPage={() => send({ action: "mengsk_policy" })}
            />
          )}
        </div>
      </div>
    </CommanderScreen>
  );
}

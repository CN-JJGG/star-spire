import { makeStyles } from "@fluentui/react-components";
import {
  CardText,
  FactionButton,
  FacilityFrame,
  OfferCards,
  OfferPane,
  ProgressBar,
  SectionHeader,
  TabRow,
  TraitsPane,
  TwoPane,
} from "./parts";
import type { StukovProps } from "./types";

/** Facility.cs:405 —— 三块病毒培养皿 */
const PLATES = [
  { key: "terran", label: "人类宿主" },
  { key: "zerg", label: "异虫宿主" },
  { key: "infested", label: "感染体矩阵" },
] as const;

/** Facility.cs:408 */
function plateValue(key: string, count: number): string {
  if (key === "terran") return "感染部队伤害 +" + 2 * count + "%";
  if (key === "zerg") return "感染部队生命 +" + 2 * count + "%";
  return "常规部队训练资源 −" + Math.min(33, 3 * count) + "%";
}

const useStyles = makeStyles({
  /** Facility.cs:403 —— UniformGrid 3 列 */
  plates: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", margin: "0 0 8px" },
  /** Facility.cs:409-414 —— 标签在左、种数右停靠 */
  plateRow: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  plateLabel: { fontSize: "15.5px", fontWeight: 600 },
  plateCount: { fontSize: "18px", fontWeight: 700, color: "#FFD700" },
  /** 页签撑满 UniformGrid 的格子（其他格子默认被 FactionButton 的 inline-flex 缩成内容宽） */
  tabButton: { width: "100%" },
});

/** Facility.cs:377-428 —— 斯托科夫：两枚页签（进化腔 / 感染培养处） */
export function StukovFacility({ frame, accent, prefix, running, send, tabs, onTabs }: StukovProps) {
  const s = useStyles();
  /** Facility.cs:376 cultureTab —— 状态在设施屏上（BridgeWindow 的实例字段），进出设施不重置 */
  const cultureTab = tabs.culture;
  const setCultureTab = (next: boolean) => onTabs({ ...tabs, culture: next });
  // facility.py:121-128 —— 四个字段与 cultures 都在同一个 dict 里，键一定在；capacity 的真 0 不能改成 1
  const bonuses = frame.bonuses as { terran: number; zerg: number; infested: number };
  const used = frame.used;
  const capacity = frame.capacity;
  const fee = frame.fee;

  return (
    <>
      <TabRow>
        <FactionButton prefix={prefix} selected={!cultureTab} className={s.tabButton} onClick={() => setCultureTab(false)}>
          斯托科夫进化腔
        </FactionButton>
        <FactionButton prefix={prefix} selected={cultureTab} className={s.tabButton} onClick={() => setCultureTab(true)}>
          感染培养处
        </FactionButton>
      </TabRow>
      {!cultureTab ? (
        <TwoPane
          leftStars={4.2}
          rightStars={5.8}
          left={<TraitsPane frame={frame} accent={accent} prefix={prefix} running={running} send={send} />}
          right={
            <OfferPane
              title="进化序列与感染佣兵"
              rows={frame.offers}
              accent={accent}
              prefix={prefix}
              compact={false}
              running={running}
              columns={2}
              subtitle="每场胜利刷新四件"
              send={send}
            />
          }
        />
      ) : (
        <>
          <SectionHeader title="病毒培养皿" accent={accent} subtitle="全军宿主菌群协同" />
          <div className={s.plates}>
            {PLATES.map((plate) => (
              <FacilityFrame key={plate.key} prefix={prefix} stripe={accent}>
                <div className={s.plateRow}>
                  <span className={s.plateLabel} style={{ color: accent }}>
                    {plate.label}
                  </span>
                  <span className={s.plateCount}>{bonuses[plate.key] + " 种"}</span>
                </div>
                <CardText text={plateValue(plate.key, bonuses[plate.key])} size={13.5} color="#F0F8FF" />
              </FacilityFrame>
            ))}
          </div>
          <SectionHeader
            title={"感染点数　" + used + " / " + capacity}
            accent={accent}
            subtitle={"培养永久解锁 · 当前费用 " + fee + " 军费"}
          />
          <ProgressBar value={used} max={capacity} height={6} color={accent} background="#122622" margin="0 4px 8px" />
          <OfferCards rows={frame.cultures} prefix={prefix} compact={true} running={running} columns={3} send={send} />
        </>
      )}
    </>
  );
}

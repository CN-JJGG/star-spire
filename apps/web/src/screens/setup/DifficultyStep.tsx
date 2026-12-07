import { makeStyles } from "@fluentui/react-components";
import { useState } from "react";
import { AssetImage, BlueAction, CommandSkin, GoldAction, LobbyListItem } from "../../ui";
import { MODES, PRESET_BADGES } from "./data";
import type { DifficultyEntry } from "./journey";

/**
 * 模式 / 难度选择浮窗 —— BridgeWindow.xaml:445-455 的 LobbyOverlay 与 CommanderLobby.cs:269-297。
 * 它是 OfficerPage 的子元素（页内遮罩 #AF01060C + 700×500 面板），不是 OverlayPanel 工具窗，
 * 所以放在页内渲染，Esc 由本组件自己吃掉。
 */
const useStyles = makeStyles({
  /** BridgeWindow.xaml:445 LobbyOverlay：Background #AF01060C，KeyboardNavigation.TabNavigation=Cycle */
  overlay: { position: "absolute", inset: 0, background: "rgba(1,6,12,0.686)", outline: "none" },
  /** BridgeWindow.xaml:446 —— 700×500 · Background #FC051021 + panel 皮肤 */
  panel: { position: "absolute", left: "50%", top: "50%", width: "700px", height: "500px", margin: "-250px 0 0 -350px", background: "#fc051021" },
  /** 内层 Grid Margin 25,23，三行 Auto / * / 52 */
  grid: { position: "absolute", inset: "23px 25px", display: "grid", gridTemplateRows: "auto 1fr 52px", minHeight: 0 },
  /** BridgeWindow.xaml:447 DialogTitle：25 Bold · #EAF7FF · 居中 · Margin 0,0,0,16 */
  title: { marginBottom: "16px", textAlign: "center", fontSize: "25px", fontWeight: 700, color: "#eaf7ff" },
  content: { display: "grid", gridTemplateColumns: "1.15fr 1fr", minHeight: 0, overflow: "hidden" },
  listCol: { display: "flex", flexDirection: "column", marginRight: "12px", minHeight: 0 },
  /** BridgeWindow.xaml:450 ListHeading：Background #102A41 · 14 SemiBold · #D4EBFA · Padding 10,7 */
  listHeading: { background: "#102a41", padding: "7px 10px", fontSize: "14px", fontWeight: 600, color: "#d4ebfa" },
  /** BridgeWindow.xaml:451 ListBox：Background #040E18 · Border #32506A */
  list: { flex: 1, minHeight: 0, overflowY: "auto", background: "#040e18", border: "1px solid #32506a" },
  detail: { display: "flex", flexDirection: "column", minWidth: 0, overflow: "hidden" },
  artBox: { height: "145px", display: "flex", alignItems: "center", justifyContent: "center" },
  /** BridgeWindow.xaml:452 DifficultyGauge：Canvas 316×184 */
  gauge: { position: "relative", width: "316px", height: "184px", overflow: "hidden" },
  needle: { position: "absolute", left: "128px", top: "4px", transformOrigin: "50% 50%" },
  /** BridgeWindow.xaml:452 ChoiceTitle 21 SemiBold · Margin 0,10,0,6；ChoiceDetail 14 / 行高 23 */
  choiceTitle: { margin: "10px 0 6px", fontSize: "21px", fontWeight: 600, color: "#ecf8ff" },
  choiceDetail: { fontSize: "14px", lineHeight: "23px", color: "#c3daea", whiteSpace: "pre-line", overflowY: "auto" },
  /** BridgeWindow.xaml:448 底栏：DockPanel Height 38 —— 子按钮默认 Stretch，撑满这 38 */
  footer: { display: "flex", justifyContent: "flex-end", alignItems: "stretch", height: "38px" },
  gap: { width: "6px" },
});

/** CommanderLobby.cs:296 —— 仪表指针角度，按 PRESETS 下标。 */
const NEEDLE = [-90, -67.5, -45, 0, 45];

export function DifficultyStep({
  kind,
  modeIndex,
  presetIndex,
  entries,
  onConfirm,
  onCancel,
  onCustomize,
}: {
  kind: "mode" | "difficulty";
  modeIndex: number;
  presetIndex: number;
  entries: DifficultyEntry[];
  onConfirm: (index: number) => void;
  onCancel: () => void;
  onCustomize: () => void;
}) {
  const s = useStyles();
  const mode = kind === "mode";
  const [index, setIndex] = useState(mode ? modeIndex : presetIndex);

  /** CommanderLobby.cs:292-297 PreviewChoice */
  const art = mode ? `theme/Blizzard/${MODES[index]?.art}` : undefined;
  const title = mode ? MODES[index]?.name : entries[index]?.name;
  const detail = mode ? MODES[index]?.detail : entries[index]?.summary;
  const angle = mode ? 0 : NEEDLE[entries[index]?.index ?? 0] ?? 0;

  return (
    <div
      className={s.overlay}
      tabIndex={-1}
      autoFocus
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          onCancel();
        }
      }}
    >
      <div className={s.panel}>
        <CommandSkin state="panel" />
        <div className={s.grid}>
          <div className={s.title}>{mode ? "模式选择" : "难度选择"}</div>

          <div className={s.content}>
            <div className={s.listCol}>
              <div className={s.listHeading}>{mode ? "游戏模式" : "难度等级"}</div>
              <div className={s.list} role="listbox" aria-label={mode ? "游戏模式" : "难度等级"}>
                {(mode ? MODES.map((m) => ({ name: m.name, disabled: !m.available })) : entries.map((e) => ({ name: e.name, disabled: false }))).map(
                  (row, i) => (
                    <LobbyListItem
                      key={row.name + i}
                      selected={i === index}
                      disabled={row.disabled}
                      aria-selected={i === index}
                      onClick={() => setIndex(i)}
                    >
                      {row.disabled ? `${row.name}　（暂未开放）` : row.name}
                    </LobbyListItem>
                  ),
                )}
              </div>
            </div>

            <div className={s.detail}>
              <div className={s.artBox}>
                {mode ? (
                  <AssetImage path={art ?? ""} fit="contain" style={{ maxWidth: "100%", maxHeight: "145px" }} />
                ) : (
                  <div className={s.gauge}>
                    <AssetImage path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_background.png" fit="fill" style={{ width: "316px", height: "184px" }} />
                    <AssetImage path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_meter.png" fit="fill" style={{ width: "316px", height: "184px" }} />
                    <AssetImage
                      path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_needle.png"
                      fit="fill"
                      className={s.needle}
                      style={{ transform: `rotate(${angle}deg)` }}
                    />
                  </div>
                )}
              </div>
              <div className={s.choiceTitle}>{title}</div>
              <div className={s.choiceDetail}>{detail}</div>
            </div>
          </div>

          <div className={s.footer}>
            {!mode && (
              <>
                <BlueAction style={{ width: "148px", fontSize: "14px", fontWeight: 600 }} onClick={onCustomize}>
                  自定义难度
                </BlueAction>
                <div className={s.gap} />
              </>
            )}
            <GoldAction style={{ width: "160px", fontSize: "14.5px", fontWeight: 700 }} onClick={() => onConfirm(index)}>
              确定
            </GoldAction>
            <div className={s.gap} />
            <BlueAction style={{ width: "160px", fontSize: "14px", fontWeight: 600 }} onClick={onCancel}>
              取消
            </BlueAction>
          </div>
        </div>
      </div>
    </div>
  );
}

/** JourneySetup.cs:37 —— 难度档徽标（列表摘要里没用上，留给自定义难度窗的「读取预设」参考）。 */
export const presetBadge = (index: number) => `theme/Blizzard/ui_glues_icons_gamemode_difficulty_${PRESET_BADGES[index] ?? "medium"}.png`;

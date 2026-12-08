import { useState } from "react";
import { AssetImage, HudButton, HudFrame } from "../../ui";
import { MODES } from "./data";
import type { DifficultyEntry } from "./journey";

/**
 * 模式 / 难度选择浮窗（页内浮窗，CommanderLobby.cs:269-297）。
 * 它是选角页自己的遮罩，不是浮窗栈里的工具窗，所以放在页内渲染，Esc 由本组件自己吃掉。
 */

/** 仪表指针角度，按 PRESETS 下标。 */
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
  const mode = kind === "mode";
  const [index, setIndex] = useState(mode ? modeIndex : presetIndex);

  const art = mode ? `theme/Blizzard/${MODES[index]?.art}` : undefined;
  const title = mode ? MODES[index]?.name : entries[index]?.name;
  const detail = mode ? MODES[index]?.detail : entries[index]?.summary;
  const angle = mode ? 0 : NEEDLE[entries[index]?.index ?? 0] ?? 0;
  const rows = mode ? MODES.map((m) => ({ name: m.name, disabled: !m.available })) : entries.map((e) => ({ name: e.name, disabled: false }));

  return (
    <div
      className="ss-setup__dialog"
      tabIndex={-1}
      autoFocus
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          onCancel();
        }
      }}
    >
      <HudFrame className="ss-setup__dialog-frame" title={mode ? "模式选择" : "难度选择"} meta={mode ? "MODE" : "DIFFICULTY"}>
        <div className="ss-setup__dialog-body">
          <div className="ss-setup__choice">
            <div className="ss-setup__choice-list" role="listbox" aria-label={mode ? "游戏模式" : "难度等级"}>
              {rows.map((row, i) => (
                <HudButton key={row.name + i} tone="row" role="option" aria-selected={i === index} selected={i === index} disabled={row.disabled} onClick={() => setIndex(i)}>
                  {row.disabled ? `${row.name}　（暂未开放）` : row.name}
                </HudButton>
              ))}
            </div>

            <div className="ss-setup__choice-detail">
              <div className="ss-setup__choice-art">
                {mode ? (
                  <AssetImage path={art ?? ""} fit="contain" style={{ maxWidth: "100%", maxHeight: "160px" }} />
                ) : (
                  <div className="ss-setup__gauge">
                    <AssetImage path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_background.png" fit="fill" style={{ width: "316px", height: "184px" }} />
                    <AssetImage path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_meter.png" fit="fill" style={{ width: "316px", height: "184px" }} />
                    <AssetImage
                      path="theme/Blizzard/ui_battlenet_glue_coop_difficultyselection_needle.png"
                      fit="fill"
                      className="ss-setup__gauge-needle"
                      style={{ transform: `rotate(${angle}deg)` }}
                    />
                  </div>
                )}
              </div>
              <div className="ss-setup__choice-title">{title}</div>
              <div className="ss-setup__choice-text">{detail}</div>
            </div>
          </div>

          <div className="ss-setup__dialog-actions">
            {!mode && (
              <HudButton tone="action" block={false} onClick={onCustomize}>
                自定义难度
              </HudButton>
            )}
            <HudButton tone="hero" block={false} onClick={() => onConfirm(index)}>
              确定
            </HudButton>
            <HudButton tone="action" block={false} onClick={onCancel}>
              取消
            </HudButton>
          </div>
        </div>
      </HudFrame>
    </div>
  );
}

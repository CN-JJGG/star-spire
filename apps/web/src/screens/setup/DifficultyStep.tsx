import { useState } from "react";
import { AssetImage, FeedbackLink, HudButton, HudFrame } from "../../ui";
import { MODES } from "./data";
import type { CustomPreset, DifficultyEntry } from "./journey";

/**
 * 模式 / 难度选择浮窗（页内浮窗，CommanderLobby.cs:269-297）。
 * 它是选角页自己的遮罩，不是浮窗栈里的工具窗，所以放在页内渲染，Esc 由本组件自己吃掉。
 */

/** 仪表指针角度，按 PRESETS 下标。 */
const NEEDLE = [-90, -63, -36, -9, 18, 45];

export function DifficultyStep({
  kind,
  modeIndex,
  presetIndex,
  entries,
  onConfirm,
  onCancel,
  onCustomize,
  onDelete,
  onExport,
}: {
  kind: "mode" | "difficulty";
  modeIndex: number;
  presetIndex: number;
  entries: DifficultyEntry[];
  onConfirm: (index: number) => void;
  onCancel: () => void;
  onCustomize?: (index: number) => void;
  onDelete?: (preset: CustomPreset) => Promise<void>;
  onExport?: (preset: CustomPreset) => Promise<void>;
}) {
  const mode = kind === "mode";
  const [index, setIndex] = useState(mode ? modeIndex : presetIndex);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState("");
  const custom = mode ? undefined : entries[index]?.custom;

  const manage = async (action: "delete" | "export") => {
    if (!custom || pending) return;
    setPending(true);
    setStatus("");
    try {
      if (action === "delete") {
        await onDelete?.(custom);
        setIndex(custom.Index);
        setConfirmDelete(false);
      } else {
        await onExport?.(custom);
      }
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setPending(false);
    }
  };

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
          if (!pending && confirmDelete) setConfirmDelete(false);
          else if (!pending) onCancel();
        }
      }}
    >
      <HudFrame className="ss-setup__dialog-frame ss-setup__dialog-frame--difficulty" title={mode ? "模式选择" : "难度选择"} meta={mode ? undefined : MODES[modeIndex].name}>
        <div className="ss-setup__dialog-body">
          <div className="ss-setup__choice">
            <div className="ss-setup__choice-list" role="listbox" aria-label={mode ? "游戏模式" : "难度等级"}>
              {rows.map((row, i) => (
                <HudButton key={row.name + i} tone="row" role="option" aria-selected={i === index} selected={i === index} disabled={pending || row.disabled} onClick={() => {
                  setIndex(i);
                  setConfirmDelete(false);
                  setStatus("");
                }}>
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

          {status && <div role="alert" className="ss-setup-custom__status" data-error>{status}</div>}
          {status && <FeedbackLink />}
          {confirmDelete && custom ? (
            <div className="ss-setup__dialog-actions">
              <span className="ss-setup__confirm-copy">删除「{custom.Name}」？</span>
              <HudButton tone="action" block={false} disabled={pending} onClick={() => void manage("delete")}>确认删除</HudButton>
              <HudButton tone="action" block={false} disabled={pending} onClick={() => setConfirmDelete(false)}>返回</HudButton>
            </div>
          ) : (
            <div className="ss-setup__dialog-actions">
              {!mode && (
                <HudButton tone="action" block={false} disabled={pending} onClick={() => onCustomize?.(index)}>
                  自定义难度
                </HudButton>
              )}
              {custom && (
                <>
                  <HudButton tone="action" block={false} disabled={pending} onClick={() => void manage("export")}>导出预设</HudButton>
                  <HudButton tone="action" block={false} disabled={pending} onClick={() => setConfirmDelete(true)}>删除预设</HudButton>
                </>
              )}
              <HudButton tone="hero" block={false} disabled={pending} onClick={() => onConfirm(index)}>确定</HudButton>
              <HudButton tone="action" block={false} disabled={pending} onClick={onCancel}>取消</HudButton>
            </div>
          )}
        </div>
      </HudFrame>
    </div>
  );
}

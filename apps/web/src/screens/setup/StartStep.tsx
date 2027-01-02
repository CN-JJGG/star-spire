import { FeedbackLink, HudButton, HudField, HudFrame, HudInput } from "../../ui";
import { randomJourneyName } from "./data";

/**
 * 开始游戏前的确认浮窗（页内浮窗）：存档名称与地图种子在这里填，确认后才真正生成旅程。
 * Esc / 返回都是取消，不开始。
 */
export function StartStep({
  name,
  seed,
  summary,
  error,
  busy,
  onName,
  onSeed,
  onConfirm,
  onCancel,
}: {
  name: string;
  seed: string;
  /** 顶部的「指挥官 · 模式 · 难度」一行，让人看清这次开的是什么。 */
  summary: string;
  error: string | null;
  busy: boolean;
  onName: (v: string) => void;
  onSeed: (v: string) => void;
  onConfirm: () => void;
  onCancel: () => void;
}) {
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
      <HudFrame className="ss-setup__dialog-frame ss-setup__dialog-frame--start" title="开始游戏" meta="START">
        <div className="ss-setup__dialog-body">
          <div className="ss-setup__start-summary">{summary}</div>
          <HudField className="ss-setup__field--wide" label="存档名称" sub="Save name" hint="留空则自动命名。">
            <span className="ss-setup__input">
              <HudInput value={name} placeholder="留空自动命名" ariaLabel="存档名称" onChange={onName} />
            </span>
            <HudButton tone="action" block={false} style={{ ["--_h" as string]: "34px" }} onClick={() => onName(randomJourneyName(name))}>
              随机命名
            </HudButton>
          </HudField>
          <HudField className="ss-setup__field--wide" label="地图种子" sub="Seed" hint="留空则随机；须为非负整数。">
            <span className="ss-setup__input">
              <HudInput value={seed} placeholder="留空则随机" ariaLabel="地图种子" onChange={onSeed} />
            </span>
          </HudField>
          <div className="ss-setup__start-error">{error}</div>
          {error && <FeedbackLink />}
          <div className="ss-setup__dialog-actions">
            <HudButton tone="action" block={false} onClick={onCancel}>
              返回
            </HudButton>
            <HudButton tone="hero" block={false} disabled={busy} onClick={onConfirm}>
              开始游戏
            </HudButton>
          </div>
        </div>
      </HudFrame>
    </div>
  );
}

import { useState } from "react";
import { HudButton, HudField, HudFrame, HudInput, HudPortrait } from "../../ui";
import type { Officer } from "./data";

/**
 * 玩家资料浮窗（CommanderLobby.cs:303-335）。
 * 名称留空 = 右上角与后端都用当前指挥官的名字（journey.ts 的 playerName）。
 */
export function ProfileStep({
  player,
  avatar,
  officers,
  onCommit,
  onCancel,
}: {
  player: string;
  avatar: string;
  officers: Officer[];
  /** changed：这次有没有手动选头像（也可以选当前指挥官）。 */
  onCommit: (name: string, avatar: string, changed: boolean) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(player);
  const [draft, setDraft] = useState<string | null>(null);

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
      <HudFrame className="ss-setup__dialog-frame" title="玩家资料" meta="PROFILE">
        <div className="ss-setup__dialog-body">
          <div className="ss-setup__profile-editor">
            <HudField label="玩家名称" sub="Player name" hint="留空则用指挥官的名字。">
              <HudInput value={name} maxLength={64} placeholder="留空则使用指挥官的名字" ariaLabel="玩家名称" onChange={setName} />
            </HudField>
            <HudField label="玩家头像" sub="Avatar" hint="默认跟随所选指挥官；在这里选过之后不再变化。">
              <div className="ss-setup__avatars" role="radiogroup" aria-label="玩家头像">
                {officers.map((o) => (
                  <HudPortrait key={o.Id} src={`assets/commanders/${o.Id}_icon.png`} label={o.Name} selected={(draft ?? avatar) === o.Id} onClick={() => setDraft(o.Id)} />
                ))}
              </div>
            </HudField>
          </div>
          <div className="ss-setup__dialog-actions">
            <HudButton tone="hero" block={false} onClick={() => onCommit(name, draft ?? avatar, draft !== null)}>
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

import { makeStyles } from "@fluentui/react-components";
import { useState } from "react";
import { AssetImage, BlueAction, CommandSkin, GoldAction, NodeButton } from "../../ui";
import { TextBox } from "./TextBox";
import type { Officer } from "./data";

/**
 * 玩家资料浮窗 —— CommanderLobby.cs:303-335（ProfileClick / MarkAvatar / CommitDialog=profile）。
 * 与模式/难度窗共用 LobbyOverlay 外壳（BridgeWindow.xaml:445-446）。
 */
const useStyles = makeStyles({
  overlay: { position: "absolute", inset: 0, background: "rgba(1,6,12,0.686)", outline: "none" },
  panel: { position: "absolute", left: "50%", top: "50%", width: "700px", height: "500px", margin: "-250px 0 0 -350px", background: "#fc051021" },
  grid: { position: "absolute", inset: "23px 25px", display: "grid", gridTemplateRows: "auto 1fr 52px", minHeight: 0 },
  title: { marginBottom: "16px", textAlign: "center", fontSize: "25px", fontWeight: 700, color: "#eaf7ff" },
  /** BridgeWindow.xaml:461 PlayerEditor：Width 390，居中 */
  editor: { width: "390px", margin: "0 auto", alignSelf: "center", display: "flex", flexDirection: "column" },
  label: { fontSize: "14px", fontWeight: 600, color: "#d4e8f5" },
  choices: { display: "flex", flexWrap: "wrap", margin: "8px 0" },
  /** CommanderLobby.cs:307/313 —— NodeButton 模板不绑 Padding（BridgeWindow.xaml:49），只有 46×54 + 1px 边框 */
  avatar: { padding: 0 },
  /** CommanderLobby.cs:317 —— 从图片选择（WPF 走 OpenFileDialog，浏览器里没有对应端点） */
  pick: { alignSelf: "flex-start", height: "30px", width: "116px", padding: "0 4px", opacity: 0.55 },
  footer: { display: "flex", justifyContent: "flex-end", alignItems: "stretch", height: "38px" },
  gap: { width: "6px" },
});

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
  onCommit: (name: string, avatar: string) => void;
  onCancel: () => void;
}) {
  const s = useStyles();
  const [name, setName] = useState(player);
  const [draft, setDraft] = useState(avatar);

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
          <div className={s.title}>玩家资料</div>
          <div className={s.editor}>
            <span className={s.label}>玩家名称</span>
            <div style={{ margin: "6px 0 18px" }}>
              <TextBox value={name} height={32} maxLength={64} onChange={setName} ariaLabel="玩家名称" />
            </div>
            <span className={s.label}>玩家头像</span>
            <div className={s.choices}>
              {officers.map((o) => (
                <NodeButton
                  key={o.Id}
                  className={s.avatar}
                  aria-label={o.Name}
                  aria-pressed={draft === o.Id}
                  onClick={() => setDraft(o.Id)}
                  style={{ opacity: draft === o.Id ? 1 : 0.6 }}
                >
                  <AssetImage path={`assets/commanders/${o.Id}_icon.png`} alt={o.Name} style={{ width: "46px", height: "54px" }} />
                </NodeButton>
              ))}
            </div>
          </div>
          <div className={s.footer}>
            <GoldAction style={{ width: "160px", fontSize: "14.5px", fontWeight: 700 }} onClick={() => onCommit(name, draft)}>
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

import { Dialog, DialogBody, DialogContent, DialogSurface, Spinner, makeStyles } from "@fluentui/react-components";

/**
 * 生成中 —— BridgeWindow.xaml.cs:163-183 Generate() 的等待段：
 * LobbyHint 换成「群岛正在生成旅程…」、OfficerPage.IsEnabled=false（模态遮罩），
 * 期间窗口关不掉（BridgeWindow.xaml.cs:41 generating 时 Cancel=true），直到 /api/journeys 返回旅程编号；
 * 失败走 ShowNotice("生成失败")（BridgeWindow.xaml.cs:181）。
 */
const useStyles = makeStyles({
  surface: {
    /** OverlayPanel.cs:16-18 —— 背景 #06121F，Margin 18；这里是一扇固定宽度的小窗。 */
    width: "420px",
    maxWidth: "calc(100vw - 36px)",
    background: "var(--ss-overlay-surface)",
    border: "none",
    borderRadius: 0,
    boxShadow: "none",
  },
  body: {
    display: "flex",
    flexDirection: "column",
    alignItems: "center",
    gap: "14px",
    margin: "22px 18px",
    color: "var(--ss-overlay-title-fg)",
  },
  /** CommanderLobby.cs:169 的 LobbyHint 文案：13.5 / #B5CEE0 */
  hint: { fontSize: "14px", lineHeight: 1.5, textAlign: "center", color: "#b5cee0" },
});

export function BusyModal({ open, hint }: { open: boolean; hint: string }) {
  const s = useStyles();
  return (
    <Dialog open={open} modalType="alert" onOpenChange={() => undefined}>
      <DialogSurface className={s.surface} aria-label="生成旅程">
        <DialogBody>
          <DialogContent className={s.body}>
            <Spinner size="large" />
            <div className={s.hint}>{hint}</div>
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

import { Dialog, DialogBody, DialogContent, DialogSurface, Spinner, makeStyles } from "@fluentui/react-components";
import { HudPanel, HudProvider } from "../../ui";

/**
 * 生成中 —— BridgeWindow.xaml.cs:163-183 Generate() 的等待段：
 * 模态遮罩（期间页面不可操作、Esc 也关不掉），直到 /api/journeys 返回旅程编号；
 * 失败走 showNotice("生成失败")。
 */
const useStyles = makeStyles({
  surface: {
    width: "fit-content",
    maxWidth: "calc(100vw - 36px)",
    padding: 0,
    border: "none",
    borderRadius: 0,
    background: "transparent",
    boxShadow: "none",
  },
  body: { padding: 0 },
  content: { padding: 0, margin: 0 },
});

export function BusyModal({ open, hint }: { open: boolean; hint: string }) {
  const s = useStyles();
  return (
    <Dialog open={open} modalType="alert" onOpenChange={() => undefined}>
      <DialogSurface className={s.surface} aria-label="生成旅程">
        <DialogBody className={s.body}>
          <DialogContent className={s.content}>
            <HudProvider>
              <HudPanel className="ss-setup-busy">
                <Spinner size="large" />
                <div className="ss-setup-busy__hint">{hint}</div>
              </HudPanel>
            </HudProvider>
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

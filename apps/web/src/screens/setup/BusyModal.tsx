import { Dialog, DialogBody, DialogContent, DialogSurface, Spinner, makeStyles } from "@fluentui/react-components";
import { useEffect, useState } from "react";
import { HudFrame, HudProvider } from "../../ui";

/**
 * 生成中 —— BridgeWindow.xaml.cs:163-183 Generate() 的等待段：
 * 模态遮罩（期间页面不可操作、Esc 也关不掉），直到 /api/journeys 返回旅程编号；
 * 失败走 showNotice("生成失败")。
 */

/**
 * 等待日志。后端只有一次 POST，中间的行不对应真实进度，只是把等待时间填满
 * （"适当加一些日志显得专业"）—— 真正有依据的只有首行（请求已提交）与计时。
 */
const STEPS = ["校验指挥官与难度配置", "生成群岛种子与星图拓扑", "写入服务器文件与存档结构", "等待后端确认旅程编号"];
const STEP_MS = 450;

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
  /** elapsed = 已经等了多久；stamps = 每行日志出现时的耗时（秒）。 */
  const [log, setLog] = useState({ elapsed: 0, stamps: [0] });
  useEffect(() => {
    if (!open) return;
    const start = performance.now();
    setLog({ elapsed: 0, stamps: [0] });
    const timer = window.setInterval(() => {
      const elapsed = performance.now() - start;
      setLog((prev) => {
        const due = Math.min(STEPS.length, 1 + Math.floor(elapsed / STEP_MS));
        const stamps = prev.stamps.length >= due ? prev.stamps : [...prev.stamps, ...Array.from({ length: due - prev.stamps.length }, () => elapsed)];
        return { elapsed, stamps };
      });
    }, 100);
    return () => window.clearInterval(timer);
  }, [open]);

  return (
    <Dialog open={open} modalType="alert" onOpenChange={() => undefined}>
      <DialogSurface className={s.surface} aria-label="生成旅程">
        <DialogBody className={s.body}>
          <DialogContent className={s.content}>
            <HudProvider>
              <HudFrame className="ss-setup-busy" title="生成旅程" meta="GENERATE">
                <div className="ss-setup-busy__head">
                  <Spinner size="tiny" />
                  <span className="ss-setup-busy__hint">{hint}</span>
                  <span className="ss-setup-busy__clock">{(log.elapsed / 1000).toFixed(1)}s</span>
                </div>
                <div className="ss-setup-busy__bar" aria-hidden="true">
                  <span />
                </div>
                <ol className="ss-setup-busy__log">
                  {log.stamps.map((at, i) => (
                    <li key={STEPS[i]} data-current={i === log.stamps.length - 1 ? "" : undefined}>
                      <span className="ss-setup-busy__stamp">{(at / 1000).toFixed(1)}s</span>
                      {STEPS[i]}
                    </li>
                  ))}
                </ol>
              </HudFrame>
            </HudProvider>
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

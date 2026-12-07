import { makeStyles } from "@fluentui/react-components";
import { BlueAction, overlay } from "../../ui";

/**
 * OverlayPanel.ShowNotice（BridgeWindow 的嵌套类）—— 一句提示一扇浮窗。
 * 同句已在栈顶就不再叠一扇（OverlayPanel.cs:60-61）；正文 16px（与 ui/notify.tsx 同一条）。
 */
const useStyles = makeStyles({
  root: { display: "flex", flexDirection: "column", gap: "10px", height: "100%", boxSizing: "border-box" },
  text: { flex: 1, overflow: "auto", fontSize: "16px", color: "aliceblue", whiteSpace: "pre-wrap", lineHeight: 1.55 },
  bar: { display: "flex", justifyContent: "flex-end", gap: "6px" },
});

function NoticeBody({ message, onClose }: { message: string; onClose: () => void }) {
  const s = useStyles();
  return (
    <div className={s.root}>
      <div className={s.text}>{message}</div>
      <div className={s.bar}>
        <BlueAction onClick={onClose}>确定</BlueAction>
      </div>
    </div>
  );
}

export function announce(title: string, message: string): void {
  if (!message.trim() || overlay.topPayload() === message) return;
  overlay.push({
    title,
    payload: message,
    width: 480,
    height: 220,
    render: (handle) => <NoticeBody message={message} onClose={handle.close} />,
  });
}

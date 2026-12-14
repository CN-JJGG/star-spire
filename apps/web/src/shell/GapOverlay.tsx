import { makeStyles } from "@fluentui/react-components";
import { useGaps } from "../diag";

/**
 * 缺口条：一旦有缺口就贴在左下角，红底，列出前几条。
 * 它不是"错误提示"，是**验收工具**——截图里没有它才说明这一屏真的迁完了。
 */
const useStyles = makeStyles({
  dock: {
    position: "fixed", left: "8px", bottom: "8px", zIndex: 2147483000,
    maxWidth: "min(720px, 60vw)", padding: "8px 10px", borderRadius: "4px",
    background: "rgba(120, 16, 16, .92)", border: "1px solid #FF6B6B",
    color: "#FFE9E9", fontFamily: "var(--ss-font-code)", fontSize: "var(--ss-type-compact)",
    lineHeight: "16px", pointerEvents: "none", whiteSpace: "pre-wrap",
  },
  head: { fontWeight: 700, marginBottom: "4px", color: "#FFB4B4" },
});

export function GapOverlay() {
  const s = useStyles();
  const gaps = useGaps();
  if (gaps.length === 0) return null;
  const shown = gaps.slice(0, 4);
  return (
    <div className={s.dock} data-gaps={gaps.length}>
      <div className={s.head}>缺少资源 {gaps.length} 项</div>
      {shown.map((g) => (
        <div key={g.kind + g.where + g.expected}>
          · [{g.kind}] {g.where} → 期望 {g.expected}{g.got ? `，实际 ${g.got}` : ""}
        </div>
      ))}
      {gaps.length > shown.length ? <div>· 还有 {gaps.length - shown.length} 条，见控制台</div> : null}
    </div>
  );
}

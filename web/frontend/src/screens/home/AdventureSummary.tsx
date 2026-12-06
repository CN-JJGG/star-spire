import { useState } from "react";
import { Button } from "../../ui/Button";
import { Sheet } from "../../ui/Sheet";
import { useSession } from "../../session/store";
import { useLang } from "../../i18n";
import "./overlays.css";

/**
 * 冒险完成总结 —— 移植 slay_command_ui.py:1617-1626 的「冒险完成」弹窗。
 *
 * 正文是 route 帧的 summary，也就是 slay_expedition.summary(s, ctx)（slay_expedition.py:1004-1015）
 * 的原文：旅程结算标题、累计获得军费、普通/高危/BOSS 关卡与军需补给点/信号点/小贩站的计数、
 * 获得军需品/单位/升级。前端不重算任何数字 —— route 帧的 chart 只有当前星区（route_view.py:97
 * 按 act 过滤），拿它累加会少算别的星区，所以以前只显示「当前军费/持有遗物/持有物资」。
 *
 * 触发与去重：弹不弹由后端判（session.py 的 route emit：adventureMode + 旅程已载入 + 没有前沿节点
 * + 没有待领的战中补给），与 Kivy 同一组事实，这里只看 summary 有没有内容；
 * 「同一局只弹一次」按 runName 记（= Kivy 的 manager.slay_results_run，slay_command_ui.py:1620）。
 * 文案：本轮可改范围不含 i18n 词条表，先用行内双语，与 App.tsx 的 L() 同一写法。
 */

/** summary() 的一行是「标签: 值」（slay_expedition.py:1013-1015）；军费行是「累计获得军费：N」。 */
function split(line: string): [string, string] | null {
  const at = line.search(/[:：]/);
  return at < 0 ? null : [line.slice(0, at), line.slice(at + 1).trim()];
}

export function AdventureSummary() {
  const lang = useLang();
  const route = useSession().route;
  const [dismissed, setDismissed] = useState<string | null>(null);
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);

  const body = route?.summary ?? "";
  const run = route?.runName ?? "";
  if (!body || dismissed === run) return null;

  // 首行是 summary() 自己的小标题（「旅程结算」），与 Kivy 的弹窗标题并列显示，原样保留。
  const [head, ...rows] = body.split("\n");
  return (
    <Sheet onClose={() => setDismissed(run)} label={L("冒险完成", "Adventure Complete")}>
      <div className="summary">
        <h2 className="summary__title">{L("冒险完成", "Adventure Complete")}</h2>
        {run ? <p className="summary__run">{run}</p> : null}
        {head ? <p className="summary__run">{head}</p> : null}
        <dl className="summary__stats">
          {rows.map((line, index) => {
            const cells = split(line);
            return (
              <div key={index}>
                <dt>{cells ? cells[0] : line}</dt>
                {cells ? <dd>{cells[1]}</dd> : null}
              </div>
            );
          })}
        </dl>
        <div className="summary__actions">
          <Button onClick={() => setDismissed(run)}>{L("关闭", "Close")}</Button>
        </div>
      </div>
    </Sheet>
  );
}

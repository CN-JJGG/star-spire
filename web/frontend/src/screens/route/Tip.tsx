import { useState, type FocusEvent, type MouseEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import "./tip.css";

/**
 * Kivy ServerToolTip 的等价物（kvui.py:263-268：MDTooltip 子类，markup=True）。
 * 用例见 slay_command_ui.TechButton（:100-125，[b]名称[/b] + 状态 + 说明）与
 * slay_commander_ui.SupplyIcon（:149-186，[b]名称[/b] + 说明）。
 *
 * 原生 title 只吃纯文本、也不保证多行，所以这几处 tooltip 换成这张卡片：内容由调用方按
 * Kivy 的 markup 拼（`<b>` 就是 `[b]`，换行照旧写 \n），位置按触发器矩形算 fixed 坐标
 * —— 星图舞台是 transform: scale，定位在节点内部会被一起缩放、还会被滚动容器裁掉。
 */
const GAP = 10;
const EDGE = 12;
/** Kivy SupplyIcon 的宽度上限（slay_commander_ui.py:178 的 min(dp(440), Window.width-dp(24))）。 */
const MAX_WIDTH = 320;

export interface TipHandlers {
  onMouseEnter: (event: MouseEvent<HTMLElement>) => void;
  onMouseLeave: () => void;
  onFocus: (event: FocusEvent<HTMLElement>) => void;
  onBlur: () => void;
}

export function useTip() {
  const [tip, setTip] = useState<{ content: ReactNode; left: number; top: number } | null>(null);

  const show = (element: HTMLElement, content: ReactNode) => {
    const rect = element.getBoundingClientRect();
    const half = Math.min(MAX_WIDTH, window.innerWidth - EDGE * 2) / 2;
    setTip({
      content,
      // 左右各留 EDGE：贴边的节点也能读全，最多挪半张卡片。
      left: Math.min(Math.max(rect.left + rect.width / 2, half + EDGE), window.innerWidth - half - EDGE),
      top: rect.top - GAP,
    });
  };

  /** 每个触发器一份内容；同一屏里多处共用一次 useTip()，不必为每个节点建一份状态。 */
  const bind = (content: ReactNode): TipHandlers => ({
    onMouseEnter: (event) => show(event.currentTarget, content),
    onMouseLeave: () => setTip(null),
    onFocus: (event) => show(event.currentTarget, content),
    onBlur: () => setTip(null),
  });

  const card = tip
    ? createPortal(
        <div className="tip sc2-panel" role="tooltip" style={{ left: tip.left, top: tip.top, maxWidth: MAX_WIDTH }}>
          {tip.content}
        </div>,
        document.body,
      )
    : null;

  // 点击类提示（锁定节点给原因）复用同一张卡片：位置随触发器，离开即收。
  return { bind, card, show };
}

import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import "./ui.css";

/** 模态层选择器：Sheet、命令帮助、设置保留确认。App 的模态判定与焦点陷阱共用同一份。 */
export const MODAL_LAYER = ".sheet, .console__overlay, .settings__confirm";

/**
 * 全屏遮罩层。Kivy 侧同类弹窗是 Popup(overlay .78 不透明)；这里保持一致：
 * 点遮罩或按 Esc 关闭，面板本身铺满可用区域（各屏自己控制内部滚动）。
 */
export function Sheet({ onClose, children, label }: { onClose: () => void; children: ReactNode; label?: string }) {
  // 顶层按绘制顺序判定：DOM 里最后一个模态层。挂载序会把「先挂载、后绘制」的总结判成下层
  // （总结在 App 末尾渲染），Esc 就会关掉它下面的面板。
  const root = useRef<HTMLDivElement>(null);

  // 关闭后焦点回原处：挂载时记下 activeElement，卸载时还原 —— Esc、点遮罩、点面板里的关闭都走这条
  // （App 的焦点陷阱只管「Tab 留在窗内」，不再兼管还原）。
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    return () => opener?.focus?.();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const layers = document.querySelectorAll<HTMLElement>(MODAL_LAYER);
      // 帮助/确认画在 Sheet 之上时先关它们（它们自己处理 Esc）；本层不是最上面就不动。
      if (layers[layers.length - 1] !== root.current) return;
      e.preventDefault();
      onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="sheet" ref={root} role="dialog" aria-modal="true" aria-label={label}>
      {/* 遮罩只服务鼠标：无障碍树上标 presentation，键盘等价物是上面的 Esc。
          换成铺满的 <button aria-label="关闭"> 会在正文之前多一个 Tab 停靠点，
          与 App 的焦点陷阱对不上（它只收模态层里的元素，且打开时把焦点送进来）。 */}
      <div className="sheet__backdrop" role="presentation" onClick={onClose} />
      <div className="sheet__body">{children}</div>
    </div>
  );
}

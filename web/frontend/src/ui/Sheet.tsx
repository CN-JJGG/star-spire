import { useEffect } from "react";
import type { ReactNode } from "react";
import "./ui.css";

/**
 * 全屏遮罩层。Kivy 侧同类弹窗是 Popup(overlay .78 不透明)；这里保持一致：
 * 点遮罩或按 Esc 关闭，面板本身铺满可用区域（各屏自己控制内部滚动）。
 */
export function Sheet({ onClose, children, label }: { onClose: () => void; children: ReactNode; label?: string }) {
  // 关闭后焦点回原处：挂载时记下 activeElement，卸载时还原 —— Esc、点遮罩、点面板里的关闭都走这条
  // （App 的焦点陷阱只管「Tab 留在窗内」，不再兼管还原）。
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    return () => opener?.focus?.();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label={label}>
      {/* 遮罩只服务鼠标：无障碍树上标 presentation，键盘等价物是上面的 Esc。
          换成铺满的 <button aria-label="关闭"> 会在正文之前多一个 Tab 停靠点，
          与 App 按 .sheet__body 循环的焦点陷阱对不上（陷阱只收面板里的元素）。 */}
      <div className="sheet__backdrop" role="presentation" onClick={onClose} />
      <div className="sheet__body">{children}</div>
    </div>
  );
}

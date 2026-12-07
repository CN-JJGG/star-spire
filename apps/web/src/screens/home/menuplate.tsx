/**
 * MenuPlate.cs:13-50 —— 斜切战役框：六顶点路径 + 主/次渐变面 + 描边 / 唇线 / 阴影三条线。
 * WPF 的 OnRender 在浏览器里就是一层 clip-path 叠图 + 两条 1px 横线；
 * 斜角只随高度走（MenuPlate.cs:6：按钮长高时斜角尺寸固定），其余坐标用百分比跟着盒子走。
 */
import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";

/** MenuPlate.cs:17 —— cut = Math.Clamp(h*.15,5,11) */
export const cutOf = (height: number): number => Math.min(Math.max(height * 0.15, 5), 11);

/** MenuPlate.cs:20-25 —— 上 1 / 下 1 / 左右 2 的内缩，与六个顶点逐一对应。 */
const shapeOf = (cut: number): string =>
  `polygon(${cut}px 1px, calc(100% - 2px) 1px, calc(100% - 2px) calc(100% - ${cut + 1}px), ` +
  `calc(100% - ${cut + 2}px) calc(100% - 1px), 2px calc(100% - 1px), 2px ${cut + 1}px)`;

/** MenuPlate.cs:33-39 —— 主 / 次两套面与线。 */
export const PLATE_SKIN = {
  primary: { face: ["#304E63", "#182F43", "#102334"], rim: "#7291A3", lip: "#577D93" },
  secondary: { face: ["#1D3344", "#102231", "#0C1926"], rim: "#3C5566", lip: "#344E60" },
} as const;
/** MenuPlate.cs:30 */
export const PLATE_SHADOW = "#081521";

export function MenuPlate({
  primary = false,
  style,
}: {
  primary?: boolean;
  style?: CSSProperties;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  // MenuPlate.cs:15 —— 画之前先知道 ActualWidth / ActualHeight
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () => {
      const rect = element.getBoundingClientRect();
      setBox({ w: rect.width, h: rect.height });
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const { w, h } = box;
  const skin = primary ? PLATE_SKIN.primary : PLATE_SKIN.secondary;
  const shell: CSSProperties = { ...style, background: skin.rim /* MenuPlate.cs:28 的 Pen 描边 */ };
  if (w < 24 || h < 14) return <div ref={ref} aria-hidden="true" style={shell} />; // MenuPlate.cs:16
  const cut = cutOf(h);
  /** MenuPlate.cs:41 —— StartPoint(.2,0) → EndPoint(.45,1)，按宽高换算成 CSS 角度 */
  const angle = (Math.atan2(w * 0.25, -h) * 180) / Math.PI;
  return (
    <div ref={ref} aria-hidden="true" style={{ ...shell, clipPath: shapeOf(cut) }}>
      <div
        style={{
          position: "absolute",
          inset: "1px",
          background: `linear-gradient(${angle}deg, ${skin.face[0]} 0%, ${skin.face[1]} 48%, ${skin.face[2]} 100%)`,
        }}
      />
      {/* MenuPlate.cs:29 —— Lip：(cut+2,3) → (w-4,3) */}
      <div style={{ position: "absolute", top: 3, left: cut + 2, right: 4, height: 1, background: skin.lip }} />
      {/* MenuPlate.cs:30 —— Shadow：(5,h-3) → (w-cut-3,h-3) */}
      <div style={{ position: "absolute", bottom: 3, left: 5, right: cut + 3, height: 1, background: PLATE_SHADOW }} />
    </div>
  );
}

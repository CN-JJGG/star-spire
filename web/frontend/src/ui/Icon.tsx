import { useState } from "react";
import "./ui.css";

/**
 * 图标一律走后端静态路由 /assets/icons/<name>（与 Kivy 用同一批 SC2 贴图）。
 * 文件缺失时退回落字符 —— 帧里的图标名可能指向不存在的文件，不能显示破图。
 */
export function Icon({ name, size = 32, frame = false, alt = "" }: {
  name: string | null; size?: number; frame?: boolean; alt?: string;
}) {
  const [broken, setBroken] = useState(false);
  const src = name && !broken
    ? (name.startsWith("/") || name.startsWith("http") ? name : `/assets/icons/${name}`)
    : null;
  return (
    <span className={`icon-frame${frame ? " icon-frame--on" : ""}`} style={{ width: size, height: size }}>
      {src
        ? <img className="icon" src={src} alt={alt} draggable={false} onError={() => setBroken(true)} />
        : <span aria-hidden style={{ display: "block", textAlign: "center", lineHeight: `${size}px`, color: "var(--muted)" }}>◆</span>}
    </span>
  );
}

import type { CSSProperties, ReactNode } from "react";
import "./ui.css";

export function Panel({ children, variant = "default", className = "", style }: {
  children?: ReactNode; variant?: "default" | "flat" | "accent"; className?: string; style?: CSSProperties;
}) {
  return <div className={`panel panel--${variant} ${className}`} style={style}>{children}</div>;
}

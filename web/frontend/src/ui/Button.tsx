import type { ButtonHTMLAttributes } from "react";
import "./ui.css";

export function Button({ variant = "default", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "primary" | "link";
}) {
  // Kivy 的 slay_primary/slay_active 走 accent 边 + 0.9 发光条；这里用 is-active 表达（sc2.css）。
  const active = variant === "primary" ? " is-active" : "";
  return (
    <button className={`btn btn--${variant} sc2-btn${variant === "link" ? " sc2-btn--link" : active} ${className}`} {...rest}>
      {rest.children}
      <span className="sc2-btn__glow" aria-hidden />
    </button>
  );
}

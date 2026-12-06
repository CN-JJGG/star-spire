import type { ButtonHTMLAttributes } from "react";
import "./ui.css";

export function Button({ variant = "default", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "primary" | "link";
}) {
  return <button className={`btn btn--${variant} ${className}`} {...rest} />;
}

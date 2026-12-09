import type { CSSProperties } from "react";

/*
 * 军备库自己的排版件只剩这一件：单位说明的三段式排版（简介 / 台词 / 定位）。
 * 品质色、品质名、图标路径与图标框都改用共用层 ui/commander（theme.ts / kit.tsx），
 * 这里不再各留一份。
 */

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/**
 * Bag.cs:61-78 —— AppendUnitInlines：说明最后一行以「定位：」开头就按三段排版
 * （简介 / 台词 / 定位），卡片用 compact 形态省掉台词。
 */
export function UnitDetail({
  detail,
  size,
  compact = false,
  lineHeight,
}: {
  detail?: string | null;
  size: number;
  compact?: boolean;
  lineHeight?: number | string;
}) {
  if (!detail) return null;
  const lines = detail.split("\n");
  const structured = lines.length >= 3 && (lines.at(-1) ?? "").startsWith("定位：");
  const small = Math.max(11.5, size - 0.5); // Bag.cs:73-77
  if (!structured) {
    return (
      <span style={{ display: "block", whiteSpace: "pre-wrap", fontSize: size, lineHeight, color: "var(--ck-fg)" }}>
        {detail}
      </span>
    );
  }
  const role = (lines.at(-1) ?? "").slice("定位：".length);
  return (
    <span style={{ display: "block", whiteSpace: "pre-wrap", lineHeight }}>
      <span style={{ fontSize: size, color: "var(--ck-fg)" }}>{lines[0]}</span>
      {!compact && (
        <>
          <br />
          <span style={vars({ fontSize: small, fontStyle: "italic", color: "var(--ck-gold)" })}>{lines.slice(1, -1).join("\n")}</span>
        </>
      )}
      <br />
      <span style={vars({ fontSize: small, fontWeight: 600, color: "var(--ck-accent)" })}>定位：</span>
      <span style={vars({ fontSize: small, fontWeight: 600, color: "var(--ck-fg)" })}>{role}</span>
    </span>
  );
}

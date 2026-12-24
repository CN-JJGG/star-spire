import type { CSSProperties } from "react";

/*
 * 军备库自己的排版件只剩这一件：单位说明的三段式排版（简介 / 台词 / 定位）。
 * 品质色、品质名、图标路径与图标框都改用共用层 ui/commander（theme.ts / kit.tsx），
 * 这里不再各留一份。
 */

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/**
 * Bag.cs:61-78 —— AppendUnitInlines：含「定位：」行时按结构排版
 * （简介 / 可选语录 / 定位 / 可选附加说明），卡片用 compact 形态省掉语录与附加行。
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
  const lines = detail.split("\n").map((line) => line.trim()).filter(Boolean);
  const roleIndex = lines.findIndex((line) => line.startsWith("定位："));
  const small = Math.max(13, size - 1); // Bag.cs:73-77
  if (roleIndex <= 0) {
    return (
      <span style={{ display: "block", whiteSpace: "pre-wrap", fontSize: size, lineHeight, color: "var(--ck-fg)" }}>
        {detail}
      </span>
    );
  }
  const head = lines.slice(0, roleIndex);
  const quote = head.length >= 2 && head.at(-1)?.startsWith("“") ? head.at(-1) : undefined;
  const intro = (quote ? head.slice(0, -1) : head).join("\n");
  const role = lines[roleIndex].slice("定位：".length).trim();
  const extra = lines.slice(roleIndex + 1).join("\n");
  return (
    <span style={{ display: "block", whiteSpace: "pre-wrap", lineHeight }}>
      <span style={{ fontSize: size, color: "var(--ck-fg)" }}>{intro}</span>
      {!compact && quote && (
        <>
          <br />
          <span style={vars({ fontSize: small, fontStyle: "italic", color: "var(--ck-gold)" })}>{quote}</span>
        </>
      )}
      <br />
      <span style={vars({ fontSize: small, fontWeight: 600, color: "var(--ck-accent)" })}>定位：</span>
      <span style={vars({ fontSize: small, fontWeight: 600, color: "var(--ck-fg)" })}>{role}</span>
      {!compact && extra && (
        <>
          <br />
          <span style={vars({ fontSize: small, color: "var(--ck-muted, var(--ck-fg))" })}>{extra}</span>
        </>
      )}
    </span>
  );
}

/**
 * 活体装饰层：腔顶黏液、囊内骨肋与血管、孢子囊的血管、DNA 梯。
 * 全部是纯装饰（aria-hidden、不拦鼠标），颜色与动效只在 primal.css 里用 --ck-* 令牌写。
 */
import type { CSSProperties } from "react";

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/** 腔顶垂下来的黏液：一排会慢慢拉长再缩回去的液滴。 */
export function Drips() {
  const xs = [70, 190, 330, 470, 620, 770, 910, 1050, 1160];
  return (
    <svg className="pm-drips" viewBox="0 0 1200 22" preserveAspectRatio="none" aria-hidden>
      {xs.map((x, i) => (
        <path
          key={x}
          className="pm-drip"
          style={vars({ "--pm-i": i })}
          d={`M ${x - 8} 0 Q ${x} ${16 + (i % 3) * 5} ${x + 8} 0 Z`}
        />
      ))}
    </svg>
  );
}

/** 培养囊里的骨肋：左右各五根真正的骨头（根粗梢细），朝标本弯进去 —— 标本是装在肋骨里的。 */
export function Ribs() {
  return (
    <svg className="pm-ribs" viewBox="0 0 600 400" preserveAspectRatio="none" aria-hidden>
      {[0, 1, 2, 3, 4].map((i) => {
        const y = 46 + i * 76;
        const tip = 140 - i * 10; // 越往下越短：肋骨是从囊壁长出来的，不是一排等长的装饰
        const k = tip / 140;
        const bone = (flip: boolean) => {
          const x = (v: number) => (flip ? 600 - v : v);
          return (
            <>
              <path
                className="pm-rib"
                d={`M ${x(0)} ${y - 9} C ${x(46 * k)} ${y - 40}, ${x(96 * k)} ${y - 32}, ${x(tip)} ${y + 2} L ${x(tip - 4)} ${y + 9} C ${x(94 * k)} ${y - 18}, ${x(46 * k)} ${y - 22}, ${x(0)} ${y + 9} Z`}
              />
              <path className="pm-rib-knob" d={`M ${x(tip - 6)} ${y + 5} a 6 6 0 1 0 12 0 a 6 6 0 1 0 -12 0 Z`} />
            </>
          );
        };
        return (
          <g key={i}>
            {bone(false)}
            {bone(true)}
          </g>
        );
      })}
    </svg>
  );
}

/** 囊壁上的血管：实线打底 + 一层流动的高光，从四角往里长。 */
export function SacVeins() {
  const d =
    "M 0 0 C 46 64, 80 96, 132 116 M 62 72 C 96 84, 116 106, 136 148 M 0 400 C 54 360, 96 340, 140 330 M 96 118 C 118 132, 128 158, 126 190";
  const e =
    "M 600 0 C 554 64, 520 96, 468 116 M 538 72 C 504 84, 484 106, 464 148 M 600 400 C 546 360, 504 340, 460 330 M 504 118 C 482 132, 472 158, 474 190";
  return (
    <svg className="pm-veins" viewBox="0 0 600 400" preserveAspectRatio="none" aria-hidden>
      <path className="pm-vein-base" d={d} />
      <path className="pm-vein" d={d} />
      <path className="pm-vein-base" d={e} />
      <path className="pm-vein" d={e} />
    </svg>
  );
}

/** 孢子囊的那条血管：上下贯通，液流沿着它走。 */
export function PodVein() {
  return (
    <svg className="pm-pod-vein" viewBox="0 0 22 400" preserveAspectRatio="none" aria-hidden>
      <path className="pm-vein-base" d="M 11 0 C 3 60, 19 120, 11 180 S 3 300, 11 400" />
      <path className="pm-vein-path" d="M 11 0 C 3 60, 19 120, 11 180 S 3 300, 11 400" />
    </svg>
  );
}

/** DNA 梯：两股序列 + 每列一根横档；46×46 的基因格由调用方用网格摆在横档上。 */
export function DnaLadder({ rows }: { rows: number }) {
  const two = rows >= 2;
  return (
    <svg className="pm-dna-svg" viewBox="0 0 262 120" preserveAspectRatio="none" aria-hidden>
      {two ? (
        <>
          <path className="pm-strand-base" d="M 0 30 C 45 0, 90 60, 135 30 S 225 60, 262 30" />
          <path className="pm-strand" d="M 0 30 C 45 0, 90 60, 135 30 S 225 60, 262 30" />
          <path className="pm-strand-base" d="M 0 90 C 45 120, 90 60, 135 90 S 225 60, 262 90" />
          <path className="pm-strand pm-strand-b" d="M 0 90 C 45 120, 90 60, 135 90 S 225 60, 262 90" />
        </>
      ) : (
        <>
          <path className="pm-strand-base" d="M 0 60 C 45 20, 90 100, 135 60 S 225 100, 262 60" />
          <path className="pm-strand" d="M 0 60 C 45 20, 90 100, 135 60 S 225 100, 262 60" />
        </>
      )}
      {[0, 1, 2, 3, 4].map((i) => (
        <path key={i} className="pm-rung" d={`M ${23 + i * 54} ${two ? 52 : 40} L ${23 + i * 54} ${two ? 68 : 80}`} />
      ))}
    </svg>
  );
}

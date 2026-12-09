/**
 * 活体装饰层：腔顶黏液、囊内骨肋与血管、孢子囊的血管、DNA 梯。
 * 全部是纯装饰（aria-hidden、不拦鼠标），颜色与动效只在 primal.css 里用 --ck-* 令牌写。
 * 异虫的语言：非对称 —— 黏液疏密不均、右侧肋骨比左侧短、血管只从左上与右下两个角长出来，不左右镜像。
 */
import type { CSSProperties } from "react";

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/** 腔顶垂下来的黏液：粗细长短都不同的一排液滴，密的一侧在左。 */
export function Drips() {
  const drops: [x: number, half: number, len: number][] = [
    [58, 10, 21],
    [150, 6, 14],
    [212, 8, 18],
    [340, 5, 12],
    [520, 12, 22],
    [608, 6, 15],
    [702, 9, 19],
    [930, 5, 13],
    [1012, 11, 20],
    [1170, 7, 16],
  ];
  return (
    <svg className="pm-drips" viewBox="0 0 1200 22" preserveAspectRatio="none" aria-hidden>
      {drops.map(([x, half, len], i) => (
        <path key={x} className="pm-drip" style={vars({ "--pm-i": i })} d={`M ${x - half} 0 Q ${x} ${len} ${x + half} 0 Z`} />
      ))}
    </svg>
  );
}

/** 培养囊里的骨肋：左侧五根长骨、右侧四根短骨（不镜像），朝标本弯进去 —— 标本是装在肋骨里的。 */
export function Ribs() {
  const bone = (y: number, tip: number, flip: boolean) => {
    const k = tip / 140;
    const x = (v: number) => (flip ? 600 - v : v);
    return (
      <>
        <path
          className={flip ? "pm-rib pm-rib-thin" : "pm-rib"}
          d={`M ${x(0)} ${y - 9} C ${x(46 * k)} ${y - 40}, ${x(96 * k)} ${y - 32}, ${x(tip)} ${y + 2} L ${x(tip - 4)} ${y + 9} C ${x(94 * k)} ${y - 18}, ${x(46 * k)} ${y - 22}, ${x(0)} ${y + 9} Z`}
        />
        <path className={flip ? "pm-rib-knob pm-rib-thin" : "pm-rib-knob"} d={`M ${x(tip - 6)} ${y + 5} a 6 6 0 1 0 12 0 a 6 6 0 1 0 -12 0 Z`} />
      </>
    );
  };
  return (
    <svg className="pm-ribs" viewBox="0 0 600 400" preserveAspectRatio="none" aria-hidden>
      {[0, 1, 2, 3, 4].map((i) => (
        <g key={"l" + i}>{bone(46 + i * 76, 140 - i * 10, false)}</g>
      ))}
      {[0, 1, 2, 3].map((i) => (
        <g key={"r" + i}>{bone(86 + i * 88, (140 - i * 10) * 0.42, true)}</g>
      ))}
    </svg>
  );
}

/** 囊壁上的血管：实线打底 + 一层流动的高光，只从左上角与右下角往里长（对角，不镜像）。 */
export function SacVeins() {
  const topLeft =
    "M 0 0 C 46 64, 80 96, 132 116 M 62 72 C 96 84, 116 106, 136 148 M 96 118 C 118 132, 128 158, 126 190";
  const bottomRight =
    "M 600 400 C 540 356, 500 338, 452 326 M 520 352 C 494 340, 474 322, 462 296 M 470 330 C 452 344, 440 362, 436 384";
  return (
    <svg className="pm-veins" viewBox="0 0 600 400" preserveAspectRatio="none" aria-hidden>
      <path className="pm-vein-base" d={topLeft} />
      <path className="pm-vein" d={topLeft} />
      <path className="pm-vein-base" d={bottomRight} />
      <path className="pm-vein pm-vein-slow" d={bottomRight} />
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

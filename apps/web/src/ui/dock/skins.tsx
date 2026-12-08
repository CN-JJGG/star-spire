import type { ReactNode } from "react";
import { Hatch } from "../monohud";
import "./skins.css";

/**
 * 底栏六套皮肤（ui/dock.tsx 用）—— 一个指挥官一条，一眼能认出是谁的导航条。
 *
 * 只管造型与装饰：尺寸、命中区、序号位置、选中态语义在 dock.css 里六套共用，
 * 这里换的只有三样 —— 外框两端的「耳」（DockCap）、钮与钮之间的分隔图形（DockSep）、
 * 按钮底板上的纹样（DockBtnArt）。全是矢量，1x 与 DPR 1.6 下都清晰。
 * 颜色一律走 --_art：常态是主题色淡染，悬停是主题色，选中是压在主题色上的字色。
 */

export type DockSkin = "terran" | "zerg" | "protoss" | "dominion" | "infested" | "primal";

const SKIN_OF: Record<string, DockSkin> = {
  raynor: "terran",
  kerrigan: "zerg",
  artanis: "protoss",
  mengsk: "dominion",
  stukov: "infested",
  dehaka: "primal",
};

/** 指挥官 → 皮肤；认不出来（以后新加的指挥官）返回 null，底栏退回中性的 monohud 原样。 */
export const skinOf = (commander: string): DockSkin | null => SKIN_OF[commander] ?? null;

const S = { fill: "none", stroke: "var(--_art)", strokeWidth: 1.6, strokeLinecap: "round" } as const;
const F = { fill: "var(--_art)", stroke: "none" } as const;

/** 外框两端的「耳」：26×42，盖住最外侧那对分隔条的位置（布局不变）。 */
const CAP: Record<DockSkin, ReactNode> = {
  /* 装甲铆钉 + 斜纹 */
  terran: (
    <>
      <path d="M1.5 1.5h23v39h-23z" {...S} />
      <path d="M4 34 22 9M4 22 14 7M12 35 22 21" stroke="var(--_art)" strokeWidth="4" />
      <circle cx="5.5" cy="5.5" r="1.9" {...F} />
      <circle cx="20.5" cy="36.5" r="1.9" {...F} />
    </>
  ),
  /* 两根向内勾的骨刺 */
  zerg: (
    <>
      <path d="M1 2c13 0 21 8 24 19-5-7-12-11-20-11z" {...F} />
      <path d="M1 40c13 0 21-8 24-19-5 7-12 11-20 11z" {...F} />
      <path d="M2 21h15" {...S} strokeWidth="2" />
      <circle cx="20.5" cy="21" r="2.2" {...F} />
    </>
  ),
  /* 切面水晶 */
  protoss: (
    <>
      <path d="M13 1 25 13 20 41H6L1 13z" {...S} strokeWidth="1.8" />
      <path d="M13 1v40M1 13h24M13 13 6 41M13 13l7 28" stroke="var(--_art)" strokeWidth="1.1" opacity="0.8" />
    </>
  ),
  /* 皇冠 */
  dominion: (
    <>
      <path d="M2 40V12l6 8 5-16 5 16 6-8v28z" {...S} strokeWidth="2" />
      <path d="M2 34h22" stroke="var(--_art)" strokeWidth="2" />
      <circle cx="13" cy="18" r="2.2" {...F} />
    </>
  ),
  /* 培养液里的孢子囊 */
  infested: (
    <>
      <circle cx="10" cy="21" r="8.5" {...S} strokeWidth="1.8" />
      <circle cx="7.5" cy="17" r="2.8" {...F} opacity="0.8" />
      <circle cx="12.5" cy="25" r="1.9" {...F} opacity="0.65" />
      <circle cx="12" cy="13" r="1.4" {...F} opacity="0.55" />
      <path d="M21 4c3 6 3 28 0 34" {...S} strokeWidth="1.8" />
    </>
  ),
  /* 一根骨头 */
  primal: (
    <>
      <path d="M3.5 7a4.1 4.1 0 1 0 8.2 0 4.1 4.1 0 1 0-8.2 0zM3.5 35a4.1 4.1 0 1 0 8.2 0 4.1 4.1 0 1 0-8.2 0z" {...F} />
      <path d="M7.6 10v22" stroke="var(--_art)" strokeWidth="4.6" strokeLinecap="round" />
      <path d="M13 21h11" {...S} strokeWidth="2" />
    </>
  ),
};

/** 钮与钮之间的分隔图形：16×20，两颗钮之间只画一枚（见 skins.css）。 */
const SEP: Record<DockSkin, ReactNode> = {
  terran: <path d="M2 18 14 3M2 11 9 2M7 18 14 10" stroke="var(--_art)" strokeWidth="2.4" />,
  zerg: <path d="M8 1c3.6 5 3.6 13 0 18-3.6-5-3.6-13 0-18z" {...F} />,
  protoss: (
    <>
      <path d="M8 2 13.5 10 8 18 2.5 10z" {...S} strokeWidth="1.8" />
      <path d="M8 2v16" stroke="var(--_art)" strokeWidth="1.1" />
    </>
  ),
  dominion: (
    <>
      <path d="M8 3 12 10 8 17 4 10z" {...F} />
      <path d="M1.5 5c2.8 1 4 3.4 4 5.6M14.5 5c-2.8 1-4 3.4-4 5.6" {...S} />
    </>
  ),
  infested: (
    <>
      <circle cx="8" cy="6" r="3.6" {...F} />
      <circle cx="4.6" cy="14" r="2.4" {...F} opacity="0.75" />
      <circle cx="11.6" cy="15.4" r="1.8" {...F} opacity="0.55" />
    </>
  ),
  primal: <path d="M3 19C3 9 13 11 13 5.5 13 2.5 9 2.5 9 5.5" {...S} strokeWidth="2.2" />,
};

/** 按钮底板上的纹样：22×34，贴左右两边（右边那份镜像），不压文字。 */
const BTN: Record<DockSkin, ReactNode> = {
  terran: (
    <>
      <circle cx="6" cy="7" r="2" {...F} />
      <circle cx="6" cy="27" r="2" {...F} />
    </>
  ),
  zerg: (
    <>
      <path d="M2 31C6 23 5 13 11 5M2 21c3.5-2 5.5-6 6.5-10" {...S} strokeWidth="1.8" />
      <circle cx="13" cy="4.5" r="1.6" {...F} />
    </>
  ),
  protoss: (
    <>
      <path d="M1 34 10 17 1 0" {...S} strokeWidth="1.8" />
      <path d="M10 17h11" {...S} strokeWidth="1.8" />
    </>
  ),
  dominion: <path d="M3 10V3.5h7M3 24v6.5h7" {...S} strokeWidth="2" />,
  infested: (
    <>
      <path d="M4 33c0-6 3-6 3-11" {...S} strokeWidth="2.2" />
      <circle cx="9.5" cy="24" r="2.2" {...F} opacity="0.75" />
      <circle cx="5.5" cy="10" r="1.6" {...F} opacity="0.65" />
    </>
  ),
  primal: (
    <>
      <path d="M3 33C3 20 9 18 9 8" {...S} strokeWidth="2.2" />
      <path d="M11.5 33l2.6-7 2.6 7z" {...F} />
    </>
  ),
};

export function DockCap({ skin, side }: { skin: DockSkin; side: "l" | "r" }) {
  return (
    <svg className={`ss-dock__cap ss-dock__cap--${side}`} viewBox="0 0 26 42" aria-hidden="true" focusable="false">
      {CAP[skin]}
    </svg>
  );
}

export function DockSep({ skin }: { skin: DockSkin | null }) {
  if (!skin) return <Hatch className="ss-dock__hatch" tone="accent" aria-hidden="true" />;
  return (
    <svg className="ss-dock__sep" viewBox="0 0 16 20" aria-hidden="true" focusable="false">
      {SEP[skin]}
    </svg>
  );
}

export function DockBtnArt({ skin }: { skin: DockSkin | null }) {
  if (!skin) return null;
  return (
    <>
      <svg className="ss-dock-btn__art" viewBox="0 0 22 34" aria-hidden="true" focusable="false">
        {BTN[skin]}
      </svg>
      <svg className="ss-dock-btn__art ss-dock-btn__art--r" viewBox="0 0 22 34" aria-hidden="true" focusable="false">
        {BTN[skin]}
      </svg>
      {skin === "dominion" && (
        <svg className="ss-dock-btn__crown" viewBox="0 0 24 9" aria-hidden="true" focusable="false">
          <path d="M1 8.5 3 2.5l4.5 3.5L12 1l4.5 5L21 2.5 23 8.5z" {...F} />
        </svg>
      )}
    </>
  );
}

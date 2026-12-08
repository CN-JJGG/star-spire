/**
 * 顶栏皮肤的几何：铺满整条的线条装饰（骨刺 / 液面 / 藤）与中段的徽记。
 * 只画形状，颜色走 CSS 的 currentColor（--tb-accent-2），所以这里没有颜色字面量。
 * 坐标都落在整数上、描边不细于 1.2，1x 与 DPR 1.6 下都是矢量渲染，不靠位图。
 */

export type SkinId = "terran" | "zerg" | "protoss" | "dominion" | "infested" | "primal";

/** 骨刺落点（viewBox 0 0 1600 54 的 x）；内容区在 y=44 以上，所以只长到 46 以下 */
const SPURS = [110, 230, 350, 470, 590, 710, 830, 950, 1070, 1190, 1310, 1430, 1540];

/** 一条平滑的波：q 之后接一串 t（反射控制点），每段 span 个单位 */
const wave = (y: number, span: number, rise: number, count: number) =>
  "M0 " + y + " " + Array.from({ length: count }, (_, i) => (i === 0 ? "q " + span / 2 + " " + rise + " " + span + " 0" : "t " + span + " 0")).join(" ");

/** 铺满整条的线条装饰；terran / protoss / dominion 的纹理全在 CSS 里，这里给 null。 */
export function SkinOrnament({ skin }: { skin?: SkinId }) {
  if (skin === "zerg") {
    return (
      <svg className="ss-tb__orn" viewBox="0 0 1600 54" preserveAspectRatio="none" aria-hidden>
        <path
          fill="currentColor"
          fillOpacity="0.62"
          d={SPURS.map((x, i) => {
            const half = 4 + (i % 3);
            const up = 5 + (i % 3) * 2;
            return "M" + x + " 54 l" + half + " " + -up + " l" + half + " " + up + "z";
          }).join(" ")}
        />
      </svg>
    );
  }
  if (skin === "infested") {
    return (
      <svg className="ss-tb__orn" viewBox="0 0 1600 54" preserveAspectRatio="none" aria-hidden>
        <path d={wave(49, 100, -4, 16)} fill="none" stroke="currentColor" strokeOpacity="0.5" strokeWidth="1.3" vectorEffect="non-scaling-stroke" />
      </svg>
    );
  }
  if (skin === "primal") {
    return (
      <svg className="ss-tb__orn" viewBox="0 0 1600 54" preserveAspectRatio="none" aria-hidden>
        <path d={wave(5, 120, 6, 13)} fill="none" stroke="currentColor" strokeOpacity="0.45" strokeWidth="1.3" vectorEffect="non-scaling-stroke" />
      </svg>
    );
  }
  return null;
}

/** 中段右侧的徽记（120×30）：一眼认出是谁的顶栏；内容区不放它。 */
export function SkinEmblem({ skin }: { skin?: SkinId }) {
  switch (skin) {
    /* 装甲板：切角外框 + 四颗铆钉 + 一段警示斜纹 */
    case "terran":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M6 3H106L114 11V19L106 27H6L2 23V7Z" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <g fill="currentColor">
            <circle cx="11" cy="8" r="1.6" />
            <circle cx="105" cy="8" r="1.6" />
            <circle cx="11" cy="22" r="1.6" />
            <circle cx="105" cy="22" r="1.6" />
          </g>
          <path d="M32 24L42 6H51L41 24ZM49 24L59 6H68L58 24ZM66 24L76 6H85L75 24Z" fill="currentColor" fillOpacity="0.38" />
        </svg>
      );
    /* 三根骨刺 + 一条膜线 */
    case "zerg":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M14 27H106" fill="none" stroke="currentColor" strokeOpacity="0.6" strokeWidth="1.3" />
          <path
            d="M26 27C28 16 34 8 41 3C39 13 41 21 46 27ZM52 27C55 13 63 5 72 1C68 12 70 21 76 27ZM82 27C84 19 89 13 96 9C93 17 95 23 99 27Z"
            fill="currentColor"
            fillOpacity="0.4"
            stroke="currentColor"
            strokeWidth="1.3"
          />
        </svg>
      );
    /* 水晶簇：三根带棱面的晶柱，底下一条光刃 */
    case "protoss":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M8 27H112" fill="none" stroke="currentColor" strokeOpacity="0.7" strokeWidth="1.3" />
          <path
            d="M24 27L32 11L40 15L44 27ZM48 27L58 2L67 9L73 27ZM77 27L83 8L92 12L97 27Z"
            fill="currentColor"
            fillOpacity="0.22"
            stroke="currentColor"
            strokeWidth="1.4"
          />
          <path d="M32 11L36 27M58 2L61 27M83 8L86 27" fill="none" stroke="currentColor" strokeOpacity="0.75" strokeWidth="1.2" />
        </svg>
      );
    /* 皇冠：五尖 + 底座横条 + 三颗宝石 */
    case "dominion":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M30 21L36 7L48 17L60 3L72 17L84 7L90 21Z" fill="currentColor" fillOpacity="0.24" stroke="currentColor" strokeWidth="1.4" />
          <path d="M28 26H92" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <g fill="currentColor">
            <circle cx="36" cy="4.5" r="1.8" />
            <circle cx="60" cy="1.5" r="1.8" />
            <circle cx="84" cy="4.5" r="1.8" />
          </g>
        </svg>
      );
    /* 培养液：一串气泡 + 一根菌丝 */
    case "infested":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M4 26C26 19 44 30 66 23S100 18 116 25" fill="none" stroke="currentColor" strokeWidth="1.3" />
          <g fill="none" stroke="currentColor" strokeWidth="1.3">
            <circle cx="26" cy="13" r="5.5" />
            <circle cx="44" cy="7" r="3.2" />
            <circle cx="60" cy="15" r="2.4" />
            <circle cx="78" cy="8" r="4.4" />
            <circle cx="96" cy="14" r="2.8" />
          </g>
        </svg>
      );
    /* 藤与骨：一根带叶的藤 + 一截骨头 */
    case "primal":
      return (
        <svg className="ss-tb__emblem" viewBox="0 0 120 30" aria-hidden>
          <path d="M4 23C28 5 50 27 76 11S106 7 116 13" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <path d="M38 13q7-9 14-2q-7 7-14 2ZM88 9q6-8 13-2q-6 6-13 2Z" fill="currentColor" fillOpacity="0.42" stroke="currentColor" strokeWidth="1.2" />
          <path d="M50 25H70" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <g fill="currentColor">
            <circle cx="50" cy="25" r="2.4" />
            <circle cx="70" cy="25" r="2.4" />
          </g>
        </svg>
      );
    default:
      return null;
  }
}

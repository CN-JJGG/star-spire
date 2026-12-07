import type { CSSProperties } from "react";
import type { Commander } from "./types";

/**
 * 3D 舞台（assets/Theme/Commanders/stage.js）的取景框。
 *
 * stage.js:171 把作者给的 fov 按 9/16 换成 three 的垂直 fov —— 这个换算只对 16:9 画布成立，
 * 所以画布在 commander.css 里锁死 16:9；纵向也在 css 里，这个文件只决定横向摆在哪。
 *
 * 横向照 Kivy 的 art.center_x = root.x + root.width*.76（slay_commander_ui.py:283）。
 * Kivy 真渲染图量到人物剪影中线 75.4% 窗宽（dev/shots/kivy/60-commander.png，1280×800）。
 * 画布 left 钉在 76vw，再用 translateX(-center×100%) 把每个指挥官自己的中线拉回来。
 * center = 人物剪影中线占画布宽的比例（stage.js:175 的 camera.filmOffset 按 shot.eye 推，
 * 每人横向偏置不同）。实测（无头 Chrome，1280×800，画布 1486×836，剪影按 alpha>16 求包围盒）：
 *   raynor .4899 / kerrigan .5585 / artanis .4963 / mengsk .5168 / stukov .5249 / dehaka .5723
 * 按这组值摆，六个人剪影中线落在 75.5…76.4% 窗宽（Kivy 75.4%，源码锚点 76%）。
 *
 * 纵向不在这里：commander.css 底边锚定 + height: 104.5vh，按「头顶 = 11% 窗高」反解
 * （Kivy 真图 88px / 800），推导写在那边。三档实测（raynor，同一套无头 Chrome 量法）：
 *   1280×800   画布 1486×836（底贴 800）  头顶 88.0px = 11.00%  中线 75.87%
 *   1600×900   画布 1672×940（底贴 900）  头顶 99.5px = 11.06%  中线 75.91%
 *   1024×768   画布 1427×803（底贴 768）  头顶 84.5px = 11.00%  中线 75.90%
 * 其余五人的剪影顶占画布高：mengsk .133 / stukov .135 → 9.4 / 9.6% 窗高；
 * kerrigan / artanis / dehaka 顶到画布上沿（.000），跟 Kivy 的 1.65×屏高立绘一样裁掉头冠。
 */

const CENTER: Record<Commander, number> = {
  raynor: 0.491,
  kerrigan: 0.555,
  artanis: 0.501,
  mengsk: 0.518,
  stukov: 0.526,
  dehaka: 0.573,
};

/** 画布摆位：人物中线对齐 76% 宽（画布尺寸在 commander.css 里定）。 */
export function stageVars(id: Commander): CSSProperties {
  return { "--stage-cx": CENTER[id] } as CSSProperties;
}

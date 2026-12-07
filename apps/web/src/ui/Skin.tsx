import { makeStyles, shorthands } from "@fluentui/react-components";
import { useEffect, useState, type CSSProperties } from "react";
import { caps, drawCaps, skinFile, sliceCap } from "./commandSkin";
import { pub } from "./paths";

/** CommandSkin.cs:1-88 —— 九宫格皮肤。所有带贴图底的控制都用它，不要自己写 background-image。 */
export type CommandSkinState =
  | "up" | "over" | "down" | "disabled" | "panel" | "market-frame" | "draft"
  | `row-${"normal" | "hover" | "selected"}`
  | `nav-${"terran" | "zerg" | "protoss"}-${"idle" | "lit" | "platform"}`
  | `tooltip-${"lobby" | "terran" | "zerg" | "protoss"}`
  | `${"terran" | "protoss" | "swarm" | "infested" | "dominion"}-${"btn" | "card" | "panel"}-${string}`
  | `primal-${string}`
  | (string & {});

/**
 * CommandSkin.cs:30-31 —— 缺图在 WPF 里会抛异常，这里 <span> 的 background-image 404 是静默的。
 * 每个 URL 只探一次，失败了在这一刻 warn 一声（带完整 URL），不碰布局、不抛。
 */
const probed = new Set<string>();
function probe(src: string): void {
  if (probed.has(src)) return;
  probed.add(src);
  const img = new Image();
  img.onerror = () => console.warn(`[skin] 贴图缺失（404）：${new URL(src, document.baseURI).href}`);
  img.src = src;
}

/**
 * CommandSkin.cs:31 —— 基线每张图都 new BitmapImage 取 PixelWidth/PixelHeight 再切九宫格。
 * 这里所有状态一视同仁：同一张图只量一次（按 URL 缓存，量失败也记下来，不重复请求），
 * 量到之前按未知道尺寸估算切片，量到后换成真实像素 —— 只有切片变，布局不动。
 */
const measured = new Map<string, { w: number; h: number } | null>();
const waiting = new Map<string, Set<() => void>>();
function measure(src: string, done: (size: { w: number; h: number } | null) => void): void {
  if (measured.has(src)) {
    done(measured.get(src)!);
    return;
  }
  const first = !waiting.has(src);
  const waiters = waiting.get(src) ?? new Set<() => void>();
  waiters.add(() => done(measured.get(src) ?? null));
  waiting.set(src, waiters);
  if (!first) return;
  const img = new Image();
  const settle = (size: { w: number; h: number } | null) => {
    measured.set(src, size);
    waiting.delete(src);
    waiters.forEach((fn) => fn());
  };
  img.onload = () => settle(img.naturalWidth > 0 ? { w: img.naturalWidth, h: img.naturalHeight } : null);
  img.onerror = () => settle(null);
  img.src = src;
}

const useStyles = makeStyles({
  root: {
    position: "absolute",
    inset: 0,
    // 皮肤层（.ss-skin-layer）之间先比 z-index：Armorial 层 0（皮肤），内容框再给 1（base.css「皮肤层定位语义」）
    zIndex: 0,
    // 盒子被 Margin 缩过（如 BridgeWindow.xaml:292 的 Border Margin=4）：贴图照 WPF 铺满 border box，不跟着缩
    margin: 0,
    pointerEvents: "none",
    backgroundRepeat: "no-repeat",
    ...shorthands.borderStyle("solid"),
    borderImageRepeat: "stretch",
  },
});

/**
 * @param state   CommandSkin.cs 的 State。
 * @param natural 贴图自然尺寸；不传时内部按 URL 量一次（CommandSkin.cs:32 的 PixelWidth/Height），
 *                量到之前按「宽 1000」估算，量到后用真实像素。
 */
/** 纯色底的皮肤状态（src/ui/commandSkin.ts 的 skinFile 给它们返回占位名）。 */
const SECTOR_TINT: Record<string, string> = {
  "sector-bg": "var(--ss-sector-bg)",
  "sector-bg-hover": "var(--ss-sector-bg-hover)",
  "sector-bg-selected": "var(--ss-sector-bg-selected)",
};

export function CommandSkin({
  state,
  natural,
  className,
  style,
}: {
  state: CommandSkinState;
  natural?: { w: number; h: number };
  className?: string;
  style?: CSSProperties;
}) {
  const styles = useStyles();
  const [sized, setSized] = useState<{ w: number; h: number } | null>(null);
  // 纯色底的状态：不载图，同一层只填色（调用点在 base.css 的 skin-layer 里切 up / over）
  const tint = SECTOR_TINT[state];
  if (tint) {
    return <span aria-hidden className={`${styles.root} ${className ?? ""}`} style={{ background: tint, ...style }} />;
  }
  const file = pub(`theme/Blizzard/${skinFile(state)}`);
  useEffect(() => {
    if (!natural) measure(file, setSized);
  }, [file, natural]);
  const size = natural ?? sized;
  const url = `url("${file}")`;
  const { x: capX, y: capY } = caps(state, size?.w ?? 0, size?.h ?? 0);
  // DrawCaps 的 corner 参数只有 tooltip 用：贴图中心块宽 = 宽 - 2*capX。
  const corner = size ? Math.max(0, size.w - 2 * capX) : 0;
  const draw = drawCaps(state, corner);
  return (
    <span
      aria-hidden
      className={`${styles.root} ${className ?? ""}`}
      style={{
        backgroundImage: url,
        borderWidth: `${draw.y}px ${draw.x}px`,
        borderImageSource: url,
        borderImageSlice: `${capY} ${capX} fill`,
        borderImageWidth: `${draw.y}px ${draw.x}px`,
        ...style,
      }}
    >
      {void probe(file)}
    </span>
  );
}

/** 贴图按钮的渲染参数（Fluent Button 的 render-prop 回调实参）。 */
export interface SkinRenderArgs {
  disabled: boolean;
  state: { hovered: boolean; pressed: boolean; focused: boolean };
}

/** 三态贴图（<Image Stretch="Fill"/> 的等价物）：up / over / down，禁用一律 up。 */
export function plateImage(file: string, args: SkinRenderArgs): string {
  const state = args.disabled ? "up" : args.state.pressed ? "down" : args.state.hovered ? "over" : "up";
  return `url("${pub(`theme/Blizzard/${file}_${state}.png`)}")`;
}

export { sliceCap };

/**
 * 皮肤层的定位语义（唯一一份；三个屏幕曾各写一份 workaround 绕开它，别再写第四份）：
 *
 * 基线是 BridgeWindow.xaml:11-17 / :345-362 的 ControlTemplate —— <Grid><Skin/><ContentPresenter
 * Margin="{TemplateBinding Padding}"/></Grid>：皮肤铺满模板根（按钮的 padding box），ContentPresenter 在它
 * 上面、只按 Padding 让一次内缩。对到 CSS：
 *   · 皮肤层（.ss-skin-layer，下面每一个 <span>）：absolute + inset:0 + z-index:0（styles/base.css）；
 *   · 标签层（.ss-skin-label）：relative + z-index:1，盒子铺满 padding box，唯一的内缩来自控件自己的 padding。
 * 所以皮肤层永远不占流、不会被标签挤到旁边，也不用按贴图尺寸给壳——切片由 CommandSkin 自己量（CommandSkin.cs:31）。
 * 非按钮的内容框（菜单、浮窗、卡底）要让 CommandSkin 铺满自己时，父元素给 position:relative（或直接带 .ss-skin）。
 *
 * 叠四层皮肤，由 CSS（styles/base.css 的 .ss-skin）按 :hover / :active / :focus-visible / 禁用
 * 决定显示哪一层。控件 children 因此永远只是普通节点 —— Fluent v9 的 Button 不会把
 * 函数 children 当 render-prop 调用（实参是内部 state 字符串），所以不能走那条路。
 * 外壳必须带 data-disabled（ActionButton 会加）：禁用时只认 disabled 层，没有就整体压暗。
 * up / over / down / disabled 四态取自 BridgeWindow.xaml:11-15 默认 Button 的四个触发器。
 */
function DisabledLayer() {
  return (
    <span className="ss-skin-layer" data-state="disabled">
      <CommandSkin state="disabled" />
    </span>
  );
}

export function SkinStack({
  up,
  over,
  down,
  disabled,
}: {
  up: CommandSkinState;
  over?: CommandSkinState;
  down?: CommandSkinState;
  disabled?: boolean;
}) {
  return (
    <>
      {disabled && <DisabledLayer />}
      <span className="ss-skin-layer" data-state="up">
        <CommandSkin state={up} />
      </span>
      {over && (
        <span className="ss-skin-layer" data-state="over">
          <CommandSkin state={over} />
        </span>
      )}
      {down && (
        <span className="ss-skin-layer" data-state="down">
          <CommandSkin state={down} />
        </span>
      )}
    </>
  );
}

/**
 * <Image Stretch="Fill"/> 版本的同一套（mediumbluebutton 之类的整张贴图）。
 * 这两个贴图族没有 disabled 图：BridgeWindow.xaml:16-17 禁用时就是 Opacity .55，
 * 由调用方照抄到外壳上（见 actions.tsx 的 shell().disabledOpacity）。
 */
export function PlateStack({ up, over, down }: { up: string; over?: string; down?: string }) {
  const layer = (file: string, state: "up" | "over" | "down" | "disabled") => (
    <span
      className="ss-skin-layer"
      data-state={state}
      // 定位归 base.css 的 .ss-skin-layer（absolute + inset:0 + z-index:0），这里只管贴图
      style={{ backgroundImage: plateUrl(file), backgroundSize: "100% 100%", backgroundRepeat: "no-repeat" }}
    />
  );
  return (
    <>
      {layer(up, "up")}
      {over && layer(over, "over")}
      {down && layer(down, "down")}
    </>
  );
}

/** 整张贴图的绝对 URL（同 Skin 里的 pub 规则）。 */
export const plateUrl = (file: string): string => `url("${pub(`theme/Blizzard/${file}`)}")`;
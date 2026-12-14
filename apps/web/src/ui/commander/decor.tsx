/**
 * 指挥官页的装饰件：背景美术、全身立绘、标签、切角面板、分隔线、主视觉容器。
 * 只负责「长什么样」，不承载交互；交互控件在 kit.tsx / offers.tsx。
 * 颜色与尺寸全部来自 styles/commander.css 的 --ck-* 令牌与 ck-* 类。
 */
import type { CSSProperties, ReactNode } from "react";
import { CommanderModel, commanderModelStill } from "../../stage3d/CommanderModel";
import { AssetImage } from "../AssetImage";
import { pub } from "../paths";

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/**
 * 整屏背景美术：一张图铺满 + 一层压暗的渐变罩，保证上面的字永远读得清。
 * @param path    public/ 下的相对路径，例如 "assets/commanders/background_swarm.png"
 * @param opacity 图的不透明度（罩子另算）
 * @param position object-position，用来决定把画面的哪一块留在屏内
 */
export function ArtBackdrop({
  path,
  opacity = 0.45,
  position = "center",
  className,
  style,
}: {
  path: string;
  opacity?: number;
  position?: string;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div className={"ck-backdrop-wrap" + (className ? " " + className : "")} style={style} aria-hidden>
      <AssetImage path={path} fit="cover" className="ck-backdrop" style={{ opacity, objectPosition: position }} />
      <span className="ck-backdrop-veil" />
    </div>
  );
}

/** 指挥官模型，保留现有主题背景辉光。 */
export function CommanderArt({
  id,
  height = 420,
  className,
  style,
  stillOnly = false,
  bust = false,
}: {
  id: string;
  height?: number | string;
  className?: string;
  style?: CSSProperties;
  stillOnly?: boolean;
  bust?: boolean;
}) {
  const still = commanderModelStill(id, bust ? "bust" : "full");
  const fallback = still
    ? <img src={pub(still)} className="ck-model-still" alt="" decoding="async" />
    : <AssetImage path={"assets/commanders/" + id + ".png"} fit="contain" className="ck-model-still" />;
  return (
    <div className={"ck-art" + (className ? " " + className : "")} data-bust={bust || undefined} style={{ height, ...(style ?? {}) }} aria-hidden>
      <span className="ck-art-glow" />
      {stillOnly ? fallback : <CommanderModel key={id} id={id} fallback={fallback} bust={bust} />}
    </div>
  );
}

/** 小标签：状态、分类、计数。 */
export function Chip({
  children,
  tone,
  className,
  style,
}: {
  children: ReactNode;
  tone?: "accent" | "gold" | "ok" | "danger";
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <span className={"ck-chip" + (className ? " " + className : "")} data-tone={tone} style={style}>
      {children}
    </span>
  );
}

/** 切角面板：比 Card 更「仪表盘」，适合放指标、图例、说明。 */
export function Plate({
  children,
  tone,
  className,
  style,
  ...rest
}: {
  children: ReactNode;
  tone?: "raised" | "ghost";
  className?: string;
  style?: CSSProperties;
  /** 透传给底板的 data-* 属性（页面用它标出这一块面板的类别，样式按类别上色） */
  [data: `data-${string}`]: string | undefined;
}) {
  return (
    <div className={"ck-plate" + (className ? " " + className : "")} data-tone={tone} style={style} {...rest}>
      {children}
    </div>
  );
}

/** 分隔线：一条渐隐细线，可带一段居中小字。 */
export function Divider({ label, className, style }: { label?: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <div className={"ck-divider" + (className ? " " + className : "")} style={style} role="separator">
      <span className="ck-divider-line" />
      {label ? <span className="ck-divider-label">{label}</span> : null}
      {label ? <span className="ck-divider-line" /> : null}
    </div>
  );
}

/** 主视觉容器：一大块带主题色辉光的舞台，页面里最想让人先看到的东西放这里。 */
export function Hero({
  children,
  minHeight = 320,
  className,
  style,
}: {
  children: ReactNode;
  minHeight?: number | string;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div className={"ck-hero" + (className ? " " + className : "")} style={vars({ "--ck-hero-min": typeof minHeight === "number" ? minHeight + "px" : minHeight, ...(style ?? {}) })}>
      {children}
    </div>
  );
}

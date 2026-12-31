/**
 * HomeMenu.cs:50-84 —— HomeSizeChanged 的响应式算式（窗口边距 / 控制台 / 星体逐条照抄）。
 * 主菜单自己的行高、间距、字号是美化版新加的：按窗口高度等比缩放，矮窗口也不会溢出。
 * 返回的是 WPF 设备无关像素，前端 1:1 当 px 用（SOURCE-GUIDE §4.4）。
 * 窗口没尺寸时返回 null：HomeMenu.cs:51 的 `if (HomeLayout==null || e.NewSize.Width<=0) return;`。
 */
export interface HomeMetrics {
  compact: boolean;
  safeWidth: number;
  inset: number;
  /** HomeMenu.cs:58 —— HomeLayout.Margin（左/上/右/下）。 */
  layout: { left: number; top: number; right: number; bottom: number };
  /** HomeMenu.cs:59 —— HomeConsole.Height（MaxWidth 620 在样式里）。 */
  consoleHeight: number;
  /** HomeMenu.cs:60 —— Brief.FontSize / LineHeight。 */
  brief: { fontSize: number; lineHeight: number };
  /** HomeMenu.cs:61 —— HomeBrand 的 Width 上限。 */
  columnWidth: number;
  /** HomeMenu.cs:62 —— TitleArt.Height。 */
  titleHeight: number;
  /** 标题图的显示宽：按原图比例算，不够放才收进列宽。 */
  titleWidth: number;
  /** HomeMenu.cs:63-64 —— HomeSubtitle。 */
  subtitle: { fontSize: number; marginTop: number };
  /** 主菜单：距标题块顶部的偏移、列宽、行距与三档行高 / 字号。 */
  menu: {
    top: number;
    width: number;
    gap: number;
    sectionGap: number;
    heroHeight: number;
    heroFontSize: number;
    actionHeight: number;
    actionFontSize: number;
    rowHeight: number;
    rowFontSize: number;
  };
  /** HomeMenu.cs:79-80 —— World（3D 行星）的边长与 Canvas 定位。 */
  world: { size: number; left: number; top: number };
  /** HomeMenu.cs:81 —— Moon。 */
  moon: { size: number; left: number; top: number };
  /** HomeMenu.cs:82 —— OrbitFar。 */
  orbitFar: { width: number; height: number; left: number; top: number };
  /** HomeMenu.cs:83 —— OrbitNear。 */
  orbitNear: { width: number; height: number; left: number; top: number };
}

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max);

/** 标题图 1855×848 —— 显示宽度按这个比例算，图才不会变形或缩在列里。 */
const TITLE_ASPECT = 1855 / 848;
/** home.css 里 .ss-home__subtitle 的 line-height，菜单顶要按它往下让。 */
const SUBTITLE_LINE = 1.5;

export function homeMetrics(width: number, height: number, controlScale = 100): HomeMetrics | null {
  if (!(width > 0) || !(height > 0)) return null;
  const compact = width < 1024 || height < 615; // HomeMenu.cs:53
  const safeWidth = Math.min(width, height * 2.05); // HomeMenu.cs:54
  const inset = Math.max(0, (width - safeWidth) / 2); // HomeMenu.cs:55
  const worldSize = Math.min(height * 1.2, safeWidth * 0.65); // HomeMenu.cs:79
  const moonSize = clamp(height * 0.095, 36, 128); // HomeMenu.cs:81
  const briefFontSize = clamp(safeWidth / 96, 15, 19); // HomeMenu.cs:60
  const columnWidth = safeWidth * 0.36; // HomeMenu.cs:61
  const titleHeight = height * 0.28; // HomeMenu.cs:62
  const subtitleFontSize = clamp(height * 0.014, 14, 18); // HomeMenu.cs:63
  const subtitleMarginTop = height * 0.014; // HomeMenu.cs:64
  const baseMenu = {
    gap: clamp(height * 0.009, 4, 9),
    sectionGap: clamp(height * 0.026, 12, 26),
    heroHeight: clamp(height * 0.07, 46, 72),
    heroFontSize: clamp(height * 0.024, 18, 28),
    actionHeight: clamp(height * 0.056, 38, 58),
    actionFontSize: clamp(height * 0.02, 16, 22),
    rowHeight: clamp(height * 0.044, 30, 44),
    rowFontSize: clamp(height * 0.0175, 15, 20),
  };
  /** 主菜单整列：1 主按钮 + 2 次按钮 + 5 普通行 + 退出；6 个行距 + 2 处分组间距。 */
  const baseColumnHeight = baseMenu.heroHeight + 2 * baseMenu.actionHeight + 6 * baseMenu.rowHeight + 6 * baseMenu.gap + 2 * baseMenu.sectionGap;
  const titleBlock = titleHeight + subtitleMarginTop + subtitleFontSize * SUBTITLE_LINE;
  /** 设置页「控件尺寸」：及格档位放大主菜单的行高 / 字号；窗口装不下时收回，避免按钮被底边裁掉。 */
  const requestedScale = Number.isFinite(controlScale) ? clamp(controlScale / 100, 0.9, 1.5) : 1;
  let menuScale = requestedScale;
  if (requestedScale > 1) {
    const available = height - 20 - height * 0.02 - (titleBlock + 8);
    const fitScale = available > 0 ? Math.max(1, available / baseColumnHeight) : 1;
    menuScale = Math.min(requestedScale, fitScale);
  }
  const menu = {
    gap: baseMenu.gap * menuScale,
    sectionGap: baseMenu.sectionGap * menuScale,
    heroHeight: baseMenu.heroHeight * menuScale,
    heroFontSize: baseMenu.heroFontSize * menuScale,
    actionHeight: baseMenu.actionHeight * menuScale,
    actionFontSize: baseMenu.actionFontSize * menuScale,
    rowHeight: baseMenu.rowHeight * menuScale,
    rowFontSize: baseMenu.rowFontSize * menuScale,
  };
  const baseMenuWidth = Math.min(safeWidth * 0.84, clamp(safeWidth * 0.26, 400, 430));
  const menuWidth = menuScale > 1
    ? Math.min(columnWidth, baseMenuWidth * menuScale)
    : baseMenuWidth * menuScale;
  const columnHeight = menu.heroHeight + 2 * menu.actionHeight + 6 * menu.rowHeight + 6 * menu.gap + 2 * menu.sectionGap;
  /** 矮窗口里一列放不下就往上收，标题块底下至少留 8px。 */
  const menuTop = Math.max(titleBlock + 8, Math.min(titleBlock + clamp(height * 0.05, 24, 52), height - 20 - height * 0.02 - columnHeight));
  return {
    compact,
    safeWidth,
    inset,
    layout: {
      left: inset + safeWidth * 0.09,
      top: height * 0.02,
      right: inset + safeWidth * 0.07,
      bottom: height * 0.035,
    },
    consoleHeight: Math.min(height * 0.78, compact ? 355 : clamp(height * 0.63, 365, 660)),
    brief: { fontSize: briefFontSize, lineHeight: briefFontSize * 1.6 },
    columnWidth,
    titleHeight,
    titleWidth: Math.min(columnWidth, titleHeight * TITLE_ASPECT),
    subtitle: { fontSize: subtitleFontSize, marginTop: subtitleMarginTop },
    menu: { top: menuTop, width: menuWidth, ...menu },
    world: { size: worldSize, left: inset + safeWidth * 0.81 - worldSize * 0.5, top: height * 0.52 - worldSize * 0.48 },
    moon: { size: moonSize, left: inset + safeWidth * 0.5, top: height * 0.17 },
    orbitFar: { width: safeWidth * 1.25, height: height * 0.8, left: inset + safeWidth * 0.08, top: height * 0.28 },
    orbitNear: { width: safeWidth * 1.12, height: height * 0.7, left: inset + safeWidth * 0.14, top: height * 0.31 },
  };
}

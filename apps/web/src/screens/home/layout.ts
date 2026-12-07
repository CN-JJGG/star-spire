/**
 * HomeMenu.cs:50-84 —— HomeSizeChanged 的响应式算式，逐条照抄，不估。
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
  /** HomeMenu.cs:61 —— HomeBrand / StartActions / HomeTools 的 Width。 */
  columnWidth: number;
  /** HomeMenu.cs:62 —— TitleArt.Height。 */
  titleHeight: number;
  /** HomeMenu.cs:63-64 —— HomeSubtitle。 */
  subtitle: { fontSize: number; marginTop: number };
  /** HomeMenu.cs:65 —— StartActions.Margin.Top。 */
  startMarginTop: number;
  /** HomeMenu.cs:66-67 —— NewJourney。 */
  newJourney: { height: number; fontSize: number };
  /** HomeMenu.cs:68-70 —— ReadJourney。 */
  readJourney: { marginTop: number; height: number; fontSize: number };
  /** HomeMenu.cs:71-74 —— HomeTools 里每一行。 */
  toolLink: { fontSize: number; height: number };
  /** HomeMenu.cs:75-78 —— QuitLink。 */
  quit: { fontSize: number; width: number; height: number; marginBottom: number };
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

export function homeMetrics(width: number, height: number): HomeMetrics | null {
  if (!(width > 0) || !(height > 0)) return null;
  const compact = width < 1024 || height < 615; // HomeMenu.cs:53
  const safeWidth = Math.min(width, height * 2.05); // HomeMenu.cs:54
  const inset = Math.max(0, (width - safeWidth) / 2); // HomeMenu.cs:55
  const newJourneyHeight = clamp(height * 0.056, 32, 82); // HomeMenu.cs:66
  const readJourneyFontSize = clamp(height * 0.0175, 15, 25); // HomeMenu.cs:70
  const worldSize = Math.min(height * 1.2, safeWidth * 0.65); // HomeMenu.cs:79
  const moonSize = clamp(height * 0.095, 36, 128); // HomeMenu.cs:81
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
    brief: {
      fontSize: clamp(safeWidth / 91, 14, 21),
      lineHeight: clamp(safeWidth / 91, 14, 21) * 1.6,
    },
    columnWidth: safeWidth * 0.36,
    titleHeight: height * 0.28,
    subtitle: { fontSize: clamp(height * 0.014, 12, 20), marginTop: height * 0.014 },
    startMarginTop: height * 0.323,
    newJourney: { height: newJourneyHeight, fontSize: clamp(height * 0.022, 18, 32) },
    readJourney: {
      marginTop: Math.max(2, height * 0.09 - newJourneyHeight),
      height: newJourneyHeight,
      fontSize: readJourneyFontSize,
    },
    toolLink: { fontSize: readJourneyFontSize, height: clamp(height * 0.0415, 27, 60) },
    quit: {
      fontSize: clamp(height * 0.022, 18, 32),
      width: safeWidth * 0.26,
      height: newJourneyHeight,
      marginBottom: height * 0.058,
    },
    world: { size: worldSize, left: inset + safeWidth * 0.81 - worldSize * 0.5, top: height * 0.52 - worldSize * 0.48 },
    moon: { size: moonSize, left: inset + safeWidth * 0.5, top: height * 0.17 },
    orbitFar: { width: safeWidth * 1.25, height: height * 0.8, left: inset + safeWidth * 0.08, top: height * 0.28 },
    orbitNear: { width: safeWidth * 1.12, height: height * 0.7, left: inset + safeWidth * 0.14, top: height * 0.31 },
  };
}

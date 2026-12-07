import { t } from "../i18n";
import "./nav-bar.css";

/** 顶栏目的地（slay_theme.py:557-565）。 */
export interface NavItem<T extends string = string> {
  screen: T;
  /** 链接文字（Kivy link.text：日志写「运行日志」、难度写「难度」，:564）。 */
  label: string;
  /** 页名（Kivy page_label 取的是 destinations 的 caption，与链接文字不一定相同，:567/:604）。缺省用 label。 */
  caption?: string;
  /** Kivy link.disabled（slay_theme.py:608）：由外壳按会话状态算，组件不读 store。 */
  disabled?: boolean;
}

/** 主菜单页整条顶栏不显示（slay_theme.py:610-611）。 */
const HOME = "home";

/**
 * 顶栏 —— 移植 slay_theme.py:558-570。
 *
 * 顺序即 BoxLayout 的子控件顺序：crest 30 · 菜单 88 · 目的地 112×N · 页名（吃掉剩余宽度）· 设置 80，
 * 高 46、间距 10、左右内边距 14。外观全部走 styles/sc2.css 的基元：
 * 按钮 = Kivy button()（:325-362）的四态贴图，当前页 = slay_active（:607）→ is-active。
 * 本组件只管这条横向盒子的结构，几何在 nav-bar.css。
 */
export function NavBar<T extends string>({ screen, items, onNavigate, onMenu, onSettings }: {
  screen: T;
  items: readonly NavItem<T>[];
  onNavigate: (screen: T) => void;
  onMenu: () => void;
  onSettings: () => void;
}) {
  if (screen === HOME) return null;
  const current = items.find((item) => item.screen === screen);
  return (
    <nav className="navbar" aria-label={t("ui.pageNavigation")}>
      <span className="navbar__crest" aria-hidden />
      <button type="button" className="sc2-btn navbar__menu" onClick={onMenu}>
        <span className="sc2-btn__glow" aria-hidden />
        {t("menu.menu")}
      </button>
      {items.map((item) => (
        <button
          key={item.screen}
          type="button"
          className={`sc2-btn navbar__link${item.screen === screen ? " is-active" : ""}`}
          aria-current={item.screen === screen ? "page" : undefined}
          disabled={item.disabled === true}
          onClick={() => onNavigate(item.screen)}
        >
          <span className="sc2-btn__glow" aria-hidden />
          {item.label}
        </button>
      ))}
      <span className="navbar__page">{current ? current.caption ?? current.label : ""}</span>
      <button type="button" className="sc2-btn navbar__settings" onClick={onSettings}>
        <span className="sc2-btn__glow" aria-hidden />
        {t("ui.settings")}
      </button>
    </nav>
  );
}

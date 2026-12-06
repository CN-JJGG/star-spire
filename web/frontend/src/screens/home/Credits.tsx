import { useLang } from "../../i18n";
import { Button } from "../../ui/Button";
import { CREDITS } from "./creditList";

/**
 * 制作名单面板（slay_home.py:208 → slay_theme.show_contributors）：
 * 标题「感谢参与方」+ 逐条名字/说明 + 「关闭」，尺寸照 Popup 的 78%×78% 由 Sheet 铺满承担。
 */
export function Credits({ onClose }: { onClose: () => void }) {
  const zh = useLang() === "zhCN";
  return (
    <div className="home__credits">
      <h2 className="home__credits-title">{zh ? "感谢参与方" : "Acknowledgements"}</h2>
      <div className="home__credits-list">
        {CREDITS.map((row) => (
          <section key={row.nameEn} className="home__credits-row">
            <h3 className="home__credits-name">{zh ? row.nameZh : row.nameEn}</h3>
            <p className="home__credits-desc">{zh ? row.descZh : row.descEn}</p>
          </section>
        ))}
      </div>
      <Button className="home__credits-close" onClick={onClose}>
        {zh ? "关闭" : "Close"}
      </Button>
    </div>
  );
}

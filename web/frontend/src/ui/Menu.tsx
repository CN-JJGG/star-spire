import { Button } from "./Button";
import { Sheet } from "./Sheet";
import "./ui.css";

/** 导航菜单的一项。 */
export interface MenuItem {
  id: string;
  label: string;
  onSelect?: () => void;
  /** Kivy 的 item.disabled：没有会话时「旅程设置/难度设置」与「当前航线」是灰的（slay_theme.py:647）。 */
  disabled?: boolean;
}

/** Esc / 菜单热键呼出的全局导航（slay_theme.py:638-667）。只管渲染与关闭，动作由外壳传入。 */
export function Menu({ items, onClose, title, closeLabel }: {
  items: MenuItem[];
  onClose: () => void;
  title: string;
  closeLabel: string;
}) {
  return (
    <Sheet onClose={onClose} label={title}>
      <div className="menu">
        <h2 className="menu__title">{title}</h2>
        <div className="menu__items">
          {items.map((item) => (
            <div className="menu__row" key={item.id}>
              <Button
                className="menu__item"
                disabled={item.disabled === true}
                onClick={() => { onClose(); item.onSelect?.(); }}
              >
                {item.label}
              </Button>
            </div>
          ))}
        </div>
        <Button className="menu__close" onClick={onClose}>{closeLabel}</Button>
      </div>
    </Sheet>
  );
}

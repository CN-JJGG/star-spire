import type { CSSProperties } from "react";
import { t } from "../i18n";
import type { ShopRelatedTech } from "../protocol/events";
import { Button } from "./Button";
import { Icon } from "./Icon";
import { Panel } from "./Panel";
import { Sheet } from "./Sheet";
import { TechGrid } from "./TechGrid";
import "./tech-grid.css";

/**
 * 科技详情 —— Kivy 的两张科技弹窗合一：
 *
 * 1) technology_grid 每格的详情（slay_command_ui.py:150-157）
 *    弹窗 48% × 55%（:156），标题 = 显示名、title_color = item_color（品质色）；
 *    body 是 panel(body, border=False)（:151），padding 15 / spacing 8，四件套：
 *    图标 80（:152）、可滚动的说明（:153-155）、关闭 35（:157）。
 * 2) unit_technology_popup（:161-169）
 *    弹窗 50% × 65%（:168），标题「<名称> · 关联科技」；body padding 14 / spacing 10，
 *    只有「可滚动的关联科技网格（:164-167）」+ 关闭 36（:169）。
 *    传了 related 就走这一支。
 *
 * 说明文字用 label() 的默认样式（:46：14px、markup、左对齐），换行原样保留。
 */
export function TechDetail({ tech, related, color, onClose, onSelect }: {
  tech: ShopRelatedTech;
  /** 传了就渲染 unit_technology_popup 那一支（关联科技网格）。 */
  related?: ShopRelatedTech[];
  /** Popup 标题色 = item_color(品质)（slay_item_quality.py:49-51）；帧里没给就走 --text。 */
  color?: string;
  onClose: () => void;
  onSelect?: (tech: ShopRelatedTech) => void;
}) {
  const expanded = Boolean(related?.length);
  const title = expanded ? `${tech.name} · ${t("ui.relatedTechnology")}` : tech.name;
  return (
    <Sheet onClose={onClose} label={title}>
      <Panel
        className={`tech-detail${expanded ? " tech-detail--related" : ""}`}
        style={color ? ({ "--tech-color": color } as CSSProperties) : undefined}
      >
        <h2 className="sc2-heading tech-detail__name">{title}</h2>
        {expanded ? (
          <div className="tech-detail__scroll">
            <TechGrid technologies={related ?? []} onSelect={onSelect} />
          </div>
        ) : (
          <>
            <div className="tech-detail__icon">
              <Icon name={tech.icon ?? null} size={80} />
            </div>
            <div className="tech-detail__scroll">
              <p className="tech-detail__text">{tech.description ?? ""}</p>
            </div>
          </>
        )}
        <Button className="tech-detail__close" onClick={onClose}>{t("menu.close")}</Button>
      </Panel>
    </Sheet>
  );
}

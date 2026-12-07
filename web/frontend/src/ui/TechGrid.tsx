import { t } from "../i18n";
import type { ShopRelatedTech } from "../protocol/events";
import { useTip } from "../screens/route/Tip";
import { Icon } from "./Icon";
import "./tech-grid.css";

/**
 * 关联科技网格 —— slay_command_ui.py:92-159 的 technology_grid。
 *
 * 度量（Kivy 原文，1dp = 1px）：
 *   格 46、间距 5、列 46（:117-119）；列数 max(1, min(4, 数量, (宽+5)/51))（:120），
 *   CSS 用 auto-fill + max-width 199（4 列）得同一个公式。
 *   格内图标 40 = min(宽,高) - 6，居中 contain（:126、:146-149）。
 *   格底 (.03,.12,.2,1)、无边框无圆角（:125）；TechButton 被 slay_theme.button() 的
 *   :327 按类名排除，本来就不套 SC2 按钮皮肤 —— 所以这里不用 sc2-btn。
 *   未获得：图标取 luma 灰度 ×0.60（:127-144 的着色器）；已获得用原色。两种状态的
 *   格底、边框完全相同，只有图标变。
 *   tooltip 三行：显示名 / 拥有状态 / 说明（:123-125）。
 *
 * 数据形状只取协议里现有的 ShopRelatedTech（protocol/events.ts:166-175 = shop.py:110-113
 * 发的 related 行），不新增字段。
 */
export function TechGrid({ technologies, owned, onSelect, label }: {
  /** 帧里的 related 行（shop 帧的 row.related）。 */
  technologies: ShopRelatedTech[];
  /** 只有键、没有逐条 owned 的调用方用它补；条目自带 owned 时以条目为准。 */
  owned?: Iterable<string>;
  onSelect?: (tech: ShopRelatedTech) => void;
  label?: string;
}) {
  const tip = useTip();
  if (!technologies.length) return null;
  const keys = owned ? new Set(owned) : null;
  return (
    <>
      <div className="tech-grid" role="group" aria-label={label ?? t("ui.relatedTechnology")}>
        {technologies.map((tech) => {
          const has = tech.owned ?? keys?.has(tech.key) ?? false;
          const status = has ? t("ui.owned") : t("ui.notOwned");
          return (
            <button
              key={tech.key}
              type="button"
              className={`tech-grid__tile${has ? "" : " is-locked"}`}
              aria-label={`${tech.name} · ${status}`}
              onClick={onSelect ? () => onSelect(tech) : undefined}
              {...tip.bind(
                <>
                  <b>{tech.name}</b>
                  {`\n${status}`}
                  {tech.description ? `\n${tech.description}` : ""}
                </>,
              )}
            >
              <Icon name={tech.icon ?? null} size={40} />
            </button>
          );
        })}
      </div>
      {tip.card}
    </>
  );
}

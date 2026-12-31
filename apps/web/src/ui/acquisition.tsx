import { useEffect, type CSSProperties, type ReactNode } from "react";
import { AssetImage } from "./AssetImage";
import { itemArt } from "./commander/theme";
import "./acquisition.css";

/**
 * 获取物品提示空间 —— 独立于浮窗栈的一套居中弹窗。
 *
 * 只负责呈现和确认：拿到一组 AcquiredItem 就画出居中面板，确认按钮 / Esc 交回调处理；
 * 不读写帧 store、不占用 overlay 栈。
 */

export type AcquiredItemKind =
  | "unit"
  | "tech"
  | "relic"
  | "potion"
  | "support"
  | "blessing"
  | "unlock"
  | "item";

export interface AcquiredItem {
  id: string;
  kind: AcquiredItemKind;
  name: string;
  description?: string;
  /** 图标名或 public/ 相对路径；空值显示品质色占位菱形。 */
  icon?: string | null;
  /** 品质色（0/2/3/4/5/6/7/8/9，沿用 Market.cs 的品质映射）。 */
  quality?: number;
  /** 一次获得多份时显示 ×N。 */
  count?: number;
  /** 来源说明，例如「银炉」「巨型胶囊」「悬赏奖励」。 */
  source?: string;
}

const KIND_LABEL: Record<AcquiredItemKind, { label: string; en: string }> = {
  unit: { label: "新单位", en: "UNIT" },
  tech: { label: "新科技", en: "TECH" },
  relic: { label: "新遗物", en: "RELIC" },
  potion: { label: "消耗品", en: "CONSUMABLE" },
  support: { label: "支援物资", en: "SUPPORT" },
  blessing: { label: "祝福", en: "BLESSING" },
  unlock: { label: "解锁", en: "UNLOCK" },
  item: { label: "新物品", en: "ITEM" },
};

function resolveIcon(icon: string | null | undefined): string {
  if (!icon) return "";
  if (icon.startsWith("assets/") || icon.startsWith("/")) return icon;
  return itemArt(icon);
}

export interface AcquiredItemCardProps {
  item: AcquiredItem;
  /** 入场动画的序号。 */
  index?: number;
  className?: string;
}

/** 单件获得物品：图标 + 类型 + 名称 + 说明 + 来源。 */
export function AcquiredItemCard({ item, index = 0, className }: AcquiredItemCardProps) {
  const kind = KIND_LABEL[item.kind] ?? KIND_LABEL.item;
  const quality = typeof item.quality === "number" ? String(item.quality) : undefined;
  const count = item.count && item.count > 1 ? item.count : null;
  const style = { "--acq-index": index } as CSSProperties;
  return (
    <article
      className={className ? `ss-acq-card ${className}` : "ss-acq-card"}
      data-kind={item.kind}
      data-quality={quality}
      style={style}
    >
      <div className="ss-acq-card__icon-wrap">
        <div className="ss-acq-card__icon">
          {item.icon ? (
            <AssetImage path={resolveIcon(item.icon)} alt="" fit="contain" width={50} height={50} />
          ) : (
            <span className="ss-acq-card__glyph" aria-hidden="true">
              ◆
            </span>
          )}
        </div>
        {count != null && <span className="ss-acq-card__count">×{count}</span>}
      </div>
      <div className="ss-acq-card__copy">
        <div className="ss-acq-card__kicker">
          <span>{kind.label}</span>
          <span className="ss-acq-card__kicker-en">{kind.en}</span>
        </div>
        <h3 className="ss-acq-card__name" title={item.name}>
          {item.name}
        </h3>
        {item.description && <p className="ss-acq-card__description">{item.description}</p>}
        {item.source && (
          <div className="ss-acq-card__foot">
            <span className="ss-acq-card__source">来自 {item.source}</span>
          </div>
        )}
      </div>
    </article>
  );
}

export interface AcquisitionModalProps {
  entries: readonly AcquiredItem[];
  /** 面板标题与顶部英文眉题。 */
  title?: ReactNode;
  eyebrow?: ReactNode;
  /** 面板右上角的元信息，默认显示获得类别数。 */
  meta?: ReactNode;
  confirmLabel?: ReactNode;
  hint?: ReactNode;
  onConfirm?: () => void;
  className?: string;
}

/** 居中「获得物品」弹窗：一屏列出本次获得的全部条目，一个确认按钮收下。 */
export function AcquisitionModal({
  entries,
  title = "获得物品",
  eyebrow = "ACQUISITION REPORT",
  meta,
  confirmLabel = "收下",
  hint = "已计入本次旅程",
  onConfirm,
  className,
}: AcquisitionModalProps) {
  useEffect(() => {
    if (!onConfirm) return;
    const onKeyDown = (event: KeyboardEvent) => {
      // 一次 Esc 只关一层：浮窗栈的 Esc 也挂在 document 捕获阶段（ui/overlay.tsx:75），
      // 栈非空时它先关栈顶并把 defaultPrevented 置上 —— 这一下就只归浮窗，不连带收下本窗。
      if (event.key !== "Escape" || event.repeat || event.defaultPrevented) return;
      // 反过来，本窗吃掉 Esc 后停掉传播：屏幕 / window 上冒泡阶段的 Esc（菜单、事件选项…）
      // 不该跟着同一次按键一起响应。
      event.preventDefault();
      event.stopPropagation();
      onConfirm();
    };
    document.addEventListener("keydown", onKeyDown, true);
    return () => document.removeEventListener("keydown", onKeyDown, true);
  }, [onConfirm]);

  return (
    <div className={className ? `ss-acq-root ${className}` : "ss-acq-root"}>
      <div className="ss-acq-backdrop" aria-hidden="true" />
      <section
        className="ss-acq-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ss-acq-title"
      >
        <div className="ss-acq-panel__edge" aria-hidden="true" />
        <header className="ss-acq-head">
          <div className="ss-acq-head__brand">
            <span className="ss-acq-head__eyebrow">{eyebrow}</span>
            <div className="ss-acq-head__title-row">
              <h2 className="ss-acq-head__title" id="ss-acq-title">
                {title}
              </h2>
              <span className="ss-acq-head__count">{entries.length} 项</span>
            </div>
          </div>
          {meta != null && <div className="ss-acq-head__meta">{meta}</div>}
        </header>
        <div className="ss-acq-rule" aria-hidden="true" />
        <div className="ss-acq-body">
          {entries.length === 0 ? (
            <div className="ss-acq-empty">本次没有获得新的物品</div>
          ) : (
            <div className="ss-acq-grid" data-count={entries.length}>
              {entries.map((item, index) => (
                // id 只在同一批里唯一（同名的多张卡可能同 id），配上序号才不会有重复 key。
                <AcquiredItemCard key={`${item.id}-${index}`} item={item} index={index} />
              ))}
            </div>
          )}
        </div>
        <footer className="ss-acq-foot">
          <span className="ss-acq-foot__hint">{hint}</span>
          <button type="button" className="ss-acq-confirm" onClick={onConfirm} autoFocus>
            {confirmLabel}
          </button>
        </footer>
      </section>
    </div>
  );
}

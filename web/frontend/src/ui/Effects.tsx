import type { EffectRow } from "../protocol/events";
import { t } from "../i18n";
import { Sheet } from "./Sheet";
import "./ui.css";

/** slay_events.effect_history 的一行：事件名 / 所选选项 / 效果 / 持续时间。 */
function nameOf(row: EffectRow): string {
  return String(row.event ?? row.name ?? row.id ?? row.effect ?? row.option ?? "");
}

function valueOf(row: EffectRow): string {
  if (row.value !== undefined && row.value !== null) return String(row.value);
  if (row.lifetime === "temporary") {
    const remaining = row.remaining ?? 0;
    return row.duration === undefined
      ? `${t("effects.remaining")} ${remaining}`
      : `${t("effects.remaining")} ${remaining}/${row.duration}`;
  }
  return t("effects.permanent");
}

/** 事件效果历史面板（slay_events.open_effects 退役后由 effects 帧驱动）。 */
export function Effects({ rows, onClose }: { rows: EffectRow[]; onClose: () => void }) {
  return (
    <Sheet onClose={onClose} label={t("effects.title")}>
      <div className="effects">
        <h2 className="effects__title">{t("effects.title")}</h2>
        {rows.length === 0 ? (
          <p className="effects__empty">{t("effects.empty")}</p>
        ) : (
          <table className="effects__table">
            <thead>
              <tr>
                <th>{t("effects.name")}</th>
                <th>{t("effects.description")}</th>
                <th>{t("effects.value")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  <td>
                    <strong>{nameOf(row) || "—"}</strong>
                    {row.option ? <span className="effects__option">{row.option}</span> : null}
                  </td>
                  <td>{row.description ?? ""}</td>
                  <td className="effects__value">{valueOf(row)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Sheet>
  );
}

import { useLang } from "../../i18n";
import { Panel } from "../../ui/Panel";
import "./developer-step.css";

/**
 * 开发者选项（旅程创建拆页之三）。
 *
 * Kivy 里它不是独立一页，而是 Slay Settings 页的第三个区段：区段标题
 * 「开发者选项」（slay_theme.py:507-508），下面是 slay_settings_groups['developer']
 * 那个 2 列网格（slay_launcher.py:1223-1226）；slay_theme.py:511 把网格改成
 * 间距 14 / 内边距 14 / 行高 76，并套 panel()。
 *
 * 网格在 Kivy 源码里始终是空的：四个开关的语义只留在后端 ——
 *   developer_mode            slay_developer_mode.enabled（:12-13）→ 商店全目录、0 军费（:93、:111-114）
 *   developer_events_enabled  slay_developer_events.prepare（:7-21）→ 星图可开任意事件
 *   developer_skip_battles    简报的「跳过战斗」，直接结算为胜利
 *   developer_free_select     slay_free_select.py:87 的门槛 → 航线外关卡可启动
 * 控件原在 slay_run_options.setup_controls（已删，见该文件 :26 的注释）；
 * 这里按 add_field 的行结构（slay_launcher.py:1228-1239）与「固定三族工人祝福」
 * 那一行的勾选框写法（:1396-1400）把它们放回网格。
 *
 * 草稿键按本屏的驼峰写法（与 fogOfWar / gameSpeed 一致），提交时由 requestFromDraft
 * 映射到 RunCustom 的同义字段（types.ts:139-142）→ run.json / slay_config。
 * 文案的词条表不在本轮可改范围，用就地双语（与 setup/index.tsx 的 L() 同一写法）。
 */

export interface DeveloperDraft {
  developerMode: boolean;
  developerEvents: boolean;
  developerSkipBattles: boolean;
  developerFreeSelect: boolean;
}

/** 一行 = 标签 + 勾选框 + 一句说明（Kivy 的 add_field 结构）。 */
const ROWS: readonly {
  key: keyof DeveloperDraft;
  label: [string, string];
  hint: [string, string];
}[] = [
  {
    key: "developerMode",
    label: ["开发者模式", "Developer Mode"],
    hint: ["商店列出全部商品，一律 0 军费", "Full shop catalogue, all at 0 cost"],
  },
  {
    key: "developerEvents",
    label: ["开发者事件", "Developer Events"],
    hint: ["星图可直接开始任意事件", "Start any event from the star map"],
  },
  {
    key: "developerSkipBattles",
    label: ["跳过战斗", "Skip Battles"],
    hint: ["简报显示「跳过战斗」，直接结算为胜利", "Adds Skip Battle to the briefing, settled as a victory"],
  },
  {
    key: "developerFreeSelect",
    label: ["自由选关", "Free Select"],
    hint: ["可启动航线外的任意关卡", "Launch any mission outside the route"],
  },
];

export function DeveloperStep({ draft, patch }: {
  draft: DeveloperDraft;
  patch: (value: Partial<DeveloperDraft>) => void;
}) {
  const lang = useLang();
  // Kivy 的区段标题只有 ASCII 才换 SC2Display（slay_theme.py:52-53）。
  const L = (pair: [string, string]) => (lang === "enUS" ? pair[1] : pair[0]);
  return (
    <section className="devstep">
      <h2 className={`sc2-heading${lang === "enUS" ? " sc2-heading--ascii" : ""}`}>
        {L(["开发者选项", "Developer Options"])}
      </h2>
      <Panel className="devstep__grid">
        {ROWS.map((row) => (
          <label key={row.key} className="devstep__row">
            <span className="devstep__label">{L(row.label)}</span>
            <span className="devstep__control">
              <input
                type="checkbox"
                className="devstep__check"
                checked={draft[row.key]}
                onChange={(event) => patch({ [row.key]: event.target.checked } as Partial<DeveloperDraft>)}
              />
              <span className="devstep__hint">{L(row.hint)}</span>
            </span>
          </label>
        ))}
      </Panel>
    </section>
  );
}

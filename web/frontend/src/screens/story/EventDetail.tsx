import { setState, useSession } from "../../session/store";
import { send } from "../../session/connect";
import { t } from "../../i18n";
import { Button } from "../../ui/Button";
import { assetUrl } from "./parts";

/**
 * 事件详情（event_detail 帧）—— 移植 slay_event_scene.open_link(:179-216) 的弹窗本体。
 *
 * Kivy 结构（open_link）：
 *   body   BoxLayout 竖排，padding dp(20) / spacing dp(12)，panel(body)                :185
 *   ├ ScrollView                                                                     :202
 *   │ └ column  BoxLayout 竖排，spacing dp(14)，按内容撑高（minimum_height）            :193-194
 *   │   ├ 描述   label(auto_height, INK (.89,.89,.85))，底衬 dp(12)                    :191-192
 *   │   ├ 标题   label(18px / 高 30)                                                  :200
 *   │   └ 图标格 technology_grid：46×46 格、间距 5、最多 4 列、格内图 40（46-6）          :201
 *   └ 「关闭」 control 高 dp(40)                                                       :215
 * 标题在 Kivy 是 Popup 标题（:203）；头部图标沿用 gear_details(:198-204) 的 76px 图标行
 * 与 item_color(dp(20)) 标题 —— event_copy.detail(:130-144) 发的 icon/quality 就是为它准备的。
 * related[] 的灰化照 technology_grid(:126-137) 的着色器：未拥有 = 去色 ×0.60。
 *
 * 帧形状：actions/events.py 的 icons(detail(…)) →
 *   { title, description, icon, quality, related:[{ key, title, owned, icon, quality }] }
 * briefing 复用同一帧（actions/saves.py 的 briefing()），没有 icon/quality/related。
 * related 只有 title/owned，没有 description —— Kivy tooltip 的第三行（:125）因此少一段，不编造。
 */

interface Visual {
  icon?: string | null;
  /** slay_item_quality.grade 的档位 0–8（QUALITIES 表见 slay_item_quality.py:6-15）。 */
  quality?: number;
}

interface RelatedItem extends Visual {
  /** event_detail 的机器键（"item:<AP 物品名>"），点它再发一次同动作。 */
  key: string;
  title: string;
  owned?: boolean;
}

interface EventDetailFrame extends Visual {
  title?: string;
  description?: string;
  related?: RelatedItem[];
}


/**
 * 品质档 → 描边/标题色。令牌里没有逐档颜色（也不许写死 hex），按 QUALITIES 的原色做近似：
 *   0 初始 FFD166 → warn · 2 精良 63D58B → ok · 3 稀有 64B5FF → accent
 *   4 史诗 BA80F5 → accent+danger（紫） · 5 传说 FFAD50 → gold+danger（橙）
 *   6 单位遗物 54DAD1 → accent+ok（青） · 7 事件遗物 C4D96C → ok+warn（青柠）
 *   8 指挥官遗物 FFE29A → gold+text（淡金） · 1 普通 DCE3EB → text
 */
function tone(quality: number | undefined): string {
  switch (quality) {
    case 0: return "var(--warn)";
    case 2: return "var(--ok)";
    case 3: return "var(--accent)";
    case 4: return "color-mix(in srgb, var(--accent) 45%, var(--danger))";
    case 5: return "color-mix(in srgb, var(--gold) 45%, var(--danger))";
    case 6: return "color-mix(in srgb, var(--accent) 55%, var(--ok))";
    case 7: return "color-mix(in srgb, var(--ok) 65%, var(--warn))";
    case 8: return "color-mix(in srgb, var(--gold) 60%, var(--text))";
    default: return "var(--text)";
  }
}

/** 贴图缺失时 Kivy 的 Image 没有纹理 = 空白格（texture() 返回 None），不是破图。 */
const blank = (event: { currentTarget: HTMLImageElement }) => { event.currentTarget.style.visibility = "hidden"; };

export function EventDetail() {
  const frame = useSession().eventDetail as EventDetailFrame | null;
  if (!frame) return null;

  const title = frame.title ?? t("shell.eventDetail");
  const tint = tone(frame.quality);
  const related = frame.related ?? [];
  const heading = t("ui.relatedTechnology");
  // Kivy Popup 的 size_hint(.64,.68) 由集成方的 ui/Sheet 承担，这里只画弹窗本体。
  return (
    <div className="sc2-panel" style={{ height: "100%", display: "flex", flexDirection: "column", gap: 12, padding: 20 }}>
      {/* 头部：gear_details(:198-204) 的 76px 图标 + 品质色标题；没有 icon 的条目（一攻一防）只留标题。 */}
      <div style={{ flex: "none", display: "flex", alignItems: "center", gap: 16, minHeight: 82 }}>
        {frame.icon ? (
          <span style={{ flex: "none", width: 76, height: 76, border: `1px solid ${tint}`, background: "var(--base)" }}>
            <img
              src={assetUrl(frame.icon) ?? ""}
              alt=""
              onError={blank}
              style={{ width: "100%", height: "100%", objectFit: "contain" }}
            />
          </span>
        ) : null}
        <h2 style={{ margin: 0, fontSize: 20, lineHeight: 1.3, color: tint }}>{title}</h2>
      </div>

      <div className="slay-scroll" style={{ flex: 1, minHeight: 0 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {/* open_link:191-192：描述 label 比正文高 dp(12)，与 column 的 dp(14) 间距叠成 26。 */}
          <p style={{ margin: 0, paddingBottom: 12, fontSize: 14, lineHeight: 1.55, color: "var(--text)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {frame.description ?? ""}
          </p>
          {related.length ? (
            <>
              {/* open_link:200 是普通 label(18px/高 30)、默认色 (.83,.93,1)，不是 section_heading 的 accent 色。 */}
              <h3 className="sc2-heading" style={{ color: "var(--text)" }}>{heading}</h3>
              {/* technology_grid(:117-120) 46 格 / 间距 5 / 最多 4 列，宽度不够时自动减列。 */}
              <div
                role="group"
                aria-label={heading}
                style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, 46px)", gap: 5, maxWidth: 46 * 4 + 5 * 3 }}
              >
                {related.map((item) => {
                  const status = item.owned ? t("ui.owned") : t("ui.notOwned");
                  return (
                    <button
                      key={item.key}
                      type="button"
                      // technology_grid(:150-166)：点一格再开一层物品详情，键与 [ref=] 相同。
                      onClick={() => send({ action: "event_detail", key: item.key })}
                      // 原 tooltip 是「标题 / 持有状态 / 描述」（:125）；related 帧里没有描述，不拼空格。
                      title={`${item.title}\n${status}`}
                      aria-label={`${item.title} · ${status}`}
                      style={{ width: 46, height: 46, padding: 0, border: 0, background: "var(--base)", display: "grid", placeItems: "center" }}
                    >
                      <img
                        src={assetUrl(item.icon) ?? ""}
                        alt=""
                        onError={blank}
                        // 未拥有：technology_grid(:133-137) 的灰化公式，CSS 等价写法。
                        style={{ width: 40, height: 40, objectFit: "contain", filter: item.owned ? undefined : "grayscale(1) brightness(0.6)" }}
                      />
                    </button>
                  );
                })}
              </div>
            </>
          ) : null}
        </div>
      </div>

      {/* open_link:215 的「关闭」：高 dp(40)，铺满一行（竖向 BoxLayout 里按钮横向拉伸）。 */}
      <Button
        style={{ flex: "none", height: 40 }}
        onClick={() => setState({ eventDetail: null })}
      >
        {t("menu.close")}
      </Button>
    </div>
  );
}

// 没有测试框架，开发期跑一次断言（构建产物里被摇掉）。
if (import.meta.env.DEV) {
  console.assert(
    tone(2) !== tone(3) && tone(undefined) === "var(--text)" && tone(8).includes("var(--gold)"),
    "[story] 品质色映射串档了",
  );
}

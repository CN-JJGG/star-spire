import { useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card, CardGrid, Empty } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { assetUrl, Rich, fill } from "./parts";
import "./story.css";
import "./gift.css";

/**
 * 阶层馈赠目录 —— 移植 slay_adventure_gear.gift_catalog()（session.py 里的同名 emit）。
 *
 * 帧形状（后端 emit("choices", scene="gift", command="catalog", …)）：
 *   { event:"choices", scene:"gift", command:"catalog", title, page, pages,
 *     options:[{ id:"take:<名字>", title, description, icon?, group?, rarity?, available? }],
 *     navigation?:[{ id:"page:<n>", title:"上一页"|"下一页" }] }
 *
 * 接线（集成方在 App.tsx 里做，本组件不改 App.tsx）：
 *   const c = useSession().choices;
 *   c?.command === "catalog" ? <GiftCatalog /> : c?.command === "reward" ? <Supplies /> : <Choices />
 *   —— 即 screens/story/index.tsx 已导出 GiftCatalog，App 的 StoryChoices 里按 command 分流。
 *
 * 照抄的数值（slay_adventure_gear.open_supply 的 any_choice 分支 + slay_room_ui）：
 *   弹窗 94%w × 80%h（Popup size_hint .94/.8）、外壳内边距 18 / 间距 10、
 *   标题行高 70 / 内衬 8 / 间距 14 / 图标 52（标题 20、副标题 12，ROOMS['gift'] 的强调色 .93,.75,.37）、
 *   进度行 26、卡片网格最小宽 280 / 卡片高 180、卡片内边距 12 / 间距 8、
 *   卡片头条 50 / 图标 46 / 徽章 11 / 标题 15 / 说明 13（不低于 36）/ 「领取」 34、
 *   翻页行 34 / 间距 10；文案「领取」「上一页」「下一页」「当前没有可领取的奖励。」
 *   图标照抄 ROOMS['gift']：btn-ability-spearofadun-warpharmonization.png。
 *
 * 这里与 Kivy 不等价（docs/parity.md 替代表）：
 *  - Kivy 的目录带搜索框（34 高）并在整池里过滤；本帧只带当前页那几条，客户端过滤没有意义，
 *    所以不放搜索框（后端把整池发来再去掉这条）。
 *  - Kivy 的 reward_card 用 item_color(品质) 给标题上色、用 canvas 画描边；这里只走令牌 + CSS。
 *  - 卡片骨架 / 网格 / 空态改用 ui/blocks 的 Card + CardGrid + Empty；本屏只覆盖 180 高的尺寸与底纹。
 *  - 弹窗外壳由集成方的 ui/Sheet 提供（Kivy 是 auto_dismiss=False 的 Popup），本组件只画弹窗本体。
 * 后端 actions/events.py:77-78 的 gift_catalog() 发 command="catalog"；翻页只走 navigation
 *  （options 里只有 take:<名字>）。
 */

interface GiftOption {
  id: string;
  title: string;
  description?: string;
  icon?: string;
  /** card_fields() 的 group（tr(shop_category_for_item)），reward_card 的 badge 位。 */
  group?: string;
  rarity?: string;
  available?: boolean;
}

interface GiftFrame {
  title?: string;
  scene?: string;
  command?: string;
  page?: number;
  pages?: number;
  options?: GiftOption[];
  navigation?: { id: string; title: string }[];
}

/** 离线自检：标题里的「已领取 x/3」与首段标题（构建产物里被摇掉）。 */
export function parseGiftTitle(title: string | undefined): { headline: string; claimed: string | null } {
  const text = title ?? "";
  const at = text.indexOf("　");
  const headline = at > 0 ? text.slice(0, at) : text;
  const hit = /已领取\s*(\d+)\s*\/\s*(\d+)/.exec(text);
  return { headline: headline || t("story.gift.fallbackTitle"), claimed: hit ? `${hit[1]}/${hit[2]}` : null };
}

export function GiftCatalog() {
  useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const frame = useSession().choices as unknown as GiftFrame | null;
  if (!frame || frame.command !== "catalog") return null;

  const options = frame.options ?? [];
  const takes = options.filter((option) => option.id.startsWith("take:"));
  const pages = Math.max(1, frame.pages ?? 1);
  const page = Math.min(Math.max(0, frame.page ?? 0), pages - 1);
  // 翻页目标只认 navigation（actions/events.py:75-76 只发相邻页）；到头的按钮禁用。
  const navIds = (frame.navigation ?? []).map((o) => o.id);
  const target = (n: number): string | null => (navIds.includes(`page:${n}`) ? `page:${n}` : null);
  const pick = (id: string) => send({ action: "choose", option: id });

  const { headline, claimed } = parseGiftTitle(frame.title);
  const subtitle = claimed
    ? fill(t("story.gift.claimed"), claimed, page + 1, pages)
    : fill(t("story.gift.page"), page + 1, pages);

  return (
    <div className="story-frame">
      {/* panel(root, border=False)（slay_adventure_gear.py:746）与 heading() 的 panel(row)（slay_room_ui.py:103） */}
      <div className="gift-modal sc2-panel sc2-panel--borderless">
        <div className="gift">
          <header className="gift__head sc2-panel">
            <img className="gift__head-ico" src="/assets/icons/btn-ability-spearofadun-warpharmonization.png" alt="" />
            <div>
              <div className="gift__head-title">{headline}</div>
              <div className="gift__head-sub">{subtitle}</div>
            </div>
          </header>

          <CardGrid className="gift__grid">
            {takes.map((option) => (
              <Card
                key={option.id}
                className="gift__card"
                layout="reward"
                icon={option.icon ? <img className="gift__ico" src={assetUrl(option.icon) ?? ""} alt="" /> : undefined}
                badge={option.group}
                title={option.title}
                desc={<Rich text={option.description ?? ""} />}
                actions={
                  <Button variant="primary" disabled={option.available === false} onClick={() => pick(option.id)}>
                    {t("story.gift.claim")}
                  </Button>
                }
              />
            ))}
            {takes.length === 0 ? <Empty text={t("story.gift.empty")} /> : null}
          </CardGrid>

          <footer className="gift__nav">
            <Button disabled={target(page - 1) === null} onClick={() => { const id = target(page - 1); if (id) pick(id); }}>
              {t("block.prev")}
            </Button>
            <span className="gift__count">{page + 1} / {pages}</span>
            <Button disabled={target(page + 1) === null} onClick={() => { const id = target(page + 1); if (id) pick(id); }}>
              {t("block.next")}
            </Button>
          </footer>
        </div>
      </div>
    </div>
  );
}

// 没有测试框架，开发期跑一次断言（构建产物里被摇掉）。
if (import.meta.env.DEV) {
  const probe = parseGiftTitle("阶层馈赠　已领取 2/3　　第 1/4 页");
  console.assert(
    probe.headline === "阶层馈赠" && probe.claimed === "2/3",
    "[story] 馈赠目录标题解析把已领取计数读错了",
  );
}

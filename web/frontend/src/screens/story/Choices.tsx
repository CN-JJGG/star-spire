import { useEffect } from "react";
import { closePanel, setState, useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card, Empty } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import type { ChoiceOption } from "../../protocol/events";
import { assetUrl, Rich } from "./parts";
import { RoomHead, ink } from "./Supplies";
import { isReward, type SceneFrame } from "./types";
import "./story.css";
import "./supply.css";

/**
 * 事件场景 / 军需补给点 —— 移植 slay_room_ui.event_shell() + event_option()，交互取自 slay_event_scene.open_scene。
 * event / outcome 帧按 open_scene（slay_event_scene.py:236-336）摆：场景画整屏 contain（:243），
 * 叙事列落在右侧 42.5% 的浮层（:322）；只有没有场景画的 gift 帧仍用 event_shell 的竖排插图块。
 * 照抄的数值：弹窗 min(670,92%w)×min(820,92%h)、外壳内边距 14 / 间距 9、
 * 页头高 34（标题 20、右侧军费 11 / 宽 145）、插画高 min(155,15%h) 且不低于 80、内衬 8、
 * 正文 15、选项行高至少 90 / 内边距 10 / 间距 10 / 图标 45 / 字号 14、页脚按钮高 34；
 * 文案「返回航线」/ 选完后「继续航行」，无插画时显示 Kivy 的占位字「占位符」（42px）。
 * 键盘：slay_event_scene.keypress 用 1/2/3（键码 49–51）选可用选项、Esc 关闭，这里照做。
 * CRT 扫描线（display_filter）：每 4px 一条 1px 暗线（Alpha .19），外加 32px 亮带
 * 按 phase -= dt×.10 下移（≈10 秒一轮）→ repeating-linear-gradient + @keyframes。
 * 外壳：全屏遮罩（Kivy overlay .76）/ Esc 由集成方的 ui/Sheet 提供，本组件只画弹窗本体。
 * 这里与 Kivy 不等价（docs/parity.md 替代表）：选项底纹 / 描边 / 悬停是 canvas Color+Line，
 * 这里用 CSS；文本内 [ref=] 链接由 parts.tsx 的 Rich 渲染，点开 App 的 EventDetail（event_detail 帧）。
 * 「待领取物资」帧（command="collect"，slay_battle_supplies.open_stored）走 collect 动作而不是 choose。
 * 页头军费取帧里的 credits（actions/battle.py 与 events.py 的 emit 带 rules.credits(ctx)）。
 * options[].badge 只有 reward 帧发（rewards.card_fields 的 group）；事件选项在后端没有来源
 * （Kivy 的 event_option 定义了 badge 参数但没有调用方传它），所以这里只在有值时渲染。
 *
 * 军需补给点（app/supply_cache.py:6-23，actions/battle.py:196-206 emit 的 choices 帧，不带 command）：
 *   帧里 layout="cards" / preview / refresh={id:"@reroll",count} / navigation=[{id:"",title:"完成补给"}]
 *   选项是 rewards.card_fields + item_visuals（icon/quality/rarity/color/group→badge）。
 *   Kivy 的 open_supply 弹窗入口同样已删（slay_adventure_gear.py:663 留注），形态按 open_reward 那套
 *   房间弹窗还原（heading + reward_card 网格 + 页脚），与 Supplies.tsx 共用 .room* 尺码（supply.css）。
 *   两处以前不可达的动作在这里接上：@reroll（刷新一次）与 navigation（完成补给）。
 *   preview 帧（先知视野）选项不可领取 —— 帧里不带 available，后端会拒，这里按 preview 禁用按钮
 *   （parity-shop-facility.md 的 M13/M14 与 #13）。
 */

/** 军需补给点的选项：card_fields 的 icon/quality/rarity/color/group(badge) + item_visuals 的 icon。 */
type RoomOption = ChoiceOption & { icon?: string; badge?: string; color?: string };

/**
 * 军需补给点帧。它和事件帧走同一个 choices 事件，靠 layout/preview/refresh/navigation 认
 * （app/supply_cache.py:21-23）；协议里 ChoicesFrame 没收这几个键，这里按后端 emit 收窄。
 */
type RoomFrame = Omit<SceneFrame, "options"> & {
  layout?: string;
  preview?: boolean;
  refresh?: { id: string; count: number } | null;
  navigation?: { id: string; title: string }[];
  options: RoomOption[];
};

export function Choices() {
  useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const session = useSession();
  const frame = session.choices as RoomFrame | null;
  const credits = frame?.credits;
  const reward = isReward(session.choices);
  const command = frame?.command;
  const detail = session.eventDetail;

  // 详情弹窗独占键盘（slay_event_scene.py:327-330）：没有这道闸，Esc 会先被下面的选项面板接走，
  // 把整场事件一起关掉。捕获阶段先吃事件，两个 Sheet 的冒泡处理器就都收不到了。
  useEffect(() => {
    if (!detail) return;
    const closeDetail = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      setState({ eventDetail: null });
    };
    window.addEventListener("keydown", closeDetail, true);
    return () => window.removeEventListener("keydown", closeDetail, true);
  }, [detail]);

  useEffect(() => {
    if (!frame || isReward(frame)) return;
    const options = frame.options ?? [];
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        closePanel("choices");
        return;
      }
      const index = ["1", "2", "3"].indexOf(event.key);
      const option = options[index];
      // available 只有事件帧发（battle.py:212）；gift / 补给点帧不带这个键，不能被当成「不可用」。
      if (option && option.available !== false) pick(option.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [frame]);

  if (!frame || reward) return null;

  const options = frame.options ?? [];
  // 物资领取帧用 collect（session.py 的 action in ("stored","collect") 分支），其余用 choose。
  const pick = (option: string) =>
    command === "collect" ? send({ action: "collect", option }) : send({ action: "choose", option });

  // ---------- 军需补给点（slay_room_ui 的房间弹窗形态，与 Supplies 同尺码）----------
  if (frame.layout === "cards") {
    const preview = Boolean(frame.preview);
    const reroll = frame.refresh;
    const nav = frame.navigation ?? [];
    return (
      <div className="story-frame">
        <div className="sc2-panel room">
          <RoomHead title={frame.title} />

          {/* 刷新一次：@reroll，count 是「还能刷新吗」（supply_cache.py:23 的 int(not rerolls)）。 */}
          {reroll ? (
            <Button
              className="room__reroll"
              disabled={reroll.count < 1}
              onClick={() => pick(reroll.id)}
            >
              {t("story.reward.reroll")}
            </Button>
          ) : null}

          <div className="block-grid room__grid slay-scroll">
            {options.map((option) => (
              <Card
                key={option.id}
                className="sc2-panel room__card"
                layout="reward"
                icon={option.icon ? <img className="room__card-ico" src={assetUrl(option.icon) ?? ""} alt="" /> : undefined}
                badge={option.badge}
                title={<span style={{ color: ink(option.color) }}>{option.title}</span>}
                desc={<Rich text={option.description ?? ""} />}
                actions={
                  <button type="button" className="sc2-btn" disabled={preview} onClick={() => pick(option.id)}>
                    <span className="sc2-btn__glow" aria-hidden="true" />
                    {t("story.reward.claim")}
                  </button>
                }
              />
            ))}
            {options.length === 0 ? <Empty text={t("story.reward.empty")} /> : null}
          </div>

          {/* 完成补给（navigation，id 是空串：supply_cache.claim 认 key=="" 且已无报价）；没有导航项时退回航线。 */}
          <footer className="room__foot">
            {nav.length ? (
              nav.map((item) => (
                <Button key={item.id || "done"} variant="primary" onClick={() => pick(item.id)}>
                  {item.title}
                </Button>
              ))
            ) : (
              <Button onClick={() => closePanel("choices")}>
                {t("story.choices.back")}
              </Button>
            )}
          </footer>
        </div>
      </div>
    );
  }

  // event / outcome 帧按 open_scene 摆：场景画铺满，叙事列落在右侧浮层里。
  // gift 帧没有场景画（actions/events.py 的 gift_scene），仍走 event_shell 的竖排插图块。
  const resolved = options.length === 0;
  const art = assetUrl(frame.art);
  const scene = frame.scene === "event" || frame.scene === "outcome";

  return (
    <div className="story-frame">
      {/* 非场景帧（馈赠）是 event_shell 的 panel(root)（slay_room_ui.py:61），场景帧是透明底 ModalView。 */}
      <div className={"story-modal story-modal--scene" + (scene ? " story-modal--scene-full" : " sc2-panel")}>
        <div className={"event" + (scene ? " event--scene" : "")}>
          {scene ? (
            art ? <img className="event__scene" src={art} alt="" /> : null
          ) : (
            <div className="event__illus sc2-panel">
              {art
                ? <img className="event__img" src={art} alt="" />
                : <span className="event__placeholder">{t("story.choices.placeholder")}</span>}
              <span className="event__crt" aria-hidden="true" />
            </div>
          )}

          <div className="event__overlay">
            <header className="event__head">
              <h2 className="event__title">{frame.title}</h2>
              <span className="event__status">{credits === undefined ? "" : t("shop.credits") + credits}</span>
            </header>

            <div className="slay-scroll event__body">
              {frame.story ? <p className="event__prose"><Rich text={frame.story} /></p> : null}
              {options.map((option) => (
                <Card
                  key={option.id}
                  className={"event__option" + (option.available === false ? " is-off" : "")}
                  layout="stack"
                  disabled={option.available === false}
                  onSelect={() => pick(option.id)}
                  icon={option.icon ? <img className="event__opt-ico" src={assetUrl(option.icon) ?? ""} alt="" /> : undefined}
                  title={
                    <>
                      {option.title}
                      {option.badge ? <span className="event__badge">{" · " + option.badge}</span> : null}
                    </>
                  }
                  desc={<Rich text={option.description} />}
                />
              ))}
            </div>

            <footer className="event__footer">
              <Button onClick={() => closePanel("choices")}>{resolved ? t("story.choices.continue") : t("story.choices.back")}</Button>
            </footer>
          </div>
        </div>
      </div>
    </div>
  );
}

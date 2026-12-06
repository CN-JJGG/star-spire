import { useEffect } from "react";
import { closePanel, setState, useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { assetUrl, Rich } from "./parts";
import { isReward, type SceneFrame } from "./types";
import "./story.css";

/**
 * 事件场景 —— 移植 slay_room_ui.event_shell() + event_option()，交互取自 slay_event_scene.open_scene。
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
 */

export function Choices() {
  useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const session = useSession();
  const frame = session.choices as SceneFrame | null;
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
      if (option?.available) pick(option.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [frame]);

  if (!frame || reward) return null;

  const options = frame.options ?? [];
  // 物资领取帧用 collect（session.py 的 action in ("stored","collect") 分支），其余用 choose。
  const pick = (option: string) =>
    command === "collect" ? send({ action: "collect", option }) : send({ action: "choose", option });
  // outcome 帧没有选项（Kivy 的 resolved 状态），页脚改文案。
  const resolved = options.length === 0;
  const art = assetUrl(frame.art);

  return (
    <div className="story-frame">
      <div className="story-modal story-modal--scene">
        <div className="event">
          <header className="event__head">
            <h2 className="event__title">{frame.title}</h2>
            <span className="event__status">{credits === undefined ? "" : t("shop.credits") + credits}</span>
          </header>

          <div className="event__illus">
            {art
              ? <img className="event__img" src={art} alt="" />
              : <span className="event__placeholder">{t("story.choices.placeholder")}</span>}
            <span className="event__crt" aria-hidden="true" />
          </div>

          <div className="slay-scroll event__body">
            {frame.story ? <p className="event__prose"><Rich text={frame.story} /></p> : null}
            {options.map((option) => (
              <Card
                key={option.id}
                className={"event__option" + (option.available ? "" : " is-off")}
                layout="stack"
                disabled={!option.available}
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
  );
}

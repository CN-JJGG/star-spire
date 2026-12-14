/**
 * 事件详情浮窗（Encounter.cs:52-81）。
 *
 * 功能一项不少：说明正文、关联科技列表（带图标与拥有态，点一行按 key 再要一份详情）、整行宽的「关闭」。
 * 视觉按美化阶段重做：走指挥官控件层，旧的 DefaultAction 换掉；浮窗本身的开关与 Esc 语义照 OverlayPanel.cs，不在这里动。
 */
import type { Action } from "../../protocol/actions";
import type { EventDetailFrame } from "../../protocol/frames";
import { Button, Card, CommanderScope, ItemIcon, SectionHeader } from "../../ui";
import { EventText, field } from "./parts";
import "./choices.css";

type Sender = (action: Action) => void;

/** 带拥有态的图标：未拥有时灰化压暗、描边退成中性线（Market.cs:115-125 的未拥有态）。 */
export function OwnedIcon({ icon, quality, owned }: { icon: string | null; quality: number; owned: boolean }) {
  return (
    <span className="ed-owned" data-owned={owned ? "true" : "false"}>
      <ItemIcon icon={icon} quality={quality} size={28} />
    </span>
  );
}

export function EventDetail({
  frame,
  commander,
  send,
  close,
}: {
  frame: EventDetailFrame;
  commander: string;
  send: Sender;
  close: () => void;
}) {
  const related = frame.related ?? [];
  return (
    <CommanderScope id={commander} className="ed-root">
      <div className="ed-scroll">
        <div className="ed-head">
          {typeof frame.quality === "number" ? <ItemIcon icon={frame.icon ?? null} quality={frame.quality} size={44} /> : null}
          <EventText markup={field(frame.description)} size={16} onRef={(key) => send({ action: "event_detail", key })} />
        </div>
        {related.length > 0 ? <SectionHeader title="关联科技" sub={String(related.length)} /> : null}
        {related.map((entry) => (
          <Card key={entry.key} className="ed-related" interactive hoverSound={null}>
            <button type="button" className="ed-related-hit" onClick={() => send({ action: "event_detail", key: entry.key })}>
              <OwnedIcon icon={entry.icon ?? null} quality={entry.quality ?? 1} owned={entry.owned !== false} />
              <span className="ed-related-label" data-owned={entry.owned ? "true" : "false"}>
                {field(entry.title)}
              </span>
            </button>
          </Card>
        ))}
      </div>
      {/* Encounter.cs:78 —— Dock.Bottom 的关闭钮横贯整行。 */}
      <Button block sound={null} onClick={close}>
        关闭
      </Button>
    </CommanderScope>
  );
}

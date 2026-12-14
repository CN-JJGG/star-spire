/**
 * 列表式选项房间（BridgeWindow.xaml.cs:132-154 ShowRoom 的 RoomList 分支，xaml:125-133）。
 *
 * 功能一项不少：标题、选项列表、选中项说明、「确认选择」、「返回航线」（reward 帧不显示返回）。
 * 视觉按美化阶段重做：不再借用旧设置页签，选项与奖励卡共用同一套 Card 与选中反馈，
 * 确认动作与领取钮共用同一个 Button 控件。
 */
import { useEffect, useState } from "react";
import type { Action } from "../../protocol/actions";
import type { ChoiceOption, ChoicesFrame } from "../../protocol/frames";
import { Button, Card, CommanderScope, Plate, SectionHeader } from "../../ui";
import { field } from "./parts";
import "./choices.css";

type Sender = (action: Action) => Promise<void>;

/** 一个选项：整张卡就是按钮，选中由 Card 的 data-selected 出反馈。 */
export function RoomOption({ title, selected, onSelect }: { title: string; selected: boolean; onSelect: () => void }) {
  return (
    <Card className="rm-option" interactive selected={selected} hoverSound={null}>
      <button type="button" role="option" aria-selected={selected} className="rm-option-hit" onClick={onSelect}>
        <span className="rm-option-mark" aria-hidden />
        <span className="rm-option-title">{title}</span>
      </button>
    </Card>
  );
}

export function Room({ frame, commander, send }: { frame: ChoicesFrame; commander: string; send: Sender }) {
  const [busy, setBusy] = useState(false);
  /** xaml.cs:152-153 —— 每帧 ShowRoom 都按 SelectedItem 复位 ConfirmChoice。 */
  useEffect(() => setBusy(false), [frame.seq]);
  const options = frame.options ?? [];
  /** xaml.cs:133-134 —— 默认 choose；reward 帧发 reward（只读 option，session.py:477-483）。 */
  const command = frame.command ?? "choose";
  const [selected, setSelected] = useState(0);
  useEffect(() => setSelected(0), [frame.seq]); // xaml.cs:144 Options.SelectedIndex=0

  /** xaml.cs:157-158 —— 先锁 ConfirmChoice 再按 choiceCommand 原样发（session.py:470-476 的 collect 也走这条）。 */
  const choose = (option: ChoiceOption) => {
    if (busy) return;
    setBusy(true);
    void send({ action: command, mission: frame.mission, option: option.id } as unknown as Action).catch(() => setBusy(false));
  };
  const current = options[selected];

  return (
    <CommanderScope id={commander} className="rm-root">
      {/* data-story 挂在内层：CommanderScope 只转发 className / style，不透传别的属性 */}
      <div className="rm-shell" data-story="room">
        <div className="rm-head">
          <SectionHeader title={field(frame.title)} sub={String(options.length)} />
        </div>
        <div className="rm-options" role="listbox" aria-label={field(frame.title)}>
          {options.map((option, index) => (
            <RoomOption key={option.id} title={field(option.title)} selected={index === selected} onSelect={() => setSelected(index)} />
          ))}
        </div>
        <Plate className="rm-detail">{field(current?.description)}</Plate>
        <div className="rm-actions">
          {/* xaml.cs:149 —— ConfirmChoice.IsEnabled = Options.SelectedItem != null */}
          <Button variant="primary" sound="Push" disabled={busy || !current} onClick={() => current && choose(current)}>
            确认选择
          </Button>
          {/*
            xaml.cs:146 在 choiceCommand == 'reward' 时藏起 ReturnFromRoom，等于「不领奖就不能走」。
            胜利结算与下一关的解锁都不依赖领取，所以奖励房间也保留返回：refresh 回到星图，
            没领的奖励留在 route 帧的 rewardsPending 里，顶栏随时能再打开。
          */}
          <Button sound={null} disabled={busy} onClick={() => send({ action: "refresh" })}>
            返回航线
          </Button>
        </div>
      </div>
    </CommanderScope>
  );
}

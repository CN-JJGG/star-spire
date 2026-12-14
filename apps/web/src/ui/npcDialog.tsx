import { highlightDescription } from "./textHighlights";
import { useId, type ComponentProps, type ReactNode } from "react";
import { Button, Frame, parsePaths } from "./cosmic";
import { HudButton } from "./hud";
import "./npcDialog.css";

/**
 * NPC 对话框（事件场景 Encounter.cs:112-180 的视觉层）—— 用 cosmic-ui 的 Frame / Button 搭。
 *
 * 标题、正文、选项、底部动作都在同一个对话框里：外框是 cosmic 的 Frame（两层描边 + 左上 / 右下切角），
 * 选项是 cosmic 的 Button（悬停时外框与文字一起发光），数字键角标照 Encounter.cs:160-166。
 * 行为（Esc、数字键、choose / refresh / event_detail）全由屏幕给，这一层只管长相。
 */

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

/** 外框：外层切角 16，内层细线内缩 4（cosmic 的路径支持 "100% - N" 表达式） */
const DIALOG_FRAME = parsePaths(
  '[{"style":{"strokeWidth":"1","stroke":"var(--color-frame-1-stroke)","fill":"var(--color-frame-1-fill)"},"path":[["M","16","0"],["L","100%","0"],["L","100%","100% - 16"],["L","100% - 16","100%"],["L","0","100%"],["L","0","16"],["L","16","0"]]},{"style":{"strokeWidth":"1","stroke":"var(--color-frame-2-stroke)","fill":"none"},"path":[["M","20","4"],["L","100% - 4","4"],["L","100% - 4","100% - 20"],["L","100% - 20","100% - 4"],["L","4","100% - 4"],["L","4","20"],["L","20","4"]]}]',
);
/** 选项：切角 10 */
const CHOICE_FRAME = parsePaths(
  '[{"style":{"strokeWidth":"1","stroke":"var(--color-frame-1-stroke)","fill":"var(--color-frame-1-fill)"},"path":[["M","10","0"],["L","100%","0"],["L","100%","100% - 10"],["L","100% - 10","100%"],["L","0","100%"],["L","0","10"],["L","10","0"]]}]',
);

export interface NpcDialogProps extends Omit<ComponentProps<"div">, "title"> {
  /** 说话人 / 事件标题；没有就不画标题行 */
  title?: ReactNode;
}

/** 对话框外壳：标题 + 正文 + 选项 + 底部动作。 */
export function NpcDialog({ title, className, children, ...props }: NpcDialogProps) {
  return (
    <div {...props} className={cx("ss-npc", className)}>
      <Frame paths={DIALOG_FRAME} />
      <div className="ss-npc__body">
        {title != null && <div className="ss-npc__title">{title}</div>}
        {children}
      </div>
    </div>
  );
}

export interface NpcChoiceProps extends Omit<ComponentProps<typeof Button>, "children" | "title"> {
  icon?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  /** 数字键角标 */
  hotkey?: ReactNode;
}

/** 一个选项：图标 + 标题 + 说明 + 数字键角标。 */
export function NpcChoice({ icon, title, description, hotkey, className, ...props }: NpcChoiceProps) {
  const titleId = useId();
  return (
    <div className={cx("ss-npc-choice-wrap", className)}>
      <Button customPaths={[CHOICE_FRAME]} className="ss-npc-choice" aria-labelledby={titleId} {...props} />
      <span className="ss-npc-choice__row">
        {icon}
        <span className="ss-npc-choice__copy">
          <span className="ss-npc-choice__title" id={titleId}>{title}</span>
          {typeof description === "string" ? highlightDescription(description) : description}
        </span>
        {hotkey != null && <span className="ss-npc-choice__key">{hotkey}</span>}
      </span>
    </div>
  );
}

/**
 * 对话框底部的动作钮（返回航线 / 继续航行）—— 和全站其它按钮同一套 HUD 皮肤。
 * 外层 span 只借 .ss-hud 的令牌（按钮皮肤都挂在 .ss-hud 下面），不引 Provider。
 */
export function NpcAction({ className, children, ...props }: ComponentProps<typeof HudButton>) {
  return (
    <span className={cx("ss-hud ss-npc-action", className)}>
      <HudButton tone="action" block={false} {...props}>
        {children}
      </HudButton>
    </span>
  );
}

import { useEffect, useRef } from "react";
import { useSession } from "../session/client";
import { useFrames } from "../session/store";
import { DefaultAction, overlay } from "../ui";

/**
 * SaveBrowser.cs:29-42 —— 手动存档浮窗。
 *
 * 基线里 `save_prompt` 帧一到就在任意界面弹 `ToolWindow("手动存档", 480, ∞)`（BridgeWindow.xaml.cs:93），
 * 内容是一个 480 宽的 StackPanel、Margin 16,8,16,8：标签「存档名称」+ 预填当前名字的 TextBox（32 高、MaxLength 100）
 * + 1×2 的「保存 / 取消」。保存发 `{action:"save_slot", name}`（session.py:447-449），回车等价于保存。
 */
export function ManualSaveBridge() {
  const { latest } = useFrames();
  const { send } = useSession();
  // 用**帧自己的 seq**判重：`latest` 会一直保留这条帧，按全局 count 判重的话
  // 之后每来一帧都会把模态重新推开（parity-verify 实测 14/24 张图被它压暗）。
  const handled = useRef(-1);

  useEffect(() => {
    const frame = latest.save_prompt;
    const seq = typeof (frame as { seq?: unknown } | null)?.seq === "number" ? (frame as { seq: number }).seq : -1;
    if (!frame || seq === handled.current) return;
    handled.current = seq;
    const suggested = typeof (frame as { name?: unknown }).name === "string" ? (frame as { name: string }).name : "";
    overlay.push({
      title: "手动存档",
      width: 480,
      render: (handle) => <ManualSaveBody suggested={suggested} onSave={(name) => { handle.close(); send({ action: "save_slot", name }); }} onCancel={() => handle.close()} />,
    });
  }, [latest.save_prompt, send]);

  return null;
}

function ManualSaveBody({ suggested, onSave, onCancel }: { suggested: string; onSave: (name: string) => void; onCancel: () => void }) {
  const input = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);
  return (
    <div style={{ margin: "8px 16px", display: "flex", flexDirection: "column" }}>
      <div style={{ margin: "0 0 6px" }}>存档名称</div>
      <input
        ref={input}
        defaultValue={suggested}
        maxLength={100}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            onSave((e.target as HTMLInputElement).value);
          }
        }}
        style={{
          height: 32,
          padding: "6px 9px",
          boxSizing: "border-box",
          background: "#080F19",
          color: "#E6F5FF",
          border: "1px solid #406279",
          borderRadius: 0,
          fontSize: 13.5,
          fontFamily: "inherit",
        }}
      />
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 0, margin: "10px 0 0" }}>
        <DefaultAction onClick={() => onSave(input.current?.value ?? suggested)}>保存</DefaultAction>
        <DefaultAction onClick={onCancel}>取消</DefaultAction>
      </div>
    </div>
  );
}

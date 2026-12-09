import { useNavigate } from "react-router-dom";
import { curtain, HudFrame, usePresence } from "../../ui";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import { api } from "../../session/http";
import { useJourneyMenu } from "../../shell/useJourneyMenu";
import { openConsole } from "../console";
import { showNotice } from "../../ui/notify";
import { BusyModal } from "./BusyModal";
import { CommanderScreen } from "./CommanderScreen";
import { CustomDifficultyPanel } from "./CustomDifficulty";
import { DifficultyStep } from "./DifficultyStep";
import { ProfileStep } from "./ExtraStep";
import { StartStep } from "./StartStep";
import { isPreviewOnly, MODES, OFFICERS, PRESETS } from "./data";
import { difficultyList, playerName, presetMode, setupRequest, validateLobby, type CustomPreset, type JourneyForm } from "./journey";
import { useSetup } from "./useSetup";
import { useState } from "react";

/**
 * 开局流程：选指挥官 → 旅程设置（模式 / 难度 / 自定义难度）→ 生成中 → /session/{id}/route。
 *
 * 一处进一处出：本文件只做状态编排与提交，布局在 CommanderScreen，
 * 模式/难度窗在 DifficultyStep，玩家资料在 ExtraStep，自定义难度在 CustomDifficulty，
 * 等待窗在 BusyModal。提交体照 CommanderLobby.SetupRequest（JourneySetup.cs:51-57）。
 */
export default function SetupScreen() {
  const { state, setState, saveCustom } = useSetup();
  const navigate = useNavigate();

  const [selected, setSelected] = useState(OFFICERS[0]?.Id ?? "raynor");
  const [tab, setTab] = useState<"info" | "units" | "supplies">("info");
  const [dialog, setDialog] = useState<null | "mode" | "difficulty" | "custom" | "profile" | "start">(null);
  /** 页内浮窗关掉后多挂一小会儿播淡出（关掉动画时立刻卸载）。 */
  const presence = usePresence(dialog);
  /** 开始浮窗里的校验提示（种子填错等）。 */
  const [startError, setStartError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const returnHome = () => navigate("/home");
  useJourneyMenu({
    onSettings: () => navigate("/settings"),
    onConsole: openConsole,
    onReturnHome: returnHome,
    shortcut: !busy,
    dismissFirst: dialog ? () => setDialog(null) : undefined,
  });

  const officer = OFFICERS.find((o) => o.Id === selected);
  const mode = MODES[state.modeIndex].id;
  const entries = difficultyList(PRESETS, state.customs, mode);
  const current = entries[state.presetIndex] ?? entries[0];
  const form: JourneyForm = { name: state.name, seed: state.seed, mode, preset: state.presetIndex, player: state.player, avatar: state.avatar, customs: state.customs };
  /** 右上角显示的名字：玩家名优先，留空则用当前指挥官的名字（后端拿的是同一个值）。 */
  const shown = playerName(state.player, officer?.Id);
  /** 右上角头像：没手动选过就跟随当前指挥官。 */
  const avatar = state.avatar ?? officer?.Id ?? "raynor";

  /** CommanderLobby.cs:59 —— LobbyHint 的常规文案。 */
  const baseHint = officer
    ? state.modeIndex === 0
      ? "选择指挥官与初始配置。"
      : "标准模式共 30 层。招募间隔见所选指挥官的单位池。"
    : "正在读取旅程预设…";

  /** BridgeWindow.xaml.cs:163-183 Generate() —— 提交生成请求，成功后进星图。 */
  const start = async () => {
    if (!officer || busy) return;
    const invalid = validateLobby(officer.Id, state.seed, state.ready);
    if (invalid) {
      setStartError(invalid);
      return;
    }
    setStartError(null);
    setDialog(null);
    setBusy("群岛正在生成种子与服务器文件…");
    try {
      if (isFixturesEnabled()) {
        // 离线预览：不假装生成成功，但让 /route 能在空后端下被打开。
        await curtain.cover();
        navigate(`/session/${encodeURIComponent(FIXTURE_JOURNEYS.items[0].id)}/route`);
        return;
      }
      const { id } = await api.createJourney(setupRequest(officer.Id, form, PRESETS));
      // 幕布先盖到全不透明再换屏：星图首帧到了、预加载时间够了，幕布自己淡出。
      await curtain.cover();
      navigate(`/session/${encodeURIComponent(id)}/route`);
    } catch (error) {
      showNotice(error instanceof Error ? error.message : String(error), "生成失败");
    } finally {
      setBusy(null);
    }
  };

  /** CustomDifficulty.cs:89-94 —— 存盘后回到难度列表并选中新档。自定义难度是页内浮窗，和其它几扇一样吃本页的缩放与主题色。 */
  const saveCustomDifficulty = (preset: CustomPreset) => {
    void saveCustom(preset).then((saved) => {
      if (!saved) showNotice("预设已应用，但未能写入配置文件。", "自定义难度");
      setDialog("difficulty");
      const visible = [...state.customs.filter((p) => presetMode(p) === mode && p.Name !== preset.Name), preset];
      setState((s) => ({ ...s, presetIndex: PRESETS.length + Math.max(0, visible.findIndex((p) => p.Name === preset.Name)) }));
    });
  };

  return (
    <>
      <CommanderScreen
        officer={officer}
        officers={OFFICERS}
        tab={tab}
        player={shown}
        avatar={avatar}
        modeLabel={MODES[state.modeIndex].name}
        difficultyLabel={current?.name ?? ""}
        hint={baseHint}
        canStart={state.ready && !!officer && !isPreviewOnly(officer.Id)}
        busy={!!busy}
        onSelect={(o) => setSelected(o.Id)}
        onTab={setTab}
        onBack={returnHome}
        onProfile={() => setDialog("profile")}
        onMode={() => setDialog("mode")}
        onDifficulty={() => setDialog("difficulty")}
        onStart={() => {
          setStartError(null);
          setDialog("start");
        }}
      >
        <div className="ss-setup__dialogs" data-closing={presence.closing ? "" : undefined}>
        {presence.value === "mode" && (
          <DifficultyStep
            key={`mode-${state.modeIndex}`}
            kind="mode"
            modeIndex={state.modeIndex}
            presetIndex={state.presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onCustomize={() => setDialog("custom")}
            onConfirm={(i) => {
              /** CommanderLobby.cs:320-322 —— 换模式时难度回到当前档在 PRESETS 里的下标。 */
              setState((s) => ({ ...s, modeIndex: i, presetIndex: entries[s.presetIndex]?.index ?? s.presetIndex }));
              setDialog(null);
            }}
          />
        )}
        {presence.value === "difficulty" && (
          <DifficultyStep
            key={`difficulty-${state.presetIndex}`}
            kind="difficulty"
            modeIndex={state.modeIndex}
            presetIndex={state.presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onCustomize={() => setDialog("custom")}
            onConfirm={(i) => {
              setState((s) => ({ ...s, presetIndex: i }));
              setDialog(null);
            }}
          />
        )}
        {presence.value === "custom" && (
          <div
            className="ss-setup__dialog"
            tabIndex={-1}
            autoFocus
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.stopPropagation();
                setDialog("difficulty");
              }
            }}
          >
            <HudFrame className="ss-setup__dialog-frame ss-setup__dialog-frame--custom" title="自定义难度" meta="CUSTOM">
              <CustomDifficultyPanel
                defaults={PRESETS}
                entries={entries}
                mode={mode}
                selectedIndex={state.presetIndex}
                onCancel={() => setDialog("difficulty")}
                onSave={saveCustomDifficulty}
              />
            </HudFrame>
          </div>
        )}
        {presence.value === "profile" && (
          <ProfileStep
            player={state.player}
            avatar={avatar}
            officers={OFFICERS}
            onCancel={() => setDialog(null)}
            onCommit={(name, picked, changed) => {
              const player = name.trim();
              const fixed = changed ? picked : state.avatar;
              setState((s) => ({ ...s, player, avatar: fixed }));
              setDialog(null);
            }}
          />
        )}
        {presence.value === "start" && (
          <StartStep
            name={state.name}
            seed={state.seed}
            summary={`${officer?.Name ?? ""} · ${MODES[state.modeIndex].name} · ${current?.name ?? ""}`}
            error={startError}
            busy={!!busy}
            onName={(v) => setState((s) => ({ ...s, name: v }))}
            onSeed={(v) => setState((s) => ({ ...s, seed: v }))}
            onConfirm={() => void start()}
            onCancel={() => setDialog(null)}
          />
        )}
        </div>
      </CommanderScreen>

      <BusyModal open={!!busy} hint={busy ?? ""} />
    </>
  );
}

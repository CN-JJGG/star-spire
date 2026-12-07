import { useNavigate } from "react-router-dom";
import { overlay } from "../../ui";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import { api } from "../../session/http";
import { showNotice } from "../../ui/notify";
import { BusyModal } from "./BusyModal";
import { CommanderScreen } from "./CommanderScreen";
import { CustomDifficultyPanel } from "./CustomDifficulty";
import { DifficultyStep } from "./DifficultyStep";
import { ProfileStep } from "./ExtraStep";
import { isPreviewOnly, MODES, OFFICERS, PRESETS } from "./data";
import { difficultyList, presetMode, setupRequest, validateLobby, type JourneyForm } from "./journey";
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
  const { state, setState, setPlayer, saveCustom } = useSetup();
  const navigate = useNavigate();

  const [selected, setSelected] = useState(OFFICERS[0]?.Id ?? "raynor");
  const [tab, setTab] = useState<"info" | "units" | "supplies">("info");
  const [dialog, setDialog] = useState<null | "mode" | "difficulty" | "profile">(null);
  const [hint, setHint] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const officer = OFFICERS.find((o) => o.Id === selected);
  const mode = MODES[state.modeIndex].id;
  const entries = difficultyList(PRESETS, state.customs, mode);
  const current = entries[state.presetIndex] ?? entries[0];
  const form: JourneyForm = { name: state.name, seed: state.seed, mode, preset: state.presetIndex, player: state.player, customs: state.customs };

  /** CommanderLobby.cs:59 —— LobbyHint 的常规文案；校验失败时覆盖它（CommanderLobby.cs:49/65）。 */
  const baseHint = officer
    ? validateLobby(officer.Id, state.seed, state.ready) ?? (state.modeIndex === 0 ? "选择指挥官与初始配置。" : "标准模式共 30 层。招募间隔见所选指挥官的单位池。")
    : "正在读取旅程预设…";

  /** BridgeWindow.xaml.cs:163-183 Generate() —— 提交生成请求，成功后进星图。 */
  const start = async () => {
    if (!officer || busy) return;
    const invalid = validateLobby(officer.Id, state.seed, state.ready);
    if (invalid) {
      setHint(invalid);
      return;
    }
    setBusy("群岛正在生成种子与服务器文件…");
    try {
      if (isFixturesEnabled()) {
        // 离线预览：不假装生成成功，但让 /route 能在空后端下被打开。
        navigate(`/session/${encodeURIComponent(FIXTURE_JOURNEYS.items[0].id)}/route`);
        return;
      }
      const { id } = await api.createJourney(setupRequest(officer.Id, form, PRESETS));
      navigate(`/session/${encodeURIComponent(id)}/route`);
    } catch (error) {
      showNotice(error instanceof Error ? error.message : String(error), "生成失败");
    } finally {
      setBusy(null);
    }
  };

  /** CustomDifficulty.cs:89-94 —— 存盘后回到难度列表并选中新档。 */
  const openCustomDifficulty = () => {
    overlay.push({
      title: "自定义难度",
      width: 560,
      height: 540,
      render: (handle) => (
        <CustomDifficultyPanel
          defaults={PRESETS}
          entries={entries}
          mode={mode}
          selectedIndex={state.presetIndex}
          onCancel={handle.close}
          onSave={(preset) => {
            void saveCustom(preset).then((saved) => {
              if (!saved) showNotice("预设已应用，但未能写入配置文件。", "自定义难度");
              handle.close();
              setDialog("difficulty");
              const visible = [...state.customs.filter((p) => presetMode(p) === mode && p.Name !== preset.Name), preset];
              setState((s) => ({ ...s, presetIndex: PRESETS.length + Math.max(0, visible.findIndex((p) => p.Name === preset.Name)) }));
            });
          }}
        />
      ),
    });
  };

  return (
    <>
      <CommanderScreen
        officer={officer}
        officers={OFFICERS}
        tab={tab}
        player={state.player}
        avatar={state.avatar}
        name={state.name}
        seed={state.seed}
        modeLabel={MODES[state.modeIndex].name}
        difficultyLabel={current?.name ?? ""}
        hint={hint ?? baseHint}
        canStart={state.ready && !!officer && !isPreviewOnly(officer.Id)}
        busy={!!busy}
        onSelect={(o) => {
          setSelected(o.Id);
          setHint(null);
        }}
        onTab={setTab}
        onBack={() => navigate("/home")}
        onProfile={() => setDialog("profile")}
        onName={(v) => setState((s) => ({ ...s, name: v }))}
        onSeed={(v) => setState((s) => ({ ...s, seed: v }))}
        onMode={() => setDialog("mode")}
        onDifficulty={() => setDialog("difficulty")}
        onStart={start}
      >
        {dialog === "mode" && (
          <DifficultyStep
            key={`mode-${state.modeIndex}`}
            kind="mode"
            modeIndex={state.modeIndex}
            presetIndex={state.presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onCustomize={openCustomDifficulty}
            onConfirm={(i) => {
              /** CommanderLobby.cs:320-322 —— 换模式时难度回到当前档在 PRESETS 里的下标。 */
              setState((s) => ({ ...s, modeIndex: i, presetIndex: entries[s.presetIndex]?.index ?? s.presetIndex }));
              setDialog(null);
            }}
          />
        )}
        {dialog === "difficulty" && (
          <DifficultyStep
            key={`difficulty-${state.presetIndex}`}
            kind="difficulty"
            modeIndex={state.modeIndex}
            presetIndex={state.presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onCustomize={openCustomDifficulty}
            onConfirm={(i) => {
              setState((s) => ({ ...s, presetIndex: i }));
              setDialog(null);
            }}
          />
        )}
        {dialog === "profile" && (
          <ProfileStep
            player={state.player}
            avatar={state.avatar}
            officers={OFFICERS}
            onCancel={() => setDialog(null)}
            onCommit={(name, avatar) => {
              /** CommanderLobby.cs:331-332 —— 名字进 desktop_profile.json（头像同存一个键）。 */
              setPlayer(name.trim() || "Player");
              setState((s) => ({ ...s, avatar }));
              void api.saveConfig("desktop_profile", { name: name.trim() || "Player", avatar }).catch(() => undefined);
              setDialog(null);
            }}
          />
        )}
      </CommanderScreen>

      <BusyModal open={!!busy} hint={busy ?? ""} />
    </>
  );
}

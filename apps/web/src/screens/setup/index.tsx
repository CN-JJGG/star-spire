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
import type { LabState } from "../../ui/assembly";
import { isPreviewOnly, MODES, OFFICERS, PRESETS } from "./data";
import { playerName, setupRequest, validateLobby, type CustomPreset, type JourneyForm } from "./journey";
import { useSetup } from "./useSetup";
import { useEffect, useState } from "react";

/**
 * 开局流程：选指挥官 → 旅程设置（模式 / 难度 / 自定义难度）→ 生成中 → /session/{id}/route。
 *
 * 一处进一处出：本文件只做状态编排与提交，布局在 CommanderScreen，
 * 模式/难度窗在 DifficultyStep，玩家资料在 ExtraStep，自定义难度在 CustomDifficulty，
 * 等待窗在 BusyModal。提交体照 CommanderLobby.SetupRequest（JourneySetup.cs:51-57）。
 */
export default function SetupScreen() {
  const [selected, setSelected] = useState(OFFICERS[0]?.Id ?? "raynor");
  const { state, setState, mode, entries, presetIndex, selectMode, selectDifficulty, updateCustoms } = useSetup(selected);
  const navigate = useNavigate();
  const [lab, setLab] = useState<LabState>({ unlocked: false, plan: null });
  useEffect(() => {
    const req = new AbortController();
    const unlock = (e: Event) => {
      req.abort();
      setLab({ unlocked: true, plan: (e as CustomEvent).detail });
    };
    window.addEventListener("spire-abathur-unlocked", unlock);
    if (!isFixturesEnabled()) void api.abathurLab(req.signal).then(data => {
      if (!req.signal.aborted) setLab(data);
    }).catch(() => {});
    return () => { req.abort(); window.removeEventListener("spire-abathur-unlocked", unlock); };
  }, []);
  const [dehakaUnlocked, setDehakaUnlocked] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    const unlock = () => setDehakaUnlocked(true);
    window.addEventListener("spire-dehaka-unlocked", unlock);
    if (!isFixturesEnabled()) {
      void api.dehakaLab(request.signal).then((state) => {
        if (state.unlocked) unlock();
      }).catch(() => { /* Retain preview until the backend confirms the unlock. */ });
    }
    return () => {
      request.abort();
      window.removeEventListener("spire-dehaka-unlocked", unlock);
    };
  }, []);
  /** 已通关一周目的指挥官（解锁链：雷诺 / 凯瑞甘 / 阿塔尼斯初始可用 → 任意一位通关即可解锁蒙斯克）。 */
  /** 开发预览：?cleared=raynor,kerrigan 顶掉后端进度（出图用，不出现在生产构建）。 */
  const devCleared = import.meta.env.DEV ? new URLSearchParams(location.search).get("cleared") : null;
  const [cleared, setCleared] = useState<string[]>(() => (devCleared ? devCleared.split(",").filter(Boolean) : []));
  /** 是否已成功读取后端进度；读取失败时不由前端限制指挥官选择，交由后端 COMMANDER_LOCKED 兜底。 */
  const [progressKnown, setProgressKnown] = useState(() => isFixturesEnabled() || devCleared !== null);
  useEffect(() => {
    if (isFixturesEnabled() || devCleared !== null) return;
    const request = new AbortController();
    const refresh = () => void api.progression(request.signal).then((state) => {
      if (request.signal.aborted) return;
      setProgressKnown(true);
      if (Array.isArray(state.cleared)) setCleared(prev => [...new Set([...prev, ...state.cleared, ...state.unlocked.map(id => "unlocked:" + id)])]);
    }).catch(() => { /* 读取失败时按未知处理，由后端 403 COMMANDER_LOCKED 兜底。 */ });
    refresh();
    window.addEventListener("spire-main-unlocked", refresh);
    return () => {
      request.abort();
      window.removeEventListener("spire-main-unlocked", refresh);
    };
  }, []);
  /** 进度未知（接口失败）时将主线指挥官视为已解锁，避免前端单独拦截（前三位本来就可用，只剩蒙斯克）。 */
  const gatingCleared = progressKnown ? cleared : ["kerrigan", "artanis", "mengsk"].map(id => "unlocked:" + id);
  const [stukovUnlocked, setStukovUnlocked] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    const unlock = () => setStukovUnlocked(true);
    window.addEventListener("spire-stukov-unlocked", unlock);
    if (!isFixturesEnabled()) {
      void api.stukovLab(request.signal).then((state) => {
        if (state.unlocked) unlock();
      }).catch(() => { /* Retain preview until the backend confirms the unlock. */ });
    }
    return () => {
      request.abort();
      window.removeEventListener("spire-stukov-unlocked", unlock);
    };
  }, []);
  const [tab, setTab] = useState<"info" | "units" | "supplies">("info");
  const [dialog, setDialog] = useState<null | "mode" | "difficulty" | "custom" | "profile" | "start">(null);
  const [editorSource, setEditorSource] = useState(0);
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
  const modeIndex = MODES.findIndex((entry) => entry.id === mode);
  const [nightmareEnabled, setNightmare] = useState(false);
  const nightmare = mode === "expedition" && nightmareEnabled;
  /** 七咒之梦魇锁定在梦魇档（PRESETS[5]，因子数量与减半前的残酷档持平）。 */
  const effectivePreset = nightmare ? entries.findIndex((e) => !e.custom && e.index === 5) : presetIndex;
  const current = entries[effectivePreset] ?? entries[0];
  const form: JourneyForm = { name: state.name, seed: state.seed, mode, preset: effectivePreset, player: state.player, avatar: state.avatar, customs: state.customs };
  /** 右上角显示的名字：玩家名优先，留空则用当前指挥官的名字（后端拿的是同一个值）。 */
  const shown = playerName(state.player, officer?.Id);
  /** 右上角头像：没手动选过就跟随当前指挥官。 */
  const avatar = state.avatar ?? officer?.Id ?? "raynor";

  /** CommanderLobby.cs:59 —— LobbyHint 的常规文案。 */
  const baseHint = officer
    ? mode === "expedition"
      ? "选择指挥官与初始配置。"
      : "标准模式共 30 层。招募间隔见所选指挥官的单位池。"
    : "正在读取旅程预设…";

  /** BridgeWindow.xaml.cs:163-183 Generate() —— 提交生成请求，成功后进星图。 */
  const start = async () => {
    if (!officer || busy) return;
    const invalid = validateLobby(officer.Id, state.seed, state.ready, stukovUnlocked, lab.unlocked, dehakaUnlocked, gatingCleared);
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
      const { id } = await api.createJourney({ ...setupRequest(officer.Id, form, PRESETS), nightmare });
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
  const saveCustomDifficulty = async (preset: CustomPreset) => {
    const { items } = await api.saveDifficulty(preset);
    updateCustoms(items, preset);
    setDialog((active) => active === "custom" ? "difficulty" : active);
  };


  return (
    <>
      <CommanderScreen
        abathurUnlocked={lab.unlocked}
        officer={officer}
        officers={OFFICERS}
        tab={tab}
        player={shown}
        avatar={avatar}
        modeLabel={MODES[modeIndex].name}
        difficultyLabel={current?.name ?? ""}
        hint={current?.openingHint ?? baseHint}
        canStart={state.ready && !!officer && !isPreviewOnly(officer.Id, stukovUnlocked, lab.unlocked, dehakaUnlocked, gatingCleared)}
        cleared={gatingCleared}
        stukovUnlocked={stukovUnlocked}
        dehakaUnlocked={dehakaUnlocked}
        busy={!!busy}
        onSelect={(o) => setSelected(o.Id)}
        onTab={setTab}
        onBack={returnHome}
        onProfile={() => setDialog("profile")}
        onMode={() => setDialog("mode")}
        nightmare={nightmare}
        onNightmare={mode === "expedition" ? () => setNightmare((v) => !v) : undefined}
        onDifficulty={() => setDialog("difficulty")}
        onStart={() => {
          setStartError(null);
          setDialog("start");
        }}
      >
        <div className="ss-setup__dialogs" data-closing={presence.closing ? "" : undefined}>
        {presence.value === "mode" && (
          <DifficultyStep
            key={`mode-${mode}`}
            kind="mode"
            modeIndex={modeIndex}
            presetIndex={presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onConfirm={(i) => {
              if (MODES[i]?.available) {
                if (MODES[i].id !== "expedition") setNightmare(false);
                selectMode(MODES[i].id);
              }
              setDialog(null);
            }}
          />
        )}
        {presence.value === "difficulty" && (
          <DifficultyStep
            key={`difficulty-${mode}-${presetIndex}`}
            kind="difficulty"
            modeIndex={modeIndex}
            presetIndex={presetIndex}
            entries={entries}
            onCancel={() => setDialog(null)}
            onCustomize={(index) => {
              setEditorSource(index);
              setDialog("custom");
            }}
            onDelete={async (preset) => {
              const { items } = await api.deleteDifficulty(mode, preset.Name);
              updateCustoms(items);
            }}
            onExport={(preset) => api.exportDifficulty(mode, preset.Name)}
            onConfirm={(i) => {
              if (entries[i]) selectDifficulty(entries[i]);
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
            <HudFrame className="ss-setup__dialog-frame ss-setup__dialog-frame--custom" title="自定义难度" meta={MODES[modeIndex].name}>
              <CustomDifficultyPanel
                entries={entries}
                mode={mode}
                selectedIndex={editorSource}
                onCancel={() => setDialog("difficulty")}
                onSave={saveCustomDifficulty}
                onImport={({ items }) => updateCustoms(items)}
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
            summary={`${officer?.Name ?? ""} · ${MODES[modeIndex].name} · ${current?.name ?? ""}${nightmare ? " · 七咒之梦魇" : ""}`}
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

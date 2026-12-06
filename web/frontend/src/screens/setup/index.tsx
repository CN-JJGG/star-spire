import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Field, Toggle } from "../../ui/blocks";
import { t, useLang, type Key } from "../../i18n";
import { useSession } from "../../session/store";
import { CountControl } from "./CountControl";
import { PresetPanel } from "./PresetPanel";
import {
  COMMANDERS,
  DEFAULT_DRAFT,
  DIFFICULTIES,
  DIFFICULTY_KEY,
  GAME_SPEEDS,
  MAX_LAYERS,
  MIN_LAYERS,
  MODES,
  PORTRAIT_FRAMING,
  PRESETS,
  PREVIEW_COMMANDERS,
  RACE_KEY,
  RACES,
} from "./types";
import type { Commander, CommanderCard, Difficulty, GameSpeed, Mode, Race, RunRequest, SetupDraft } from "./types";
import { randomName } from "./names";
import { requestFromDraft, validateRequest } from "./validate";
import "./setup.css";

export type { RunRequest } from "./types";

type NumberKey = "mutation" | "blessing" | "victory" | "credits" | "itemCredit" | "minMutators" | "minBlessings";

/** 立绘舞台的一层：立绘图 + Kivy 的裁切参数。 */
type Stage = { id: Commander; src: string; ratio: number; face: number };

/** ratio/face_from_top 只交给 CSS 变量，裁切公式写在 setup.css 一处。 */
const stageStyle = (layer: Stage) =>
  ({ "--portrait": `url("${layer.src}")`, "--ratio": layer.ratio, "--face": layer.face }) as CSSProperties;

/**
 * 旅程创建（setup）。布局照抄 slay_setup_layout.build_setup_modules：
 * 模块内边距 12、间距 8，标题 18/高 30；模式模块高 148、可用种族 112、关卡数量 128、指挥官 110。
 * 校验文案逐字照抄 generate.py 的 generation_options()，本层不调用后端，只把 request 交给 onSubmit。
 * 文案一律走 i18n（types.ts 存键，这里 t() 渲染）；错误同样是键。
 *
 * 这里与 Kivy 不等价：
 * - 自定义难度的逐项参数在 Kivy 里是「难度设定」下一页，这里折进难度面板（否则 custom 永远为空）。
 * - 指挥官在 Kivy 是独立选择页且只在冒险模式出现；generate.py 对标准/冒险都要求指挥官，
 *   所以这里两种模式都显示，默认开启指挥官模式。
 * - 难度设定 / 额外设置 / 开发者选项在 Kivy 是三页弹窗（slay_theme.py:507），这里折叠成一页；
 *   额外设置（游戏速度 / 商店栏位 / 开局特权 / 战争迷雾）放在难度面板之后。
 * - 「随机命名」用 names.ts 的本地名字池（后端 slay_run_names.json 的副本，测试比对）。
 */
export function Setup({ onSubmit }: { onSubmit: (r: RunRequest) => void }) {
  const lang = useLang(); // 订阅语言：setLang 之后本屏重渲染。
  // 没有词条的文案（这一批新增的 Kivy 字段）就地写双语，别为几行字去改 i18n 词表。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const [draft, setDraft] = useState<SetupDraft>(DEFAULT_DRAFT);
  const [error, setError] = useState<Key | null>(null);
  const [cards, setCards] = useState<Record<string, CommanderCard>>({});
  const session = useSession();

  // 指挥官名册走 /commanders（server.py 的 GET，只读、不需要会话；同 /journeys 的 HTTP 通道）。
  // 拿不到（直接开 vite 开发、宿主没起后端）就退回本地名字，卡片照常可选。
  useEffect(() => {
    let live = true;
    const url = session.port ? `http://${location.hostname}:${session.port}/commanders` : "/commanders";
    fetch(url)
      .then((response) => (response.ok ? response.json() : { commanders: [] }))
      .then((data: { commanders?: CommanderCard[] }) => {
        if (live && Array.isArray(data.commanders)) {
          setCards(Object.fromEntries(data.commanders.map((card) => [card.id, card])));
        }
      })
      .catch(() => {});
    return () => { live = false; };
  }, [session.port]);

  // 立绘舞台：卡片数据到齐才铺图；换人时旧图淡出、新图淡入（background-image 本身不能过渡）。
  const stage: Stage | null =
    draft.mode !== "endless" && draft.commanderMode && cards[draft.commander]
      ? { id: draft.commander, src: cards[draft.commander].portrait, ...PORTRAIT_FRAMING[draft.commander] }
      : null;
  const [leaving, setLeaving] = useState<Stage | null>(null);
  const shown = useRef<Commander | null>(null);
  useEffect(() => {
    const id = stage?.id ?? null;
    if (shown.current !== null && id !== shown.current) {
      const old = cards[shown.current];
      if (old) setLeaving({ id: shown.current, src: old.portrait, ...PORTRAIT_FRAMING[shown.current] });
    }
    shown.current = id;
  }, [stage?.id, cards]);

  const patch = (value: Partial<SetupDraft>) => setDraft((prev) => ({ ...prev, ...value }));

  const choosePreset = (index: number) => {
    const preset = PRESETS[index];
    setDraft((prev) => ({
      ...prev,
      preset: index,
      customDifficulty: preset.difficulty,
      mutation: preset.mutation_frequency.toFixed(2),
      blessing: preset.blessing_frequency.toFixed(2),
      victory: preset.victory_credit_reward_multiplier.toFixed(2),
      credits: String(preset.starting_credits),
      itemCredit: String(preset.item_credit_reward),
      minMutators: prev.mode === "expedition" ? "2" : "0",
      minBlessings: prev.mode === "expedition" ? "2" : "0",
    }));
  };

  const chooseMode = (mode: Mode) =>
    setDraft((prev) => ({
      ...prev, mode,
      minMutators: mode === "expedition" ? "2" : "0", minBlessings: mode === "expedition" ? "2" : "0",
      // slay_launcher.py:1390 的 mode_changed：切模式时战争迷雾跟着模式走（冒险默认开）。
      fogOfWar: mode === "expedition",
    }));

  const toggleRace = (race: Race) =>
    setDraft((prev) => {
      const races = prev.races.includes(race) ? prev.races.filter((item) => item !== race) : [...prev.races, race];
      // Kivy retain_one_race：至少留一个种族。
      return { ...prev, races: races.length ? races : prev.races };
    });

  const submit = () => {
    const request = requestFromDraft(draft);
    const message = validateRequest(request);
    setError(message);
    if (!message) onSubmit(request);
  };

  const numberField = (label: Key, key: NumberKey) => (
    <Field
      key={key}
      className="setup__field"
      label={t(label)}
      value={draft[key]}
      onChange={(value) => patch({ [key]: value.replace(/[^0-9.]/g, "") } as Partial<SetupDraft>)}
    />
  );

  return (
    <div className={`setup${stage ? " setup--stage" : ""}`}>
      {leaving ? (
        <div key={leaving.id} aria-hidden="true" className="setup__stage setup__stage--out" style={stageStyle(leaving)} />
      ) : null}
      {stage ? <div key={stage.id} aria-hidden="true" className="setup__stage" style={stageStyle(stage)} /> : null}
      <div className="setup__stack slay-scroll">
        <Panel className="setup__module setup__module--mode">
          <h2 className="setup__heading">{t("setup.mode.title")}</h2>
          <div className="setup__modes">
            {MODES.map((mode) => (
              <Button
                key={mode.key}
                className={`setup__mode${draft.mode === mode.key ? " is-active" : ""}`}
                onClick={() => chooseMode(mode.key)}
              >
                <span>{t(mode.label)}</span>
                <small>{t(mode.detail)}</small>
              </Button>
            ))}
          </div>
        </Panel>

        <Panel className="setup__module setup__module--identity">
          <h2 className="setup__heading">{t("setup.identity.title")}</h2>
          <div className="setup__identity">
            <Field className="setup__field" label={t("setup.playerName")} value={draft.player} onChange={(player) => patch({ player })} />
            <div className="setup__nameRow">
              <Field className="setup__field" label={t("setup.saveName")} value={draft.saveName} onChange={(saveName) => patch({ saveName })} />
              <Button onClick={() => patch({ saveName: randomName(lang) })}>{L("随机命名", "Random Name")}</Button>
            </div>
            <Field
              className="setup__field"
              label={t("setup.seed")}
              value={draft.seed}
              onChange={(seed) => patch({ seed: seed.replace(/[^0-9]/g, "") })}
            />
          </div>
        </Panel>

        <PresetPanel
          preset={draft.preset}
          onPreset={choosePreset}
          custom={draft.custom}
          onCustom={(value) => patch({ custom: value })}
        >
          <Field
            className="setup__field"
            label={t("setup.difficulty.combat")}
            value={draft.customDifficulty}
            options={DIFFICULTIES.map((difficulty) => ({ value: difficulty, label: t(DIFFICULTY_KEY[difficulty]) }))}
            onChange={(value) => patch({ customDifficulty: value as Difficulty })}
          />
          {numberField("setup.field.mutation", "mutation")}
          {numberField("setup.field.blessing", "blessing")}
          {numberField("setup.field.victory", "victory")}
          {numberField("setup.field.credits", "credits")}
          {numberField("setup.field.itemCredit", "itemCredit")}
          {draft.mode === "expedition" ? null : numberField("setup.field.minMutators", "minMutators")}
          {draft.mode === "expedition" ? null : numberField("setup.field.minBlessings", "minBlessings")}
        </PresetPanel>

        <Panel className="setup__module setup__module--extra">
          <h2 className="setup__heading">{L("额外设置", "Additional Settings")}</h2>
          <div className="setup__extra">
            <Field
              className="setup__field"
              label="Game Speed"
              value={draft.gameSpeed}
              options={GAME_SPEEDS.map((speed) => ({ value: speed.key, label: speed.label }))}
              onChange={(gameSpeed) => patch({ gameSpeed: gameSpeed as GameSpeed })}
            />
            <Field
              className="setup__field"
              label="Extra Shop Slots"
              value={draft.extraShopSlots}
              options={["0", "1", "2", "3"].map((value) => ({ value, label: value }))}
              onChange={(extraShopSlots) => patch({ extraShopSlots })}
            />
            <Toggle
              label="Start with Spear of Adun"
              checked={draft.startWithSpear}
              onChange={(startWithSpear) => patch({ startWithSpear })}
            />
            <Toggle
              label="Start with Kerrigan"
              checked={draft.startWithKerrigan}
              onChange={(startWithKerrigan) => patch({ startWithKerrigan })}
            />
            <Toggle
              className="setup__extraWide"
              label={L("固定三族工人祝福", "Always Enable Multi-Class")}
              hint={L("每关额外获得1个SCV、工蜂和探机", "Start each mission with an extra SCV, Drone and Probe")}
              checked={draft.alwaysMultiClass}
              onChange={(alwaysMultiClass) => patch({ alwaysMultiClass })}
            />
            {draft.mode === "endless" ? null : (
              <Toggle
                className="setup__extraWide"
                label={L("战争迷雾", "Fog of War")}
                hint={L("只显示后面两层的任务详情", "Reveal mission details only two floors ahead")}
                checked={draft.fogOfWar}
                onChange={(fogOfWar) => patch({ fogOfWar })}
              />
            )}
          </div>
        </Panel>

        {draft.mode === "endless" ? null : (
          <Panel className="setup__module setup__module--commander">
            <Toggle
              className="setup__commander"
              label={t("setup.commander.toggle")}
              checked={draft.commanderMode}
              onChange={(commanderMode) => patch({ commanderMode })}
            />
            <div className="setup__commanders">
              {COMMANDERS.map((commander) => {
                const card = cards[commander.key];
                const selected = draft.commanderMode && draft.commander === commander.key;
                return (
                  <Button
                    key={commander.key}
                    aria-pressed={selected}
                    className={`setup__commander-btn${selected ? " is-active" : ""}`}
                    style={selected && card ? { borderColor: card.accent } : undefined}
                    onClick={() => patch({ commander: commander.key, commanderMode: true })}
                  >
                    {card ? <img className="setup__commander-art" src={card.icon} alt="" /> : null}
                    <span className="setup__commander-name" style={selected && card ? { color: card.accent } : undefined}>
                      {card ? card.name : t(commander.label)}
                    </span>
                    <span className="setup__commander-race">
                      {(card ? card.races : commander.races).map((race) => <span key={race}>{t(RACE_KEY[race])}</span>)}
                      {card ? card.raceIcons.map((icon) => <img key={icon} src={icon} alt="" />) : null}
                    </span>
                    {card ? <small className="setup__commander-line">{card.description}</small> : null}
                    {PREVIEW_COMMANDERS.includes(commander.key) ? <span className="setup__preview">{t("setup.commander.preview")}</span> : null}
                  </Button>
                );
              })}
            </div>
            <p className="setup__note">
              {t("setup.commander.note")}
            </p>
          </Panel>
        )}

        {draft.mode === "expedition" && draft.commanderMode ? null : (
          <Panel className="setup__module setup__module--races">
            <h2 className="setup__heading">{t("setup.races.title")}</h2>
            <div className="setup__races">
              {RACES.map((race) => (
                <Toggle
                  key={race.key}
                  className="setup__race"
                  label={t(race.label)}
                  checked={draft.races.includes(race.key)}
                  onChange={() => toggleRace(race.key)}
                />
              ))}
            </div>
          </Panel>
        )}

        {draft.mode === "expedition" ? null : (
          <Panel className="setup__module setup__module--counts">
            <h2 className="setup__heading">{t("setup.counts.title")}</h2>
            {draft.mode === "endless" ? (
              <CountControl
                label={t("setup.counts.endless")}
                value={draft.choices}
                onChange={(value) => patch({ choices: value })}
                presets={[2, 4, 6]}
                min={1}
                max={6}
              />
            ) : (
              <CountControl
                label={t("setup.counts.standard")}
                value={draft.length}
                onChange={(value) => patch({ length: value })}
                presets={[8, 12, 16]}
                min={MIN_LAYERS}
                max={MAX_LAYERS}
              />
            )}
          </Panel>
        )}
      </div>

      <div className="setup__footer">
        <Button variant="primary" onClick={submit}>
          {L("确认 · 开始旅程", "Confirm · Start Journey")}
        </Button>
        <Button
          onClick={() => {
            setDraft(DEFAULT_DRAFT);
            setError(null);
          }}
        >
          {t("setup.reset")}
        </Button>
        {error ? <p className="setup__error" role="alert">{t(error)}</p> : null}
      </div>
    </div>
  );
}

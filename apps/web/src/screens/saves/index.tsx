import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { FIXTURE_JOURNEYS, isFixturesEnabled, OFFICERS } from "../../fixtures";
import { api, type JourneySummary } from "../../session/http";
import { useSession } from "../../session/client";
import { AssetImage, HudButton, HudDataList, HudFrame } from "../../ui";
import { overlay } from "../../ui/overlay";
import "./saves.css";

// SaveBrowser.cs:58-63,80-89 — every filter starts at the newest journey and its current progress.
const GROUPS = [
  { id: "all", name: "最近旅程" },
  { id: "expedition", name: "冒险模式" },
  { id: "adventure", name: "标准模式" },
  { id: "endless", name: "无尽模式" },
];
const modeName = (mode: string) => GROUPS.find((group) => group.id === mode)?.name ?? mode;
function saveTime(save: JourneySummary): number | undefined {
  const last = Date.parse(save.lastPlayed);
  const created = Date.parse(save.created);
  return Number.isFinite(last) ? last : Number.isFinite(created) ? created : undefined;
}
const portraitIds = ["raynor", "kerrigan", "artanis", "mengsk"];
const dateFormat = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

type Slots = Awaited<ReturnType<typeof api.slots>>["items"];
const fixtureSlots: Slots = [
  { id: "demo-auto", name: "抵达前哨站", kind: "auto", time: "2026-12-05T21:38:00+08:00" },
  { id: "demo-manual", name: "跃迁前", kind: "manual", time: "2026-12-05T21:22:00+08:00" },
];

type Request<T> = { status: "loading" | "error" } | { status: "ready"; items: T };

function moveSelection(event: KeyboardEvent<HTMLDivElement>) {
  const options = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="option"]')];
  const index = options.indexOf(event.target as HTMLButtonElement);
  const next = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: options.length - 1 }[event.key];
  if (index < 0 || next === undefined) return;
  event.preventDefault();
  const option = options[Math.max(0, Math.min(next, options.length - 1))];
  option?.focus();
  option?.click();
}

function SaveList({ label, children }: { label: string; children: ReactNode }) {
  return <div className="ss-saves__list" role="listbox" aria-label={label} onKeyDown={moveSelection}>{children}</div>;
}

function SaveSlots({ run, current, selected, onSelect }: {
  run: string; current: boolean; selected: string; onSelect: (id: string) => void;
}) {
  const [request, setRequest] = useState<Request<Slots>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const ctl = new AbortController();
    const result = isFixturesEnabled()
      ? Promise.resolve({ items: run === FIXTURE_JOURNEYS.items[0]?.id ? fixtureSlots : [] })
      : api.slots(run, ctl.signal);
    void result.then(({ items }) => {
      if (ctl.signal.aborted) return;
      const ordered = items.filter((slot) => slot.id && typeof slot.time === "string" && Number.isFinite(Date.parse(slot.time)))
        .sort((a, b) => Date.parse(String(b.time)) - Date.parse(String(a.time)));
      setRequest({ status: "ready", items: ordered });
      if (!current) onSelect(ordered[0]?.id ?? "");
    }).catch(() => {
      if (!ctl.signal.aborted) setRequest({ status: "error" });
    });
    return () => ctl.abort();
  }, [run, current, attempt, onSelect]);

  const slots = request.status === "ready" ? request.items : [];
  return (
    <>
      <div className="ss-saves__section">旅程存档</div>
      <SaveList label="旅程存档">
        {current && (
          <HudButton tone="row" role="option" aria-selected={!selected} selected={!selected} tabIndex={!selected ? 0 : -1}
            onClick={() => onSelect("")} arrow>继续当前进度</HudButton>
        )}
        {slots.map((slot) => (
          <HudButton key={slot.id} tone="row" role="option" aria-selected={selected === slot.id}
            selected={selected === slot.id} tabIndex={selected === slot.id ? 0 : -1} onClick={() => onSelect(slot.id)}
            index={slot.kind === "auto" ? "自动" : "手动"} sub={dateFormat.format(Date.parse(String(slot.time)))}>
            {slot.name}
          </HudButton>
        ))}
      </SaveList>
      {request.status === "loading" && <p role="status" className="ss-saves__message">正在读取分存档…</p>}
      {request.status === "ready" && !slots.length && <p role="status" className="ss-saves__message">此旅程没有分存档。</p>}
      {request.status === "error" && (
        <div className="ss-saves__retry" role="status">
          <span>无法读取分存档。</span>
          <HudButton block={false} onClick={() => { setRequest({ status: "loading" }); setAttempt(attempt + 1); }}>重试</HudButton>
        </div>
      )}
    </>
  );
}

function SavesBrowser({ run, onOpen, onCancel }: { run: string; onOpen: (id: string, slot: string) => Promise<void>; onCancel: () => void }) {
  const [request, setRequest] = useState<Request<JourneySummary[]>>({ status: "loading" });
  const [selection, setSelection] = useState({ group: "all", journey: "", revision: 0 });
  const [slot, setSlot] = useState("");
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  async function open(id: string, selectedSlot: string) {
    if (opening) return;
    setOpening(true);
    setError("");
    try {
      await onOpen(id, selectedSlot);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setOpening(false);
    }
  }
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (run) return;
    const ctl = new AbortController();
    const result = isFixturesEnabled() ? Promise.resolve(FIXTURE_JOURNEYS) : api.journeys(ctl.signal);
    void result.then(({ items }) => {
      if (!ctl.signal.aborted) setRequest({ status: "ready", items: [...items].sort((a, b) => (saveTime(b) ?? -Infinity) - (saveTime(a) ?? -Infinity)) });
    }).catch(() => {
      if (!ctl.signal.aborted) setRequest({ status: "error" });
    });
    return () => ctl.abort();
  }, [run, attempt]);

  const journeys = request.status === "ready" ? request.items : [];
  const rows = journeys.filter((row) => selection.group === "all" || row.mode === selection.group);
  const save = rows.find((row) => row.id === selection.journey) ?? rows[0];
  const activeRun = run || save?.id;
  const commander = save && OFFICERS.find((officer) => officer.Id === save.commander)?.Name;
  const avatar = save?.avatar;
  const portrait = avatar && avatar !== save?.commander && OFFICERS.some((officer) => officer.Id === avatar)
    ? `assets/commanders/${avatar}_icon.png`
    : save && portraitIds.includes(save.commander) ? `assets/commanders/${save.commander}.png` : null;
  const time = save ? saveTime(save) : undefined;
  const details = save ? [
    { label: "模式", value: modeName(save.mode) },
    ...(save.player ? [{ label: "玩家", value: save.player }] : []),
    ...(save.seed != null && String(save.seed) ? [{ label: "地图种子", value: save.seed }] : []),
    ...(time !== undefined ? [{ label: "存档时间", value: dateFormat.format(time) }] : []),
  ] : [];

  return (
    <HudFrame title={run ? "读取本旅程的分存档" : "读取旅程"} meta="LOAD JOURNEY" className="ss-saves" data-screen="saves">
      <div className="ss-saves__form">
        <div className={run ? "ss-saves__single" : "ss-saves__columns"}>
          {!run && (
            <>
              <div className="ss-saves__filters" role="group" aria-label="旅程分类">
                {GROUPS.map((group) => (
                  <HudButton key={group.id} tone="row" arrow aria-pressed={selection.group === group.id}
                    selected={selection.group === group.id} onClick={() => {
                      setSelection({ group: group.id, journey: "", revision: selection.revision + 1 });
                      setSlot("");
                    }}>
                    {group.name}
                  </HudButton>
                ))}
              </div>
              <section className="ss-saves__journeys" aria-label="旅程列表">
                <div className="ss-saves__section">旅程名称 <span>{rows.length}</span></div>
                {request.status === "loading" && <p role="status" className="ss-saves__message">正在读取旅程…</p>}
                {request.status === "error" && (
                  <div className="ss-saves__retry" role="status">
                    <span>无法读取旅程列表。</span>
                    <HudButton block={false} onClick={() => { setRequest({ status: "loading" }); setAttempt(attempt + 1); }}>重试</HudButton>
                  </div>
                )}
                {request.status === "ready" && !rows.length && <p role="status" className="ss-saves__message">此分类没有存档。</p>}
                <SaveList label="旅程名称">
                  {rows.map((row) => (
                    <HudButton key={row.id} tone="row" role="option" aria-selected={row.id === save?.id} selected={row.id === save?.id}
                      tabIndex={row.id === save?.id ? 0 : -1} sub={modeName(row.mode)}
                      onClick={() => {
                        if (row.id !== save?.id) setSlot("");
                        setSelection({ ...selection, journey: row.id });
                      }}
                      onDoubleClick={() => void open(row.id, row.id === save?.id ? slot : "")}>
                      {row.name}
                    </HudButton>
                  ))}
                </SaveList>
              </section>
            </>
          )}
          <section className="ss-saves__detail" aria-label={run ? "旅程存档" : "旅程预览"}>
            {!run && (
              <div className="ss-saves__preview">
                <AssetImage path="theme/Blizzard/coop-lobby-camera.jpg" fit="cover" className="ss-saves__art" />
                {portrait && <AssetImage path={portrait} fit="contain" className="ss-saves__portrait" />}
                {save && <div className="ss-saves__identity"><h2>{save.name}</h2>{commander && <span>{commander}</span>}</div>}
              </div>
            )}
            {save && <HudDataList className="ss-saves__facts" rows={details} />}
            {activeRun && <SaveSlots key={`${activeRun}:${selection.revision}`} run={activeRun} current={!run} selected={slot} onSelect={setSlot} />}
          </section>
        </div>
        {error && <div role="alert" className="ss-saves__message">无法关闭当前旅程。{error}</div>}
        <div className="ss-saves__actions">
          <HudButton block={false} disabled={opening} onClick={onCancel}>取消</HudButton>
          <HudButton tone="hero" block={false} disabled={opening || !activeRun || (!!run && !slot)}
            onClick={() => { if (activeRun) void open(activeRun, slot); }}>
            {opening ? "正在读取…" : run ? "读取所选进度" : "读取"}
          </HudButton>
        </div>
      </div>
    </HudFrame>
  );
}

export default function SavesScreen() {
  const { run = "" } = useParams();
  const { state } = useLocation();
  const navigate = useNavigate();
  const session = useSession();
  const from = typeof state?.saveFrom === "string";
  useEffect(() => {
    let leaving = false;
    let mounted = true;
    const title = run ? "读取本旅程的分存档" : "读取旅程";
    const id = overlay.push({
      title,
      bare: true,
      canDismiss: () => !leaving,
      onClose: () => {
        if (leaving) return;
        if (from) navigate(-1);
        else navigate(run ? `/session/${encodeURIComponent(run)}/route` : "/home", { replace: true });
      },
      render: (handle) => <SavesBrowser run={run} onCancel={handle.close} onOpen={async (id, slot) => {
        if (leaving) return;
        leaving = true;
        try {
          if (run) await session.close();
        } catch (err) {
          leaving = false;
          throw err;
        }
        if (!mounted) return;
        handle.close();
        navigate(`/session/${encodeURIComponent(id)}/route`, { replace: true, state: { loadJourney: true, slot } });
      }} />,
    });
    return () => {
      mounted = false;
      leaving = true;
      overlay.close(id);
    };
  }, [from, navigate, run, session]);
  return null;
}

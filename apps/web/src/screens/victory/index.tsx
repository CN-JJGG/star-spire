import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AssetImage, HudButton, HudDataList, HudFrame, HudProvider, type HudDataRow } from "../../ui";
import { useLatest } from "../../session/store";
import { api } from "../../session/http";
import { isFixturesEnabled } from "../../fixtures";
import { usePreviewVictoryFrame } from "../../dev/commanderPreview";
import { accentOf, BIO, OFFICERS, UNLOCK_REQUIRES } from "../setup/data";
import "./victory.css";

/**
 * 通关结算画面 —— 终局首领（埃蒙）被击败、一周目通关落盘后由 victory 帧带进来。
 *
 * 数据来自 session.py 的 victory 帧（指挥官 / 模式 / 难度 / 战斗场数 / 首领数 / 军费 / 用时 / 种子），
 * 解锁提示来自 /api/progression（服务端在收到 victory 帧时已记下这次通关）。
 * 玩家可以回到星图（这一局已通关，星图上没有可打的节点）或直接回主菜单。
 */

const MODE_LABEL: Record<string, string> = { expedition: "冒险模式", adventure: "标准模式", endless: "无尽模式" };
const DIFFICULTY_LABEL: Record<string, string> = { easy: "简单", medium: "普通", hard: "困难", brutal: "残酷" };

function formatDuration(seconds: number) {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${h} 小时 ${m} 分`;
  if (m > 0) return `${m} 分 ${s} 秒`;
  return `${s} 秒`;
}

interface ProgressionState {
  clears: Record<string, number>;
  cleared: string[];
  unlocked: string[];
}

export default function VictoryScreen() {
  const { run = "" } = useParams();
  const navigate = useNavigate();
  const frame = useLatest("victory");
  usePreviewVictoryFrame();
  const [progress, setProgress] = useState<ProgressionState | null>(null);

  useEffect(() => {
    if (isFixturesEnabled()) return;
    const request = new AbortController();
    void api
      .progression(request.signal)
      .then((state) => {
        if (!request.signal.aborted) setProgress(state);
      })
      .catch(() => { /* 解锁提示只是附注；读不到时照常显示结算。 */ });
    return () => request.abort();
  }, [frame?.seq]);

  const routeHref = `/session/${encodeURIComponent(run)}/route`;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") navigate(routeHref);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate, routeHref]);

  const officer = frame ? OFFICERS.find((o) => o.Id === frame.commander) : undefined;
  const bio = frame ? BIO[frame.commander] : undefined;
  const theme = accentOf(frame?.commander ?? "raynor");
  const commanderName = officer?.Name ?? frame?.commander ?? "";

  // 本次通关解锁的下一位主线指挥官（雷诺 → 凯瑞甘 → 阿塔尼斯 → 蒙斯克）。
  const nextId = frame ? Object.keys(UNLOCK_REQUIRES).find((id) => UNLOCK_REQUIRES[id] === frame.commander) : undefined;
  const nextName = nextId ? OFFICERS.find((o) => o.Id === nextId)?.Name ?? nextId : undefined;
  const counted = frame ? frame.played !== false : true;
  const unlockedNames = (progress?.unlocked ?? [])
    .map((id) => OFFICERS.find((o) => o.Id === id)?.Name ?? id);

  const rows: HudDataRow[] = frame
    ? [
        { label: "指挥官", value: commanderName },
        { label: "模式", value: MODE_LABEL[frame.mode] ?? frame.mode ?? "—" },
        { label: "难度", value: DIFFICULTY_LABEL[frame.difficulty] ?? frame.difficulty ?? "—" },
        { label: "战斗场数", value: String(frame.battles) },
        { label: "首领讨伐", value: String(frame.bosses) },
        { label: "军费结余", value: String(frame.credits), tone: "accent" },
        { label: "旅程用时", value: formatDuration(frame.durationSeconds) },
        { label: "旅程种子", value: String(frame.seed ?? "—") },
      ]
    : [];

  return (
    <HudProvider
      className="ss-victory"
      data-screen="victory"
      style={{
        ["--ss-home-accent" as string]: theme.accent,
        ...(theme.ink ? { ["--ss-home-ink" as string]: theme.ink } : null),
      }}
    >
      <AssetImage path="theme/Blizzard/coop-lobby-camera.jpg" fit="cover" className="ss-victory__sky" style={{ width: "100%", height: "100%" }} />
      <div className="ss-victory__veil" aria-hidden="true" />

      {!frame ? (
        <div className="ss-victory__missing">
          <div className="ss-victory__missing-title">本轮通关结算已结束</div>
          <p>结算数据只在通关当次展示；你可以回到星图或返回主菜单。</p>
          <div className="ss-victory__actions">
            <HudButton tone="hero" sub="Route" arrow block={false} onClick={() => navigate(routeHref)}>
              返回星图
            </HudButton>
            <HudButton tone="action" sub="Home" block={false} onClick={() => navigate("/home")}>
              返回主菜单
            </HudButton>
          </div>
        </div>
      ) : (
        <main className="ss-victory__inner">
          <header className="ss-victory__head">
            <div className="ss-victory__eyebrow">
              <span className="ss-victory__eyebrow-line" aria-hidden="true" />
              通关结算 · VICTORY
              <span className="ss-victory__eyebrow-line" aria-hidden="true" />
            </div>
            <h1 className="ss-victory__title">{commanderName}</h1>
            <div className="ss-victory__subtitle">
              {bio?.[0] ? <span>{bio[0]}</span> : null}
              {frame.name ? <span className="ss-victory__journey">{frame.name}</span> : null}
            </div>
          </header>

          <HudFrame className="ss-victory__panel" title="通关结算" meta={frame.name || undefined}>
            <HudDataList className="ss-victory__list" rows={rows} />

            <div className="ss-victory__unlock" data-played={counted ? "true" : "false"}>
              {nextName && counted ? (
                <>
                  <span className="ss-victory__unlock-tag">解锁新指挥官</span>
                  <span className="ss-victory__unlock-name">{nextName}</span>
                  <span className="ss-victory__unlock-note">已加入选角页</span>
                </>
              ) : nextName && !counted ? (
                <>
                  <span className="ss-victory__unlock-tag">开发者跳关</span>
                  <span className="ss-victory__unlock-note">本次通关未计入解锁条件</span>
                </>
              ) : (
                <>
                  <span className="ss-victory__unlock-tag">主线解锁链</span>
                  <span className="ss-victory__unlock-note">
                    {unlockedNames.length ? `已解锁：${unlockedNames.join(" · ")}` : "已达成通关条件"}
                  </span>
                </>
              )}
            </div>
          </HudFrame>

          <div className="ss-victory__actions">
            <HudButton tone="hero" sub="Route" arrow block={false} onClick={() => navigate(routeHref)}>
              返回星图
            </HudButton>
            <HudButton tone="action" sub="Home" block={false} onClick={() => navigate("/home")}>
              返回主菜单
            </HudButton>
          </div>
        </main>
      )}
    </HudProvider>
  );
}

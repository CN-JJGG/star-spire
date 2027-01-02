import { useEffect, useRef, useState } from "react";
import { useLatest } from "../session/store";
import "./hud.css";

/**
 * 读取存档 / 进入旅程时的启动进度条。
 *
 * 阶段与百分比来自 session.py 的 `loading` 帧；没有帧时显示不确定进度，
 * 这样在子进程刚启动、第一条进度还没到的阶段也不会是空白或假进度。
 */
export function LoadingProgress({ fallback = "正在读取旅程存档…" }: { fallback?: string }) {
  const frame = useLatest("loading");
  const startRef = useRef<number | null>(null);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!frame) {
      startRef.current = null;
      setElapsed(0);
      return;
    }
    if (startRef.current === null) {
      const initial = typeof frame.elapsed === "number" && Number.isFinite(frame.elapsed) ? frame.elapsed : 0;
      startRef.current = Date.now() - Math.max(0, initial) * 1000;
    }
    const tick = () => {
      const start = startRef.current ?? Date.now();
      setElapsed(Math.max(0, Math.floor((Date.now() - start) / 1000)));
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [frame]);

  const percent =
    typeof frame?.percent === "number" && Number.isFinite(frame.percent)
      ? Math.max(0, Math.min(100, frame.percent))
      : null;
  const stage = frame?.stage?.trim() || fallback;
  const detail = frame?.detail?.trim();
  const rounded = percent === null ? null : Math.round(percent);
  const indeterminate = rounded === null || rounded <= 0;

  return (
    <div className="ss-loading" role="status" aria-live="polite">
      <span className="ss-loading__stage">{stage}</span>
      <div
        className="ss-loading__bar"
        role="progressbar"
        aria-label="读取旅程进度"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={rounded ?? undefined}
        aria-valuetext={rounded === null ? stage : `${rounded}% ${stage}`}
        data-indeterminate={indeterminate ? "" : undefined}
      >
        <span
          className="ss-loading__fill"
          style={indeterminate || rounded === null ? undefined : { width: `${rounded}%` }}
        />
      </div>
      <span className="ss-loading__meta">
        {indeterminate ? "正在连接" : `${rounded}%`}
        {elapsed > 0 ? ` · 已等待 ${elapsed} 秒` : ""}
        {detail ? ` · ${detail}` : ""}
      </span>
    </div>
  );
}

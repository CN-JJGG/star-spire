import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useDisplay } from "../screens/settings/display";
import { WebViewHost, type WebViewHostHandle } from "./WebViewHost";
import { commanderStageAssets } from "./prefetch";

const ASSETS = "commander-stage/v1/Commanders";
const COMMANDERS = new Set<string>(import.meta.env.SPIRE_STAGE_IDS);

export function commanderModelStill(id: string, framing: "full" | "bust" | "avatar"): string | undefined {
  return COMMANDERS.has(id) ? `${ASSETS}/portraits/${id}-${framing}.webp` : undefined;
}

/** The host stays inside its artwork slot so the page's own scrolling and clipping apply. */
export function CommanderModel({ id, fallback, bust = false }: { id: string; fallback: ReactNode; bust?: boolean }) {
  const slot = useRef<HTMLDivElement>(null);
  const host = useRef<WebViewHostHandle>(null);
  const [visible, setVisible] = useState(false);
  const [started, setStarted] = useState(false);
  const [ready, setReady] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const { effects } = useDisplay();
  // 立绘复用同一份 stage.js（compact 模式）：进入页面即加载的数据先由宿主预取并转入 iframe。
  const prefetch = useMemo(() => commanderStageAssets(id), [id]);

  useEffect(() => {
    const node = slot.current;
    if (!node || !COMMANDERS.has(id) || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => {
      const inView = entry.isIntersecting && entry.intersectionRatio > 0;
      setVisible(inView);
      if (inView) setStarted(true);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [id]);

  useEffect(() => {
    if (!ready || failed) return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncMotion = () => {
      host.current?.postMessage({ type: "motion", value: effects && visible && !document.hidden && !media.matches });
    };
    syncMotion();
    media.addEventListener("change", syncMotion);
    document.addEventListener("visibilitychange", syncMotion);
    return () => {
      media.removeEventListener("change", syncMotion);
      document.removeEventListener("visibilitychange", syncMotion);
    };
  }, [effects, failed, ready, visible]);

  return (
    <div ref={slot} className="ck-model-slot" data-model={id} data-model-loaded={loaded && !failed ? "" : undefined} aria-hidden>
      {(!loaded || failed) && fallback}
      {started && !failed && (
        <WebViewHost
          ref={host}
          page={`${ASSETS}/compact.html`}
          title="指挥官模型"
          inert
          prefetch={prefetch}
          style={{ inset: 0, opacity: loaded ? 1 : 0 }}
          onReady={() => {
            setReady(true);
            if (bust) host.current?.postMessage({ type: "portrait", value: "bust" });
            host.current?.postMessage({ type: "select", id, request: 1 });
          }}
          onMessage={(data) => {
            const message = data as { type?: string; id?: string } | null;
            if (message?.type === "loaded" && message.id === id) setLoaded(true);
            if (message?.type === "failed") setFailed(true);
          }}
          onFail={() => setFailed(true)}
        />
      )}
    </div>
  );
}

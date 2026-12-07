import { useEffect, useState } from "react";
import { useLang } from "../../i18n";
import { Button } from "../../ui/Button";

/** 一条更新记录（changelog.json；作者发布时是空数组，所以空态要说人话）。 */
type ChangelogEntry = { version?: string; zh?: string[]; en?: string[] };

/**
 * 更新日志面板（slay_home.py:21-56 open_changelog）：
 * 版本是可折叠标题（+ / −），点开是逐条 • 列表，底部「关闭」。
 * 数据来自 /assets/changelog.json（slay_assets 由 /assets 挂出）。
 */
export function Changelog({ onClose }: { onClose: () => void }) {
  const zh = useLang() === "zhCN";
  const [records, setRecords] = useState<ChangelogEntry[] | null>(null);
  const [open, setOpen] = useState<Record<number, boolean>>({});

  useEffect(() => {
    let live = true;
    fetch("/assets/changelog.json")
      .then((response) => (response.ok ? response.json() : []))
      .then((data: unknown) => { if (live) setRecords(Array.isArray(data) ? (data as ChangelogEntry[]) : []); })
      .catch(() => { if (live) setRecords([]); });
    return () => { live = false; };
  }, []);

  return (
    <div className="home__credits">
      <h2 className="home__credits-title">{zh ? "更新日志" : "Update History"}</h2>
      <div className="home__credits-list">
        {records === null ? <p className="home__credits-desc">{zh ? "读取中…" : "Loading…"}</p> : null}
        {records !== null && records.length === 0
          ? <p className="home__credits-desc">{zh ? "这个版本没有附带更新记录。" : "No update history was shipped with this build."}</p>
          : null}
        {(records ?? []).map((row, index) => {
          const lines = (zh ? row.zh : row.en) ?? row.zh ?? row.en ?? [];
          const expanded = open[index] === true;
          return (
            <section key={`${row.version ?? index}`} className="home__credits-row">
              <button
                type="button"
                className="home__item home__item--minor home__changelog-head"
                onClick={() => setOpen({ ...open, [index]: !expanded })}
              >
                {`${expanded ? "−" : "+"}  ${row.version ?? index + 1}`}
              </button>
              {expanded ? (
                <ul className="home__changelog-list">
                  {lines.map((line, i) => <li key={i}>{line}</li>)}
                </ul>
              ) : null}
            </section>
          );
        })}
      </div>
      <Button className="home__credits-close" onClick={onClose}>{zh ? "关闭" : "Close"}</Button>
    </div>
  );
}

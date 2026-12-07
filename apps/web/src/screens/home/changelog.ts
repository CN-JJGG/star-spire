import { reportGap } from "../../diag";

/**
 * HomeMenu.cs:117-121 —— 更新日志来自 slay_assets/changelog.json：
 * `[{version, zh:[…], en:[…]}, …]`，渲染成「版本号 + 每行 "· 条目"」，段间空一行。
 * 本机没有这个文件（PORT-CONTRACT §7）：读取失败一律返回空数组，面板给空状态，不白屏。
 */
export interface ChangelogRow {
  version: string;
  zh: string[];
  en: string[];
}

const pick = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((line): line is string => typeof line === "string") : [];

export async function loadChangelog(signal?: AbortSignal): Promise<ChangelogRow[]> {
  try {
    const res = await fetch(`${import.meta.env.BASE_URL}assets/changelog.json`, { signal });
    if (!res.ok) {
      // 文件缺失 ≠ 内容为空：基线 HomeMenu.cs:118 对缺文件是抛异常，对 `[]` 是画空白。
      // 只有前者登记缺口；`[]` 是合法数据（本作的真实 changelog.json 就是 `[]`）。
      reportGap({
        kind: "asset",
        where: "home:changelog",
        expected: "assets/changelog.json（HomeMenu.cs:118）",
        got: String(res.status),
      });
      return [];
    }
    const rows: unknown = await res.json();
    if (!Array.isArray(rows)) return [];
    return rows.flatMap((row): ChangelogRow[] => {
      if (!row || typeof row !== "object") return [];
      const data = row as Record<string, unknown>;
      if (typeof data.version !== "string") return [];
      return [{ version: data.version, zh: pick(data.zh), en: pick(data.en) }];
    });
  } catch {
    return [];
  }
}

/** HomeMenu.cs:120 —— english && row.en ? en : zh。 */
export const changelogText = (rows: ChangelogRow[], english: boolean): string =>
  rows
    .map((row) => {
      const lines = english && row.en.length > 0 ? row.en : row.zh;
      return row.version + "\n" + lines.map((line) => "· " + line).join("\n");
    })
    .join("\n\n");

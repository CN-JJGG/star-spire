import type { Lang } from "../../i18n";
import pools from "./names.json";

/**
 * 「随机命名」按钮：与后端 slay_run_names.random_name() 等价（按语言取池、等概率取一条）。
 * 池子是 Runtime/Archipelago/slay_run_names.json 的副本；web/tests/test_setup_options.py
 * 会比对两份 json，后端改池子时测试会红。
 */
export function randomName(lang: Lang): string {
  const pool = lang === "enUS" ? pools.enUS : pools.zhCN;
  return pool[Math.floor(Math.random() * pool.length)];
}

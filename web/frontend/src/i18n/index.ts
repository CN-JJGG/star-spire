import { useSyncExternalStore } from "react";
import en from "./en.json";
import zh from "./zh.json";

/**
 * 中英词条：只收本轮实际用到的键（设置页），不整份搬 slay_zhcn.json。
 * 语言码沿用 Kivy 的 Config/slay_language.json（zhCN / enUS），存量偏好可直接读。
 */
export type Lang = "zhCN" | "enUS";
export type Key = keyof typeof zh;

const STORAGE_KEY = "slay.language.v1";
const DICT: Record<Lang, Record<Key, string>> = { zhCN: zh, enUS: en };
const HTML_LANG: Record<Lang, string> = { zhCN: "zh-CN", enUS: "en" };
const listeners = new Set<() => void>();
const warned = new Set<string>();

function isLang(value: unknown): value is Lang {
  return value === "zhCN" || value === "enUS";
}

/** 优先级：本机偏好 > ?lang=（截图/QA 用，不落盘）> zhCN。 */
function initial(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (isLang(saved)) return saved;
  } catch {
    // 隐私模式 / 配额用满：读不到就按默认走，不拦启动。
  }
  const query = new URLSearchParams(location.search).get("lang");
  if (query === "en" || query === "enUS") return "enUS";
  return "zhCN";
}

let current = initial();

function syncHtmlLang(): void {
  document.documentElement.lang = HTML_LANG[current];
}

syncHtmlLang();

function subscribe(onChange: () => void) {
  listeners.add(onChange);
  return () => listeners.delete(onChange);
}

export function getLang(): Lang {
  return current;
}

export function setLang(next: Lang): void {
  if (!isLang(next) || next === current) return;
  current = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // 存不下就只影响本次会话，界面照常切换。
  }
  syncHtmlLang();
  for (const listener of listeners) listener();
}

export function useLang(): Lang {
  return useSyncExternalStore(subscribe, getLang);
}

/** 缺键退回中文，再退回键名本身；同一个键只 warn 一次，免得每次渲染刷屏。 */
export function t(key: Key): string {
  const text = (DICT[current] as Partial<Record<string, string>>)[key] ?? zh[key];
  if (text !== undefined) return text;
  if (!warned.has(key)) {
    warned.add(key);
    console.warn(`[i18n] 缺少词条：${key}`);
  }
  return key;
}

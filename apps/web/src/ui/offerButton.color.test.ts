import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { accentInk, primaryInk } from "./commander/theme";

const offer = readFileSync("src/styles/offer-item.css", "utf8");
const commander = readFileSync("src/styles/commander.css", "utf8");

describe("购买钮字色", () => {
  it("--mh-accent-fg 不再指向近黑的 --ck-bg，而是亮度感知的主题墨", () => {
    expect(offer).not.toContain("--mh-accent-fg: var(--ck-bg)");
    expect(offer).toContain("--mh-accent-fg: var(--ck-accent-ink, var(--ss-action-ink))");
  });

  it("默认 / 购买 / 禁用 三态都有显式 color，字色不落在近黑的 --ck-bg", () => {
    // 主按钮：深底浅字（--ss-action-label），不是压在主题色上的近黑墨
    expect(offer).toMatch(
      /\[data-race\] \.ck-mono \.ck-offer-btn\.mh-button\[data-variant="primary"\]:not\(:disabled, \[data-disabled\]\) \{\s*color: var\(--ss-action-label\);/,
    );
    // 次按钮
    expect(offer).toMatch(/\.mh-button:not\(\[data-variant="primary"\], :disabled, \[data-disabled\]\) \{\s*color: var\(--ck-fg\);/);
    // 禁用
    expect(offer).toMatch(/\.mh-button:is\(:disabled, \[data-disabled\]\) \{\s*color: var\(--ss-action-disabled-fg\);/);
    // 金额跟着按钮字色
    expect(offer).toMatch(/\.ck-offer-btn\.mh-button \.ck-price \{\s*color: inherit;/);
  });

  it("种族块的主按钮字色是亮度感知的 --ck-accent-ink，不再是 --ck-bg", () => {
    expect(offer).not.toMatch(/\[data-race="(protoss|zerg)"\][\s\S]{0,600}?color: var\(--ck-bg\);/);
    // 星灵 / 异虫两块实心主题色底的主按钮各一处
    expect(offer.match(/color: var\(--ck-accent-ink, #0a1c2a\);/g)!.length).toBeGreaterThanOrEqual(2);
  });

  it("不支持混色的回退里，实心主题色底也配亮度感知的字色", () => {
    expect(offer).toMatch(
      /@supports not \(color: color-mix\([\s\S]{0,400}?color: var\(--ck-accent-ink, var\(--ss-action-ink\)\);/,
    );
  });

  it("令牌在 commander.css 里有非黑默认值，且不再挂没人用的 --ck-btn-fg 系列", () => {
    expect(commander).toContain("--ck-accent-ink: #0a1c2a;");
    expect(commander).not.toContain("--ck-btn-fg");
    expect(offer).not.toContain("--ck-btn-fg");
  });
});

describe("主题色上的字色按亮度挑，且都不是黑色", () => {
  it("浅主题色给深海军墨，暗主题色给浅字", () => {
    expect(accentInk("#7CCB8A")).toBe("#0a1c2a");
    expect(accentInk("#76D4FF")).toBe("#0a1c2a");
    expect(accentInk("#AC1E28")).toBe("#f3f7fb");
    expect(accentInk("#8E4FD6")).toBe("#f3f7fb");
  });

  it("雷诺的主按钮是深绿底 + 亮绿字，字色仍用主题色", () => {
    expect(primaryInk("raynor", "#7CCB8A")).toBe("#7CCB8A");
    expect(primaryInk("mengsk", "#F57A66")).toBe("#0a1c2a");
  });

  it("两档字色都不是纯黑", () => {
    for (const ink of [accentInk("#7CCB8A"), accentInk("#AC1E28")]) {
      expect(ink.toLowerCase()).not.toBe("#000000");
      expect(ink.toLowerCase()).not.toBe("#050b12");
    }
  });
});

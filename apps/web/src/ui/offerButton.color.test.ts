import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { accentInk, primaryInk } from "./commander/theme";

const offer = readFileSync("src/styles/offer-item.css", "utf8");
const commander = readFileSync("src/styles/commander.css", "utf8");

describe("购买钮字色", () => {
  it("--mh-accent-fg 不再指向近黑的 --ck-bg", () => {
    expect(offer).not.toContain("--mh-accent-fg: var(--ck-bg)");
    expect(offer).toContain("--mh-accent-fg: var(--ck-accent-ink, #0a1c2a)");
  });

  it("默认 / 悬停 / 购买 / 禁用 四态都有显式 color", () => {
    expect(offer).toMatch(/\.ck-mono \.ck-offer-btn\.mh-button\[data-variant\] \{\s*color: var\(--ck-btn-fg,/);
    expect(offer).toMatch(/\.ck-mono \.ck-offer-btn\.mh-button:hover:not\(\[data-disabled\], :disabled\) \{\s*color: var\(--ck-btn-fg-hover,/);
    expect(offer).toMatch(/\.ck-mono \.ck-offer-btn\.mh-button\[data-variant="primary"\][\s\S]{0,120}color: var\(--ck-accent-ink,/);
    expect(offer).toMatch(/\.ck-mono \.ck-offer-btn\.mh-button\[data-variant\]:disabled \{[^}]*color: var\(--ck-btn-fg-disabled,/);
  });

  it("种族块的主按钮字色也是 --ck-accent-ink，不再是 --ck-bg", () => {
    expect(offer).not.toMatch(/\[data-race="(protoss|zerg)"\][\s\S]{0,600}?color: var\(--ck-bg\);/);
    expect(offer.match(/color: var\(--ck-accent-ink, #0a1c2a\);/g)!.length).toBeGreaterThanOrEqual(3);
  });

  it("令牌在 commander.css 里都有非黑默认值", () => {
    expect(commander).toContain("--ck-accent-ink: #0a1c2a;");
    expect(commander).toContain("--ck-btn-fg-hover: #f6fbff;");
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

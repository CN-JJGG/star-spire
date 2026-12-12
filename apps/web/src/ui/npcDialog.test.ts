import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const dialogCss = readFileSync("src/ui/npcDialog.css", "utf8");

describe("initial-gift choice styling", () => {
  it("applies the choice text glow only outside initial gifts", () => {
    expect(dialogCss).toMatch(/\.ss-npc:not\(\[data-gift\]\) \.ss-npc-choice-wrap:hover > \.ss-npc-choice:not\(:disabled\) \+ \.ss-npc-choice__row\s*\{\s*text-shadow:/);
  });
});

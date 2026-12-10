import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const dialogCss = readFileSync("src/ui/npcDialog.css", "utf8");
const cosmicButton = readFileSync("src/vendor/cosmic/components/ui/button.tsx", "utf8");

describe("initial-gift choice styling", () => {
  it("overrides Cosmic Button hover text glow only for gift choices", () => {
    expect(cosmicButton).toContain("[&>span]:group-hover:[text-shadow:");
    expect(dialogCss).toMatch(/\.ss-npc\[data-gift\] \.ss-npc-choice:hover:not\(:disabled\) > span\s*\{\s*text-shadow:\s*none;/);
  });
});

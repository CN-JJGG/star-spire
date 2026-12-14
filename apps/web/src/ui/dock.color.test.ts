import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const dock = readFileSync("src/ui/dock.css", "utf8");
const tokens = readFileSync("src/styles/tokens.css", "utf8");

describe("底栏导航键配色", () => {
  it("底栏的选中字色与主菜单令牌独立", () => {
    expect(dock).toContain("color: var(--ss-dock-btn-fg-active, var(--ss-dock-btn-fg-on-light));");
    expect(tokens).toContain("--ss-dock-btn-fg-on-light: #0a1c2a;");
  });

  it("不支持混色时为可用的选中按钮直接绘制主题底色", () => {
    expect(dock).toMatch(/@supports not[^\n]+\n\s*\.ss-dock .*\[data-variant="primary"\]:not\(\[data-disabled\]\):not\(:disabled\) \{\s*background: var\(--_a\);/);
  });
});

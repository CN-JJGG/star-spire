import { describe, expect, it } from "vitest";
import { accentOf } from "./data";

describe("accentOf", () => {
  it("亮色主题不换字色（用页面默认的深墨）", () => {
    // 雷诺是泰伦墨绿配色的字形色 #7CCB8A（见 data.ts 的 ACCENT）
    expect(accentOf("raynor")).toEqual({ accent: "rgb(124,203,138)" });
    expect(accentOf("dehaka").ink).toBeUndefined();
  });

  it("暗色主题上换浅字", () => {
    expect(accentOf("mengsk")).toEqual({ accent: "rgb(172,30,40)", ink: "var(--ss-home-ink-on-dark)" });
    expect(accentOf("stukov").ink).toBe("var(--ss-home-ink-on-dark)");
  });

  it("认不出来的指挥官用基线缺省色", () => {
    expect(accentOf("nobody").accent).toBe("rgb(92,184,255)");
  });
});

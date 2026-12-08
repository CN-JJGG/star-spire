import { describe, expect, it } from "vitest";
import { accentOf } from "./data";

describe("accentOf", () => {
  it("亮色主题不换字色（用页面默认的深墨）", () => {
    expect(accentOf("raynor")).toEqual({ accent: "rgb(104,212,255)" });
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

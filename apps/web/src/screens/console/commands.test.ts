import { expect, it } from "vitest";
import { commandInfo, commandMatches, commonPrefix, cycleCompletion, tokenizeUsage } from "./commands";

it("输入 / 前缀时实时给出命令猜测，带参数后停止补全", () => {
  expect(commandMatches("/cred").map((command) => command.name)).toContain("/credits");
  expect(commandMatches("/unlock-").map((command) => command.name))
    .toEqual(expect.arrayContaining(["/unlock-kerrigan", "/unlock-mengsk"]));
  expect(commandMatches("/credits 100")).toEqual([]);
  expect(commandMatches("credits")).toEqual([]);
  expect(commandMatches("/nope")).toEqual([]);
});

it("Tab 按前缀补全第一个候选并循环，Shift+Tab 反向", () => {
  const first = cycleCompletion("/unlock-", null);
  expect(first?.value).toBe("/unlock-raynor");
  expect(first?.state.names.length).toBeGreaterThan(2);
  const second = cycleCompletion(first!.value, first!.state);
  expect(second?.value).not.toBe(first!.value);
  const back = cycleCompletion(second!.value, second!.state, true);
  expect(back?.value).toBe(first!.value);
  expect(cycleCompletion("/credits 10", null)).toBeNull();
});

it("候选带用法与说明，可生成前缀高亮和语法着色", () => {
  expect(commandInfo("/credits")).toMatchObject({
    usage: "/credits [数量]",
    description: expect.stringContaining("军费"),
  });
  expect(commonPrefix("/un", "/unlock-raynor")).toBe("/un");
  expect(commonPrefix("/unlock-raynor", "/unlock-kerrigan")).toBe("/unlock-");
  expect(tokenizeUsage("/credits [数量]")).toEqual([
    { text: "/credits", tone: "command" },
    { text: "[数量]", tone: "optional" },
  ]);
  expect(tokenizeUsage("/option [选项名称] [选项值]").map((token) => token.tone))
    .toEqual(["command", "optional", "optional"]);
});

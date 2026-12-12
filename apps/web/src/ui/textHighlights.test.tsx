import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { highlightDescription } from "./textHighlights";

it("keeps amounts, duration and effects readable without changing the copy", () => {
  const text = "返还 1,200 军费，持续 15 秒，攻速 +25%，护甲 +0.4。";
  const html = renderToStaticMarkup(<>{highlightDescription(text)}</>);
  expect(html.replace(/<[^>]+>/g, "")).toBe(text);
  expect(html).toContain('class="ss-description-resource">1,200 军费');
  expect(html).toContain('class="ss-description-time">15 秒');
  expect(html).toContain('class="ss-description-value">+25%');
  expect(html).toContain('class="ss-description-value">+0.4');
});

it("does not join paragraphs or decorate plain IDs and versions", () => {
  expect(highlightDescription("SC2 v2.0 · 123\n秒")).toBe("SC2 v2.0 · 123\n秒");
  expect(highlightDescription(null)).toBeNull();
});

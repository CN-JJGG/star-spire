/**
 * Market.cs:313-319 —— FitTechCards 的算式（与 DOM 无关，便于自检）。
 * avail = max(200, shelfWidth-32) · cols = clamp(floor(avail/184), 2, 5) · width = clamp(floor(avail/cols)-9, 158, 250)
 */
export function fitTechWidth(shelfWidth: number): number {
  const avail = Math.max(200, shelfWidth - 32);
  const cols = Math.min(5, Math.max(2, Math.floor(avail / 184)));
  return Math.min(250, Math.max(158, Math.floor(avail / cols) - 9));
}

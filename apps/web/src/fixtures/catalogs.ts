import raw from "../../public/theme/commanders.json";
import { AssetImage } from "../ui/AssetImage";

/**
 * Theme/commanders.json —— 与 Landing.cs:9-14 的 Officer 记录同序同义。
 * 这是 Theme 里的**已有**数据表（不是运行时图集），所以直接 import，不经过 AssetImage。
 */
export interface Officer {
  Id: string;
  Name: string;
  Unit: string;
  Relic: string;
  Description: string;
  Race: string;
  RelicIcon: string;
}

export const OFFICERS = raw as Officer[];

/** Landing.cs:11 —— Dehaka / Stukov 仅供预览。 */
export const isPreviewOnly = (id: string) => id === "dehaka" || id === "stukov";

/** Landing.cs:12 */
export const selectionLabel = (o: Officer) => (isPreviewOnly(o.Id) ? `${o.Name}（仅供预览）` : o.Name);

/** Landing.cs:18 —— `slay_assets/commanders/<id>_icon.png`；只有 2 张，其余走 AssetImage 占位。 */
export const officerIcon = (id: string) => `assets/commanders/${id}_icon.png`;

void AssetImage;

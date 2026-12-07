/**
 * 商店帧与军备库帧 —— 形状在 protocol/frames.ts（ShopFrame / DeveloperShopFrame / InventoryFrame），
 * 键名照 基线源代码/Archipelago/shop.py 与 inventory.py 的 snapshot 产出，session.py:588 / 593 在帧上补了 running。
 * 这里只转发，避免屏幕各处 import 到两份定义。
 */
export type { DeveloperRow, DeveloperShopFrame as DeveloperFrame, ShopFrame, ShopOption, ShopRow } from "../../protocol/frames";


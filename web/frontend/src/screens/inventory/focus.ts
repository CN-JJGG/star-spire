/**
 * 航线 HUD 格子 → 装备档案的交接。
 *
 * Kivy 的格子在 on_release 里直接调 gear_details（退役前快照的 slay_adventure_gear.py:691 物资 /
 * :707 遗物 → slay_room_ui.py:192-236 的弹窗），不需要先开档案；Web 侧的详情数据在 inventory 帧的
 * archive 里，所以只记下点的是哪一件（route 帧的槽位只有 gear.title 的显示名，session.py:300），
 * 等仓库面板拿到帧再展开，读一次就清（不跨面板遗留）。
 */
let pending: string | null = null;

export function requestGear(title: string): void {
  pending = title;
}

export function takeGear(): string | null {
  const title = pending;
  pending = null;
  return title;
}

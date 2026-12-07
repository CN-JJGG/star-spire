/**
 * 存档槽位交接：/saves 选完槽位后写 `ss:pendingSlot` 再跳进 /session/:run/*，
 * 会话创建时把这个值作为第二个参数交给后端（BridgeWindow.xaml.cs:121-123 → session.py 的 argv[2]）。
 *
 * 基线是"先选槽位再带参重开会话"，浏览器里路由切换与建会话是两拍，
 * 所以用一次性键交接：**读不删**（渲染期可能有多次），建会话成功后由 session 层清掉。
 */
const KEY = "ss:pendingSlot";

export function readPendingSlot(): string | undefined {
  try {
    const value = localStorage.getItem(KEY);
    return value ? value : undefined;
  } catch {
    return undefined;
  }
}

export function clearPendingSlot(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* 隐私模式下不可写，忽略 */
  }
}

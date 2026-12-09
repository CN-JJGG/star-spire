type FolderHost = Pick<EventTarget, "addEventListener" | "removeEventListener"> & {
  postMessage(message: unknown): void;
};

let nextRequest = 0;

export async function pickNativeInstallFolder(initial: string): Promise<string | null> {
  const host = (window as { chrome?: { webview?: FolderHost } }).chrome?.webview;
  if (!host) throw new Error("目录选择器只能在桌面启动器中打开。");

  return new Promise((resolve, reject) => {
    const id = ++nextRequest;
    const fail = () => {
      cleanup();
      reject(new Error("无法打开 Windows 文件夹选择器。"));
    };
    const receive: EventListener = (event) => {
      const { data } = event as MessageEvent;
      if (data?.id !== id) return;
      if (data.type === "install-folder-opened") window.clearTimeout(timer);
      if (data.type !== "install-folder-picked") return;
      if (data.ok !== true || (data.path !== null && typeof data.path !== "string")) {
        fail();
        return;
      }
      cleanup();
      resolve(data.path);
    };
    const timer = window.setTimeout(fail, 3000);
    const cleanup = () => {
      window.clearTimeout(timer);
      host.removeEventListener("message", receive);
    };
    host.addEventListener("message", receive);
    try {
      host.postMessage({ type: "install-folder-pick", id, initial });
    } catch {
      fail();
    }
  });
}

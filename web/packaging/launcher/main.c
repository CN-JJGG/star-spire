/* 极小启动器：找到同目录的 Runtime\Python\pythonw.exe，把 Slay.py 连同参数拉起来，自己立刻退出。
 * 不做任何渲染：窗口由 Slay.py 起的后端 + Edge 应用模式负责，所以打包方式不影响显示效果。
 * 构建见 build.cmd（MSVC 约 10–15 KB；MinGW 也能编）。
 */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>

static int fail(const wchar_t *msg) {
    MessageBoxW(NULL, msg, L"星际尖塔", MB_ICONERROR | MB_OK);
    return 2;
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR cmdline, int show) {
    (void)inst; (void)prev; (void)cmdline; (void)show;
    wchar_t root[MAX_PATH];
    if (!GetModuleFileNameW(NULL, root, MAX_PATH)) return fail(L"无法获取程序所在目录。");
    wchar_t *slash = wcsrchr(root, L'\\');
    if (slash) *slash = 0;

    wchar_t python[MAX_PATH + 64], entry[MAX_PATH + 64];
    _snwprintf(python, MAX_PATH + 63, L"%s\\Runtime\\Python\\pythonw.exe", root);
    _snwprintf(entry,  MAX_PATH + 63, L"%s\\Slay.py", root);
    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES)
        return fail(L"缺少解释器：Runtime\\Python\\pythonw.exe\n请把本程序放在安装根（与 Slay.py 同级）。");
    if (GetFileAttributesW(entry) == INVALID_FILE_ATTRIBUTES)
        return fail(L"缺少入口：Slay.py\n请确认安装根里有 Slay.py。");

    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return fail(L"无法解析命令行。");

    /* 命令行："pythonw" -X utf8 -s "Slay.py" <原始参数...>；手工拼，避免依赖 CRT 的宽字符函数。 */
    size_t cap = wcslen(python) + wcslen(entry) + 64;
    for (int i = 1; i < argc; i++) cap += wcslen(argv[i]) * 3 + 8;
    wchar_t *cmd = (wchar_t *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, cap * sizeof(wchar_t));
    if (!cmd) return fail(L"内存不足。");
    wcscpy(cmd, L"\""); wcscat(cmd, python); wcscat(cmd, L"\" -X utf8 -s \"");
    wcscat(cmd, entry); wcscat(cmd, L"\"");
    for (int i = 1; i < argc; i++) { wcscat(cmd, L" \""); wcscat(cmd, argv[i]); wcscat(cmd, L"\""); }
    LocalFree(argv);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si); si.cb = sizeof si;
    ZeroMemory(&pi, sizeof pi);
    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, root, &si, &pi)) {
        HeapFree(GetProcessHeap(), 0, cmd);
        return fail(L"无法启动 Runtime\\Python\\pythonw.exe。");
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    HeapFree(GetProcessHeap(), 0, cmd);
    return 0;
}

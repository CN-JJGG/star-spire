"""Windows 作业对象：让 session.py 子进程随服务端一同结束。

命令行窗口关闭、Ctrl+C 或服务端异常退出时，Windows 只结束本进程；
子进程成为孤儿并继续持有旅程锁，下一次启动会报「这个旅程已在另一个启动器中打开」。
把每个子进程放进带 KILL_ON_JOB_CLOSE 的作业对象后，作业句柄随进程结束而关闭，
系统随即终止整棵进程树，且不依赖 pywin32。

非 Windows 平台不做处理（Linux/macOS 使用进程组与 SIGHUP）。
"""
from __future__ import annotations

import ctypes
import os
import signal
import sys
from ctypes import wintypes

_job: int | None = None


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JobObjectExtendedLimitInformation = 9


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = (
        ("CreateJobObjectW", wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]),
        ("OpenProcess", wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
        ("SetInformationJobObject", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]),
        ("AssignProcessToJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.HANDLE]),
        ("TerminateJobObject", wintypes.BOOL, [wintypes.HANDLE, wintypes.UINT]),
        ("CloseHandle", wintypes.BOOL, [wintypes.HANDLE]),
    )
    for name, result, arguments in signatures:
        function = getattr(kernel32, name)
        function.restype = result
        function.argtypes = arguments
    return kernel32


def _create() -> int | None:
    kernel32 = _kernel32()
    handle = kernel32.CreateJobObjectW(None, None)
    if not handle:
        return None
    info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = kernel32.SetInformationJobObject(
        handle, _JobObjectExtendedLimitInformation, ctypes.byref(info), ctypes.sizeof(info)
    )
    if not ok:
        kernel32.CloseHandle(handle)
        return None
    return handle


def _ensure() -> int | None:
    global _job
    if _job is None:
        _job = _create()
    return _job


def assign(process, *, isolated: bool = False) -> bool:
    """把刚起来的子进程并入作业；失败不致命（只是退回"可能留孤儿"的老行为）。

    isolated=True 给这一次生成单建作业：超时只终止它自己的进程树，
    不会牵连同作业里的会话或其他生成。句柄挂在 process 上，由 kill_tree/release 关闭。
    """
    if sys.platform != "win32":
        return False
    handle = _create() if isolated else _ensure()
    if not handle:
        return False
    kernel32 = _kernel32()
    # Popen.pid 就是进程句柄可用的 pid；PROCESS_SET_QUOTA | PROCESS_TERMINATE
    target = kernel32.OpenProcess(0x0100 | 0x0001, False, process.pid)
    if not target:
        if isolated:
            kernel32.CloseHandle(handle)
        return False
    try:
        ok = bool(kernel32.AssignProcessToJobObject(handle, target))
    finally:
        kernel32.CloseHandle(target)
    if not ok and isolated:
        kernel32.CloseHandle(handle)
    if ok and isolated:
        process._slay_job = handle
    return ok


def kill_tree(process) -> bool:
    """终止这个子进程及其全部后代：Windows 走独立作业，POSIX 走独立进程组。"""
    handle = getattr(process, "_slay_job", None)
    if handle:
        del process._slay_job
        kernel32 = _kernel32()
        try:
            return bool(kernel32.TerminateJobObject(handle, 1))
        finally:
            kernel32.CloseHandle(handle)
    if sys.platform != "win32":
        try:
            os.killpg(process.pid, signal.SIGKILL)
            return True
        except OSError:
            return False
    try:
        process.kill()
        return True
    except OSError:
        return False


def release(process) -> None:
    """关闭这一次生成的作业句柄；KILL_ON_JOB_CLOSE 顺带清掉残余后代。"""
    handle = getattr(process, "_slay_job", None)
    if handle:
        del process._slay_job
        _kernel32().CloseHandle(handle)

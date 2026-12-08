"""Windows 作业对象：让 session.py 子进程随服务端一起死。

关掉命令行窗口（或 Ctrl+C、或服务端崩溃）时，Windows 只会结束我们这个进程，
子进程会成为孤儿继续占着旅程锁，下一次启动就会报「这个旅程已在另一个启动器中打开」。
把每个子进程放进一个带 KILL_ON_JOB_CLOSE 的作业对象后，作业句柄随进程结束而关闭，
系统会替我们把整棵树杀掉 —— 这是 Windows 上唯一可靠的做法（不依赖 pywin32）。

非 Windows 平台什么都不做（Linux/macOS 有进程组与 SIGHUP，暂时不需要）。
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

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


def _ensure() -> int | None:
    global _job
    if _job is not None:
        return _job
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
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
    _job = handle
    return _job


def assign(process) -> bool:
    """把刚起来的子进程并入作业；失败不致命（只是退回"可能留孤儿"的老行为）。"""
    if sys.platform != "win32":
        return False
    handle = _ensure()
    if not handle:
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # Popen.pid 就是进程句柄可用的 pid；PROCESS_SET_QUOTA | PROCESS_TERMINATE
    target = kernel32.OpenProcess(0x0100 | 0x0001, False, process.pid)
    if not target:
        return False
    try:
        return bool(kernel32.AssignProcessToJobObject(handle, target))
    finally:
        kernel32.CloseHandle(target)

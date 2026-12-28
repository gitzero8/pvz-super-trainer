# -*- coding: utf-8 -*-
"""Windows 进程内存读写底层封装（纯 ctypes，无第三方依赖）。

仅提供只读/写入原语：进程查找、模块基址、内存读写。
进程附加与指针解析见 core.process，游戏机制逻辑见 core.features。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import struct

kernel32 = ctypes.windll.kernel32

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
PROCESS_ACCESS = (PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
                  | PROCESS_VM_WRITE | PROCESS_VM_OPERATION)

TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
PAGE_EXECUTE_READWRITE = 0x40

kernel32.ReadProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.VirtualProtectEx.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD,
    ctypes.POINTER(wt.DWORD)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("th32ModuleID", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("GlblcntUsage", wt.DWORD),
        ("ProccntUsage", wt.DWORD),
        ("modBaseAddr", ctypes.c_void_p),
        ("modBaseSize", wt.DWORD),
        ("hModule", wt.HANDLE),
        ("szModule", ctypes.c_wchar * 256),
        ("szExePath", ctypes.c_wchar * 260),
    ]


def find_pid(exe_name: str) -> int | None:
    """按可执行文件名（不区分大小写）查找 PID，找不到返回 None。"""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return None
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == exe_name.lower():
                return int(entry.th32ProcessID)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        return None
    finally:
        kernel32.CloseHandle(snap)


def get_module_info(pid: int, module_name: str) -> tuple[int, int, str] | None:
    """返回 (模块基址, 模块大小, 模块完整路径)。

    支持从 64 位 Python 查询 32 位目标进程。
    """
    snap = kernel32.CreateToolhelp32Snapshot(
        TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE_VALUE:
        return None
    try:
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Module32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szModule.lower() == module_name.lower():
                return (int(entry.modBaseAddr or 0), int(entry.modBaseSize),
                        entry.szExePath)
            ok = kernel32.Module32NextW(snap, ctypes.byref(entry))
        return None
    finally:
        kernel32.CloseHandle(snap)


def get_module_base(pid: int, module_name: str) -> tuple[int, int] | None:
    """返回 (模块基址, 模块大小)。"""
    info = get_module_info(pid, module_name)
    return (info[0], info[1]) if info else None


class ProcessMemory:
    """已打开进程的内存读写句柄。"""

    def __init__(self, pid: int):
        self.pid = pid
        self.handle = kernel32.OpenProcess(PROCESS_ACCESS, False, pid)
        if not self.handle:
            raise OSError(f"OpenProcess({pid}) 失败，错误码 {ctypes.GetLastError()}")

    # ---- 基础原语 ----
    def read(self, addr: int, size: int) -> bytes | None:
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t()
        ok = kernel32.ReadProcessMemory(
            self.handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(n))
        if ok and n.value == size:
            return buf.raw
        return None

    def write(self, addr: int, data: bytes) -> bool:
        n = ctypes.c_size_t()
        ok = kernel32.WriteProcessMemory(
            self.handle, ctypes.c_void_p(addr), data, len(data), ctypes.byref(n))
        return bool(ok and n.value == len(data))

    def read_u32(self, addr: int) -> int | None:
        raw = self.read(addr, 4)
        return struct.unpack("<I", raw)[0] if raw else None

    def write_u32(self, addr: int, value: int) -> bool:
        return self.write(addr, struct.pack("<I", value & 0xFFFFFFFF))

    def write_protected(self, addr: int, data: bytes) -> bool:
        """临时放开代码页保护后写入（用于补丁可执行代码）。"""
        old = wt.DWORD()
        if not kernel32.VirtualProtectEx(
                self.handle, ctypes.c_void_p(addr), len(data),
                PAGE_EXECUTE_READWRITE, ctypes.byref(old)):
            return False
        try:
            return self.write(addr, data)
        finally:
            restored = wt.DWORD()
            kernel32.VirtualProtectEx(
                self.handle, ctypes.c_void_p(addr), len(data),
                old.value, ctypes.byref(restored))

    # ---- 生命周期 ----
    def is_alive(self) -> bool:
        """目标进程是否仍存活。"""
        if not self.handle:
            return False
        code = wt.DWORD()
        if kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code)):
            return code.value == 259  # STILL_ACTIVE
        return False

    def close(self):
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
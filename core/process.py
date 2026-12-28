# -*- coding: utf-8 -*-
"""游戏进程层：附加/脱离、模块基址、指针链解析与 32 位读写。

指针链（2026-12-25 本机版本实测）：
    [[PlantsVsZombies.exe + 0x2A9EC0] + 0x768] → Board
    Board + 0x5560 → 阳光
经典版结构一致，仅全局指针 RVA 与英文原版（0x6A9EC0）不同；
其余静态点为相邻副本，主链失效时依次回退。
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from .constants import (APP_CHAINS, EXE_NAME, PTR_MIN, SEEDBANK_OFF)
from .memory import ProcessMemory, find_pid, get_module_info


class GameProcess:
    """已附加游戏进程的句柄与指针解析。所有公开方法线程安全。"""

    def __init__(self):
        self._mem: ProcessMemory | None = None
        self._base = 0
        self._exe_path = ""
        self._lock = threading.RLock()
        self._chain_idx = 0  # 上次成功的链，优先复用

    # ---- 附加 / 脱离 ----
    @property
    def attached(self) -> bool:
        with self._lock:
            return self._mem is not None and self._mem.is_alive()

    @property
    def pid(self) -> int | None:
        with self._lock:
            return self._mem.pid if self._mem else None

    @property
    def base(self) -> int:
        return self._base

    @property
    def exe_path(self) -> str:
        """已附加游戏可执行文件的完整路径（未附加时为空）。"""
        return self._exe_path

    def attach(self) -> bool:
        """查找并附加游戏进程。成功返回 True。"""
        with self._lock:
            if self._mem is not None:
                if self._mem.is_alive():
                    return True
                self._close_locked()
            pid = find_pid(EXE_NAME)
            if pid is None:
                return False
            info = get_module_info(pid, EXE_NAME)
            if not info:
                return False
            try:
                mem = ProcessMemory(pid)
            except OSError:
                return False
            self._mem, self._base, self._exe_path = mem, info[0], info[2]
            self._chain_idx = 0
            return True

    def detach(self):
        with self._lock:
            self._close_locked()

    def _close_locked(self):
        if self._mem:
            self._mem.close()
            self._mem = None
            self._base = 0
            self._exe_path = ""

    @contextmanager
    def locked(self):
        """持锁执行一段多步读写，保证数据快照一致。"""
        with self._lock:
            yield self

    # ---- 读写原语 ----
    def read_u32(self, addr: int) -> int | None:
        with self._lock:
            return self._mem.read_u32(addr) if self._mem else None

    def write_u32(self, addr: int, value: int) -> bool:
        with self._lock:
            return self._mem.write_u32(addr, value) if self._mem else False

    def read_bytes(self, addr: int, size: int) -> bytes | None:
        with self._lock:
            return self._mem.read(addr, size) if self._mem else None

    def write_bytes(self, addr: int, data: bytes) -> bool:
        with self._lock:
            return self._mem.write(addr, data) if self._mem else False

    def write_code(self, addr: int, data: bytes) -> bool:
        """写入可执行代码页（临时放开保护），用于字节级补丁。"""
        with self._lock:
            return self._mem.write_protected(addr, data) if self._mem else False

    # ---- 指针链 ----
    def _chain_order(self) -> list[int]:
        idx = self._chain_idx
        return [idx] + [i for i in range(len(APP_CHAINS)) if i != idx]

    def _board_of_chain(self, i: int) -> int | None:
        """沿第 i 条链解析 App → Board（调用方需持锁）。"""
        rva, off_board, _ = APP_CHAINS[i]
        app = self._mem.read_u32(self._base + rva)
        if not app or app < PTR_MIN:
            return None
        board = self._mem.read_u32(app + off_board)
        return board if board and board >= PTR_MIN else None

    def app_address(self) -> int | None:
        """解析静态点 → App 对象地址；未附加返回 None。"""
        with self._lock:
            if not self._mem:
                return None
            for i in self._chain_order():
                app = self._mem.read_u32(self._base + APP_CHAINS[i][0])
                if app and app >= PTR_MIN:
                    self._chain_idx = i
                    return app
            return None

    def board_address(self) -> int | None:
        """解析 App → Board；未在关卡内（Board 为空）返回 None。"""
        with self._lock:
            if not self._mem:
                return None
            for i in self._chain_order():
                board = self._board_of_chain(i)
                if board is not None:
                    self._chain_idx = i
                    return board
            return None

    def sun_address(self) -> int | None:
        """解析 Board → 阳光动态地址；不在关卡内返回 None。

        逐条链完整校验（Board 与阳光字段都可读），主链失效时回退备用链。
        """
        with self._lock:
            if not self._mem:
                return None
            for i in self._chain_order():
                board = self._board_of_chain(i)
                if board is None:
                    continue
                addr = board + APP_CHAINS[i][2]
                if self._mem.read_u32(addr) is not None:
                    self._chain_idx = i
                    return addr
            return None

    def seedbank_address(self) -> int | None:
        """解析 Board → SeedBank；不在关卡内返回 None。"""
        with self._lock:
            if not self._mem:
                return None
            for i in self._chain_order():
                board = self._board_of_chain(i)
                if board is None:
                    continue
                sb = self._mem.read_u32(board + SEEDBANK_OFF)
                if sb and sb >= PTR_MIN and self._mem.read_u32(sb) is not None:
                    self._chain_idx = i
                    return sb
            return None
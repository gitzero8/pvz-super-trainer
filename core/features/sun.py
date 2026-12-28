# -*- coding: utf-8 -*-
"""阳光：读取、写入与锁定（后台周期回写）。"""
from __future__ import annotations

from ..constants import SUN_MAX, SUN_MIN
from ..process import GameProcess
from ..worker import Loop

FREEZE_INTERVAL = 0.2  # 锁定时回写周期（秒）


class Sun:
    def __init__(self, game: GameProcess):
        self._g = game
        self._value = 0
        self._loop = Loop(self._tick, FREEZE_INTERVAL, "sun-freeze")

    # ---- 状态 ----
    @property
    def locked(self) -> bool:
        return self._loop.active

    @property
    def lock_value(self) -> int:
        return self._value

    # ---- 读写 ----
    def read(self) -> int | None:
        """当前阳光；未附加或不在关卡内返回 None。"""
        addr = self._g.sun_address()
        return None if addr is None else self._g.read_u32(addr)

    def write(self, value: int) -> bool:
        v = max(SUN_MIN, min(SUN_MAX, int(value)))
        addr = self._g.sun_address()
        if addr is None:
            return False
        return self._g.write_u32(addr, v)

    # ---- 锁定 ----
    def lock(self, value: int):
        """把阳光锁定在指定值（消耗后由后台线程回写）。"""
        self._loop.stop()
        self._value = max(SUN_MIN, min(SUN_MAX, int(value)))
        self._loop.start()

    def unlock(self):
        self._loop.stop()

    def _tick(self):
        if not self._g.attached:
            return
        addr = self._g.sun_address()
        if addr is not None and self._g.read_u32(addr) != self._value:
            self._g.write_u32(addr, self._value)
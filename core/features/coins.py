# -*- coding: utf-8 -*-
"""金币：玩家资料中的硬币数量。

指针链（实测）：
    App + 0x82C → PlayerInfo
    PlayerInfo + 0x28 = 金币内部值
游戏内显示的金币数 = 内部值 × 10（写入 1234 后左下角显示 $12,340）。
"""
from __future__ import annotations

from ..constants import (COIN_MAX_DISPLAY, COIN_OFF, COIN_UNIT,
                         PLAYERINFO_OFF, PTR_MIN)
from ..process import GameProcess


class Coins:
    def __init__(self, game: GameProcess):
        self._g = game

    def _info_address(self) -> int | None:
        app = self._g.app_address()
        if app is None:
            return None
        info = self._g.read_u32(app + PLAYERINFO_OFF)
        return info if info and info >= PTR_MIN else None

    def address(self) -> int | None:
        """金币内部值地址；未附加或资料未加载返回 None。"""
        info = self._info_address()
        return None if info is None else info + COIN_OFF

    def read(self) -> int | None:
        """当前金币显示值（内部值 × 10）；读不到返回 None。"""
        addr = self.address()
        if addr is None:
            return None
        raw = self._g.read_u32(addr)
        return None if raw is None else raw * COIN_UNIT

    def write(self, value: int) -> int | None:
        """把金币设为显示值 value（按 10 向下取整），返回实际生效值。"""
        addr = self.address()
        if addr is None:
            return None
        v = max(0, min(COIN_MAX_DISPLAY, int(value)))
        units = v // COIN_UNIT
        if not self._g.write_u32(addr, units):
            return None
        return units * COIN_UNIT
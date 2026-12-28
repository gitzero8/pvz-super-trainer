# -*- coding: utf-8 -*-
"""游戏变速：利用游戏内置的慢速/快速标志与更新次数常量。

实测代码（2026-12-27）：
    0x4526D2  B8 14 00 00 00   mov eax, 20   ; 快速模式每次循环更新 N 次
    0x4526AE  83 F9 04         cmp ecx, 4    ; 慢速模式 1/M（默认 1/4）
    0x6A9EAA  慢速标志（非 0 生效，优先于快速）
    0x6A9EAB  快速标志（非 0 生效）
修改 N 并打开快速标志 = N×；修改 M 并打开慢速标志 = 1/M×；
两个标志都为 0 = 正常 1×。重启游戏自动还原。
"""
from __future__ import annotations

from ..constants import (SPEED_FAST_DEFAULT, SPEED_FAST_FLAG_RVA,
                         SPEED_FAST_IMM_RVA, SPEED_MAX,
                         SPEED_SLOW_COUNTER_RVA, SPEED_SLOW_FLAG_RVA,
                         SPEED_SLOW_MOD_DEFAULT, SPEED_SLOW_MOD_RVA)
from ..process import GameProcess


class Speed:
    def __init__(self, game: GameProcess):
        self._g = game

    def _byte(self, rva: int) -> int | None:
        raw = self._g.read_bytes(self._g.base + rva, 1) if self._g.base else None
        return raw[0] if raw else None

    def _fast_imm_addr(self) -> int | None:
        base = self._g.base
        if not base:
            return None
        raw = self._g.read_bytes(base + SPEED_FAST_IMM_RVA - 1, 5)
        if raw is None or raw[0] != 0xB8 or raw[2:5] != b"\x00\x00\x00":
            return None
        return base + SPEED_FAST_IMM_RVA

    def _slow_mod_addr(self) -> int | None:
        base = self._g.base
        if not base:
            return None
        raw = self._g.read_bytes(base + SPEED_SLOW_MOD_RVA - 2, 3)
        if raw is None or raw[:2] != b"\x83\xf9":
            return None
        return base + SPEED_SLOW_MOD_RVA

    def _set_flags(self, slow: bool, fast: bool) -> bool:
        base = self._g.base
        if not base:
            return False
        return (self._g.write_bytes(base + SPEED_SLOW_FLAG_RVA,
                                    b"\x01" if slow else b"\x00")
                and self._g.write_bytes(base + SPEED_FAST_FLAG_RVA,
                                        b"\x01" if fast else b"\x00"))

    def read(self) -> float | None:
        """当前生效的倍率；未附加返回 None。慢速标志优先。"""
        if not self._g.attached:
            return None
        if self._byte(SPEED_SLOW_FLAG_RVA):
            m = self._byte(SPEED_SLOW_MOD_RVA)
            m = m if m and m >= 1 else SPEED_SLOW_MOD_DEFAULT
            return 1.0 / m
        if self._byte(SPEED_FAST_FLAG_RVA):
            raw = self._g.read_bytes(self._g.base + SPEED_FAST_IMM_RVA, 4)
            n = int.from_bytes(raw, "little") if raw else SPEED_FAST_DEFAULT
            n = n if n >= 1 else SPEED_FAST_DEFAULT
            return float(n)
        return 1.0

    def set(self, mult: float) -> float | None:
        """设置游戏速度倍率，返回实际生效值（取整/取倒数档位）。"""
        if not self._g.attached:
            return None
        try:
            v = float(mult)
        except (TypeError, ValueError):
            return None
        if v <= 0:
            return None
        if abs(v - 1.0) < 1e-6:
            if not self._set_flags(False, False):
                return None
            self._g.write_u32(self._g.base + SPEED_SLOW_COUNTER_RVA, 0)
            return 1.0
        if v < 1.0:
            m = max(2, min(SPEED_MAX, int(round(1.0 / v))))
            addr = self._slow_mod_addr()
            if addr is None or not self._g.write_code(addr, bytes([m])):
                return None
            if not self._set_flags(True, False):
                return None
            return 1.0 / m
        n = max(2, min(SPEED_MAX, int(round(v))))
        addr = self._fast_imm_addr()
        if addr is None or not self._g.write_code(
                addr, n.to_bytes(4, "little")):
            return None
        if not self._set_flags(False, True):
            return None
        return float(n)

    def reset(self):
        """恢复正常速度并还原代码常量（脱离/退出时调用）。"""
        if not self._g.attached:
            return
        self._set_flags(False, False)
        addr = self._fast_imm_addr()
        if addr is not None:
            self._g.write_code(addr, SPEED_FAST_DEFAULT.to_bytes(4, "little"))
        addr = self._slow_mod_addr()
        if addr is not None:
            self._g.write_code(addr, bytes([SPEED_SLOW_MOD_DEFAULT]))
        self._g.write_u32(self._g.base + SPEED_SLOW_COUNTER_RVA, 0)
# -*- coding: utf-8 -*-
"""僵尸：场上列表与寒冰减速持续时间改写。"""
from __future__ import annotations

from ..constants import (PTR_MIN, SLOW_DEFAULT_CS, ZOMBIE_ARRAY_OFF,
                         ZOMBIE_COUNT_OFF, ZOMBIE_HELM_OFF, ZOMBIE_HP_OFF,
                         ZOMBIE_MAXHP_OFF, ZOMBIE_OBJECTS_MAX,
                         ZOMBIE_SHIELD_OFF, ZOMBIE_SLOW_OFF, ZOMBIE_STRIDE)
from ..process import GameProcess
from ..worker import Loop

SLOW_INTERVAL = 0.03
HIT_WINDOW = (900, 1000)  # 命中复位后的倒计时区间（厘秒）


class Zombies:
    def __init__(self, game: GameProcess):
        self._g = game
        self._slow_cs: int | None = None
        self._prev: dict[int, int] = {}
        self._loop = Loop(self._tick, SLOW_INTERVAL, "slow-duration")

    def list(self) -> list[dict]:
        """场上僵尸：地址、血量、最大血量、减速倒计时。"""
        board = self._g.board_address()
        if board is None:
            return []
        with self._g.locked():
            arr = self._g.read_u32(board + ZOMBIE_ARRAY_OFF)
            count = self._g.read_u32(board + ZOMBIE_COUNT_OFF) or 0
            if not arr or arr < PTR_MIN:
                return []
            out = []
            for i in range(min(count, ZOMBIE_OBJECTS_MAX)):
                a = arr + i * ZOMBIE_STRIDE
                hp = self._g.read_u32(a + ZOMBIE_HP_OFF)
                if hp is None:
                    continue
                out.append({
                    "addr": a, "hp": hp,
                    "maxhp": self._g.read_u32(a + ZOMBIE_MAXHP_OFF),
                    "slow": self._g.read_u32(a + ZOMBIE_SLOW_OFF),
                })
            return out

    # ---- 一键削弱（茅山剑法）----
    def clear_hp(self) -> int:
        """取消护盾并把当前血量压到 1，返回处理数量。

        本机改版里僵尸的死亡由伤害流程触发：血量直接写 0 会让它不再被
        植物攻击、变成残血游走的“幽灵”。压到 1 保证它仍被正常攻击，
        下一次命中即死；头盔（路障/铁桶等）与护盾（铁栅栏/梯子等）的
        当前护甲值同时清零，伤害直接打到本体。
        """
        n = 0
        with self._g.locked():
            for z in self.list():
                a = z["addr"]
                touched = False
                hp = z["hp"]
                if hp is not None and hp > 1 and self._g.write_u32(
                        a + ZOMBIE_HP_OFF, 1):
                    touched = True
                for off in (ZOMBIE_HELM_OFF, ZOMBIE_SHIELD_OFF):
                    cur = self._g.read_u32(a + off)
                    if cur and self._g.write_u32(a + off, 0):
                        touched = True
                if touched:
                    n += 1
        return n

    # ---- 寒冰减速 ----
    @property
    def slow(self) -> int | None:
        """减速持续时间设定（厘秒），None 表示不改写。"""
        return self._slow_cs

    def set_slow(self, centisec: int):
        """设定寒冰减速持续时间：命中复位瞬间改写为设定值。"""
        self._loop.stop()
        self._slow_cs = max(10, min(60000, int(centisec)))
        self._prev = {}
        self._loop.start()

    def clear_slow(self):
        self._slow_cs = None
        self._loop.stop()

    def _tick(self):
        cs = self._slow_cs
        if not self._g.attached or cs is None or cs == SLOW_DEFAULT_CS:
            return
        lo, hi = HIT_WINDOW
        prev = self._prev
        with self._g.locked():
            for z in self.list():
                a, cur = z["addr"], z["slow"]
                if cur is None:
                    continue
                p = prev.get(a)
                # 命中复位签名：值落在区间内且上一采样不在该区间
                if lo <= cur <= hi and (p is None or not lo <= p <= hi):
                    self._g.write_u32(a + ZOMBIE_SLOW_OFF, cs)
                    prev[a] = cs
                else:
                    prev[a] = cur
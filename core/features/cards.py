# -*- coding: utf-8 -*-
"""卡片栏（SeedBank）：读取槽位、冷却进度与无冷却开关。"""
from __future__ import annotations

from ..constants import (BELT_COUNTER, BELT_TYPE, CARD_PROGRESS, CARD_STATE,
                         CARD_TOTAL, CARDS_OFF, CARD_STRIDE, MAX_CARDS,
                         plant_name)
from ..process import GameProcess
from ..worker import Loop

NO_COOLDOWN_INTERVAL = 0.15  # 无冷却回写周期（秒）

RAW_FIELDS = (
    ("prog", CARD_PROGRESS), ("total", CARD_TOTAL),
    ("state", CARD_STATE), ("counter", BELT_COUNTER), ("type", BELT_TYPE),
)


def is_belt(slots: list[dict]) -> bool:
    """传送带模式判定。

    普通关卡卡片 +0x28 的冷却总时长 > 0；传送带包裹恒为 0。
    允许最多一张卡状态非 0，避免玩家拿起包裹的瞬间被误判成普通关卡。
    """
    if not slots:
        return False
    nonzero_state = 0
    for s in slots:
        if s["total"] != 0:
            return False
        if s["state"] != 0:
            nonzero_state += 1
    return nonzero_state <= 1


class Cards:
    def __init__(self, game: GameProcess):
        self._g = game
        self._nc_loop = Loop(self._fill_tick, NO_COOLDOWN_INTERVAL,
                             "no-cooldown")

    def seedbank(self) -> int | None:
        """SeedBank 对象地址；不在关卡内返回 None。"""
        return self._g.seedbank_address()

    def raw_slots(self) -> list[dict]:
        """读取卡片数组原始字段（含传送带计数/类型）；不在关卡内返回 []。"""
        sb = self._g.seedbank_address()
        if sb is None:
            return []
        with self._g.locked():
            count = self._g.read_u32(sb + 8) or 0
            count = max(0, min(MAX_CARDS, count))
            slots = []
            for i in range(count):
                addr = sb + CARDS_OFF + i * CARD_STRIDE
                vals = {}
                for key, off in RAW_FIELDS:
                    v = self._g.read_u32(addr + off)
                    if v is None:
                        break
                    vals[key] = v
                else:
                    vals.update(slot=i, addr=addr)
                    slots.append(vals)
            return slots

    def list(self) -> list[dict]:
        """当前卡片栏：槽位、植物 ID/名称、冷却进度与总量、是否就绪。

        植物 ID 统一取卡片 +0x34（普通关与传送带关同字段）；空槽跳过。
        """
        cards = []
        for s in self.raw_slots():
            pid = s["type"]
            if pid > 60:  # 空槽为 0xFFFFFFFF
                continue
            cards.append({
                "slot": s["slot"], "addr": s["addr"], "id": pid,
                "name": plant_name(pid),
                "progress": s["prog"], "total": s["total"],
                "ready": s["prog"] == 0,
            })
        return cards

    # ---- 无冷却 ----
    @property
    def no_cooldown(self) -> bool:
        return self._nc_loop.active

    def start_no_cooldown(self):
        """开启无冷却：后台线程持续把所有冷却中的卡片写成就绪。"""
        self._nc_loop.start()

    def stop_no_cooldown(self):
        self._nc_loop.stop()

    def _fill_tick(self):
        if self._g.attached:
            self.fill_all()

    def fill_all(self) -> int:
        """把全部冷却中的卡片写成就绪，返回操作卡片数。

        原理：把冷却进度写成总时长，游戏下一帧判定涨满即恢复；
        种植仍照常消耗阳光（阳光不足无法种下）。
        """
        n = 0
        with self._g.locked():
            for c in self.list():
                if not c["ready"] and c["total"] > 0:
                    if self._g.write_u32(c["addr"] + CARD_PROGRESS, c["total"]):
                        n += 1
        return n
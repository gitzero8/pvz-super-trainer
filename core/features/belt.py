# -*- coding: utf-8 -*-
"""传送带：包裹列表、坚果保龄球（全部变炸弹）与植物玩法（只刷新）。

传送带复用卡片栏数组，每槽位一个包裹。
- 坚果保龄球：查看包裹；一键把场上普通坚果全部改成爆炸坚果
- 植物玩法：自动识别出现的植物；勾选“只刷新”某一种后，持续把传送带上
  所有包裹改成该植物
"""
from __future__ import annotations

from ..constants import (BELT_EMPTY, BELT_NUT_TYPES, BELT_TYPE, BOMB_PLANT_ID,
                         CARDS_OFF, CARD_STRIDE, MAX_CARDS, NUT_PLANT_ID,
                         plant_name)
from ..process import GameProcess
from ..worker import Loop
from .cards import Cards, is_belt

FORCE_INTERVAL = 0.02


class Belt:
    def __init__(self, game: GameProcess, cards: Cards):
        self._g = game
        self._cards = cards
        # ---- 植物玩法 ----
        self._plant_types: set[int] = set()     # 检测到的可传送植物
        self._detect_plants = True              # 植物页签激活时才识别
        self._plant_force: int | None = None    # 只刷新该植物；None 不限制
        self._plant_loop = Loop(self._plant_tick, FORCE_INTERVAL, "plant-belt")
        self._rewrite_count = 0
        self._last_rewrite: tuple[int, int] | None = None

    # ---- 读取 ----
    def list(self) -> list[dict]:
        """传送带全部槽位（含空槽）；非传送带关卡返回 []。

        顺带记录植物玩法下出现的包裹类型，供页面自动识别。
        """
        slots = self._cards.raw_slots()
        if not is_belt(slots):
            self._plant_types.clear()
            return []
        types = [s["type"] for s in slots if s["type"] != BELT_EMPTY]
        if not self._detect_plants:
            self._plant_types.clear()       # 未处于植物页签，不识别
        elif types and all(t in BELT_NUT_TYPES for t in types):
            self._plant_types.clear()       # 坚果保龄球模式
        else:
            self._plant_types.update(t for t in types if t <= 60)
        return [{
            "slot": s["slot"], "addr": s["addr"],
            "counter": s["counter"], "type": s["type"],
            "empty": s["type"] == BELT_EMPTY,
            "name": "空" if s["type"] == BELT_EMPTY else plant_name(s["type"]),
        } for s in slots]

    def mode(self) -> str | None:
        """当前传送带玩法：'nut' 坚果保龄球 / 'plant' 植物玩法 / None。"""
        slots = self.list()
        if not slots:
            return None
        types = [s["type"] for s in slots if not s["empty"]]
        if not types:
            return None
        return "nut" if all(t in BELT_NUT_TYPES for t in types) else "plant"

    # ---- 坚果保龄球 ----
    def all_bombs(self) -> int:
        """把场上所有普通坚果立即改为爆炸坚果，返回改写数量。"""
        n = 0
        with self._g.locked():
            for s in self.list():
                if s["type"] == NUT_PLANT_ID and self._g.write_u32(
                        s["addr"] + BELT_TYPE, BOMB_PLANT_ID):
                    n += 1
        return n

    # ---- 植物玩法 ----
    @property
    def plant_types(self) -> set[int]:
        """当前传送带出现过的植物类型（自动检测）。"""
        return set(self._plant_types)

    def set_detect_plants(self, on: bool):
        """开启/关闭植物识别；关闭时同时停掉“只刷新”改写。"""
        self._detect_plants = bool(on)
        if not on:
            self._plant_types.clear()
            self._plant_force = None
            self._rewrite_count = 0
            self._last_rewrite = None
            self._plant_loop.stop()

    @property
    def plant_force(self) -> int | None:
        """当前“只刷新”的植物类型；None 表示不限制。"""
        return self._plant_force

    @property
    def rewrite_count(self) -> int:
        return self._rewrite_count

    @property
    def last_rewrite(self) -> tuple[int, int] | None:
        """最近一次类型改写：(原类型, 改写后类型)。"""
        return self._last_rewrite

    def set_plant_force(self, plant_id: int | None):
        """只刷新指定植物；None 取消限制，按关卡正常刷新。"""
        self._plant_force = (
            plant_id if plant_id is not None and 0 <= plant_id <= 60 else None)
        self._rewrite_count = 0
        self._last_rewrite = None
        self._sync_plant_loop()

    def stop_plant_features(self):
        self._plant_force = None
        self._rewrite_count = 0
        self._last_rewrite = None
        self._plant_loop.stop()

    def _sync_plant_loop(self):
        if self._plant_force is not None:
            self._plant_loop.start()
        else:
            self._plant_loop.stop()

    def _plant_tick(self):
        """持续把所有传送带包裹强制成“只刷新”目标。

        游戏会补充随机包裹、把被使用的包裹移位，只在“新包裹”瞬间改写一次
        会漏掉后续包裹，所以每 20ms 巡检全部槽位。
        """
        if not self._g.attached:
            return
        sb = self._cards.seedbank()
        if sb is None:
            return
        if self.mode() != "plant":
            return
        count = min(MAX_CARDS, self._g.read_u32(sb + 8) or 0)
        if count <= 0 or self._plant_force is None:
            return
        force = self._plant_force
        with self._g.locked():
            for i in range(count):
                a = sb + CARDS_OFF + i * CARD_STRIDE
                t = self._g.read_u32(a + BELT_TYPE)
                if t is None or t > 60 or t == force:
                    continue
                if self._g.write_u32(a + BELT_TYPE, force):
                    self._plant_types.add(t)
                    self._plant_types.add(force)
                    self._rewrite_count += 1
                    self._last_rewrite = (t, force)
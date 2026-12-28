# -*- coding: utf-8 -*-
"""植物属性定义表：阳光花费 / 冷却 / 行动间隔的读取与修改。

定义表是静态地址，附加成功即可读，不要求进入关卡；位于镜像的写时复制页，
写入后游戏读到的即新值，重启游戏自动还原。修改只影响之后种下的植物
（种下时游戏从定义表复制冷却/间隔到植物对象）。
"""
from __future__ import annotations

import struct

from ..constants import (COST_MAX, DEF_COST_OFF, DEF_INTERVAL_OFF,
                         DEF_REFRESH_OFF, DEF_SHOOTER_OFF, PLANT_COUNT,
                         PLANT_DEFS_RVA, PLANT_DEF_STRIDE, PLANT_LAUNCH_OFF,
                         PLANT_RATE_OFF, REFRESH_MAX, SHOOT_MIN_CS, plant_name)
from ..pe import read_image_data
from ..process import GameProcess
from .plants import Plants


class PlantDefs:
    def __init__(self, game: GameProcess, plants: Plants):
        self._g = game
        self._plants = plants
        self._defaults: dict[int, dict] = {}   # 原始属性（exe 文件），用于恢复
        self._defaults_path: str | None = None  # 已加载默认值的 exe 路径

    def _ensure_defaults(self):
        """从 exe 文件读取原始定义表，避免把运行时改过的值当成默认值。

        文件损坏/路径不可读时退回旧行为（运行时首次读到的值）。
        """
        path = self._g.exe_path
        if not path or path == self._defaults_path:
            return
        self._defaults_path = path
        self._defaults.clear()
        raw = read_image_data(path, PLANT_DEFS_RVA,
                              PLANT_COUNT * PLANT_DEF_STRIDE)
        if not raw:
            return
        try:
            for i in range(PLANT_COUNT):
                cost, refresh, _shooter, interval = struct.unpack_from(
                    "<IIII", raw, i * PLANT_DEF_STRIDE)
                self._defaults[i] = {
                    "cost": cost, "refresh": refresh, "interval": interval}
        except struct.error:
            self._defaults.clear()

    # ---- 读取 ----
    def list(self) -> list[dict]:
        """全部植物定义：ID、名称、花费、冷却、行动间隔（厘秒）与默认值。

        默认值取自 exe 文件中的原始表；文件不可读时才记录运行时首次读值。
        """
        if not self._g.attached:
            return []
        self._ensure_defaults()
        with self._g.locked():
            tbl = self._g.base + PLANT_DEFS_RVA
            out = []
            for i in range(PLANT_COUNT):
                e = tbl + i * PLANT_DEF_STRIDE
                cost = self._g.read_u32(e + DEF_COST_OFF)
                refresh = self._g.read_u32(e + DEF_REFRESH_OFF)
                interval = self._g.read_u32(e + DEF_INTERVAL_OFF)
                if cost is None or refresh is None or interval is None:
                    continue
                d = self._defaults.setdefault(i, {
                    "cost": cost, "refresh": refresh, "interval": interval})
                out.append({
                    "id": i, "name": plant_name(i),
                    "cost": cost, "refresh": refresh, "interval": interval,
                    "shooter": self._g.read_u32(e + DEF_SHOOTER_OFF),
                    "cost_default": d["cost"],
                    "refresh_default": d["refresh"],
                    "interval_default": d["interval"],
                })
            return out

    def _is_shooter(self, plant_id: int) -> bool:
        if not self._g.attached:
            return False
        return self._g.read_u32(
            self._g.base + PLANT_DEFS_RVA
            + plant_id * PLANT_DEF_STRIDE + DEF_SHOOTER_OFF) == 1

    # ---- 写入 ----
    def _write(self, plant_id: int, off: int, value: int, cap: int) -> bool:
        if not 0 <= plant_id < PLANT_COUNT:
            return False
        v = max(0, min(cap, int(value)))
        with self._g.locked():
            if not self._g.attached:
                return False
            e = self._g.base + PLANT_DEFS_RVA + plant_id * PLANT_DEF_STRIDE
            return self._g.write_u32(e + off, v)

    def set_cost(self, plant_id: int, cost: int) -> bool:
        """修改阳光花费（影响之后种下的卡片）。"""
        return self._write(plant_id, DEF_COST_OFF, cost, COST_MAX)

    def set_refresh(self, plant_id: int, centiseconds: int) -> bool:
        """修改冷却时长（厘秒）。"""
        return self._write(plant_id, DEF_REFRESH_OFF, centiseconds, REFRESH_MAX)

    def set_interval(self, plant_id: int, centiseconds: int) -> bool:
        """修改行动间隔（厘秒）：射手开火 / 投手攻击 / 阳光产出。

        射手钳到 SHOOT_MIN_CS：射击动画约 0.6 秒，更短会导致不出弹（实测）。
        对默认间隔为 0 的植物（无此机制）无实际效果。
        """
        cs = max(0, int(centiseconds))
        if self._is_shooter(plant_id):
            cs = max(SHOOT_MIN_CS, cs)
        return self._write(plant_id, DEF_INTERVAL_OFF, cs, REFRESH_MAX)

    def apply_rate_live(self, plant_id: int, centiseconds: int) -> int:
        """把射速直写场上现有该植物的运行时字段，已种下的也立即生效。

        返回写入株数；射手同样钳到动画下限。
        """
        if not self._g.attached:
            return 0
        cs = max(0, int(centiseconds))
        if self._is_shooter(plant_id):
            cs = max(SHOOT_MIN_CS, cs)
        n = 0
        for p in self._plants.list():
            if p["type"] == plant_id:
                if not self._g.write_u32(p["addr"] + PLANT_RATE_OFF, cs):
                    continue
                launch = p["launch"]
                if cs > 0 and launch is not None and launch > cs:
                    # 改过间隔后新种下的植物可能带异常大的初始倒计时
                    self._g.write_u32(p["addr"] + PLANT_LAUNCH_OFF, cs)
                n += 1
        return n

    # ---- 批量 ----
    def reset_defaults(self) -> int:
        """把全部植物的花费/冷却/行动间隔恢复为 exe 中的原始值。"""
        if not self._defaults:
            self.list()  # 触发默认值加载（文件优先）
        n = 0
        with self._g.locked():
            for i, d in self._defaults.items():
                ok = self._write(i, DEF_COST_OFF, d["cost"], COST_MAX)
                ok &= self._write(i, DEF_REFRESH_OFF, d["refresh"], REFRESH_MAX)
                ok &= self._write(i, DEF_INTERVAL_OFF, d["interval"], REFRESH_MAX)
                n += 1 if ok else 0
        return n
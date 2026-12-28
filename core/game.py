# -*- coding: utf-8 -*-
"""对外的游戏接口：组合各功能模块，统一附加/脱离。

功能模块：
    sun      阳光读写与锁定
    speed    游戏变速
    coins    金币读取与修改
    cards    卡片冷却 / 无冷却开关
    defs     植物定义表（花费/冷却/行动间隔）
    belt     坚果保龄球传送带
    plants   植物运行时对象（自定义血量 / 土豆发育）
    zombies  僵尸与寒冰减速
    focus    失焦暂停补丁开关
"""
from __future__ import annotations

from .features.belt import Belt
from .features.cards import Cards
from .features.coins import Coins
from .features.focus import FocusPause
from .features.plant_defs import PlantDefs
from .features.speed import Speed
from .features.plants import Plants
from .features.sun import Sun
from .features.zombies import Zombies
from .process import GameProcess


class PVZ:
    """游戏进程接口。所有方法线程安全（内部互斥锁）。"""

    def __init__(self):
        self._proc = GameProcess()
        self.sun = Sun(self._proc)
        self.speed = Speed(self._proc)
        self.coins = Coins(self._proc)
        self.cards = Cards(self._proc)
        self.plants = Plants(self._proc)
        self.defs = PlantDefs(self._proc, self.plants)
        self.belt = Belt(self._proc, self.cards)
        self.zombies = Zombies(self._proc)
        self.focus_pause = FocusPause(self._proc)

    # ---- 附加 / 脱离 ----
    @property
    def attached(self) -> bool:
        return self._proc.attached

    @property
    def pid(self) -> int | None:
        return self._proc.pid

    def attach(self) -> bool:
        """查找并附加游戏进程。成功返回 True。

        若“失焦不暂停”仍处于勾选状态，附加成功后自动重新打补丁。
        """
        if not self._proc.attach():
            return False
        self.focus_pause.reattach()
        return True

    def detach(self):
        """停止全部后台改写并解除锁定（血量写回原始值），再关闭进程句柄。"""
        self.sun.unlock()
        self.speed.reset()
        self.focus_pause.restore()
        self.cards.stop_no_cooldown()
        self.belt.stop_plant_features()
        self.zombies.clear_slow()
        self.plants.clear_all_cheats()
        self._proc.detach()
# -*- coding: utf-8 -*-
"""植物运行时对象：场上植物列表、自定义血量、土豆发育与大嘴花咀嚼。

自定义血量：按植物类型记录目标血量，对场上现有植物与之后种下的同种植物
各写一次当前/最大血量，改过之后不再回写，植物仍会正常掉血。
土豆发育：把发育中的土豆倒计时压到目标值，已发育完成的不会被压回。
"""
from __future__ import annotations

from ..constants import (CHEW_MIN_WRITE, CHOMPER_CHEW_DEFAULT,
                         CHOMPER_CHEW_FRESH, CHOMPER_ID, DEFAULT_HP,
                         PLANT_ARRAY_OFF, PLANT_COUNT, PLANT_COUNTDOWN_OFF,
                         PLANT_COUNT_OFF, PLANT_HP_MAX, PLANT_HP_OFF,
                         PLANT_LAUNCH_OFF, PLANT_MAXHP_OFF, PLANT_OBJECTS_MAX,
                         PLANT_RATE_OFF, PLANT_STRIDE, PLANT_TYPE_OFF, PTR_MIN,
                         POTATO_ARM_DEFAULT, POTATO_ID, REFRESH_MAX,
                         plant_name)
from ..process import GameProcess
from ..worker import Loop

LOCK_INTERVAL = 0.1


class Plants:
    def __init__(self, game: GameProcess):
        self._g = game
        self._hp_targets: dict[int, int] = {}   # 植物类型 → 自定义血量
        self._hp_defaults: dict[int, int] = {}  # 植物类型 → 首次修改前的原始血量
        self._hp_invincible: set[int] = set()   # 开启无敌（持续回满）的植物类型
        self._rate_targets: dict[int, int] = {}    # 类型 → 同步的行动/产出间隔
        self._rate_skip: dict[int, set[int]] = {}  # 类型 → 不同步的旧植株地址
        self._arm: int | None = None            # 土豆发育锁定值（厘秒）
        self._chew: int | None = None           # 大嘴花咀嚼时长（厘秒）
        self._chew_busy: set[int] = set()       # 本轮咀嚼已延长过的植物地址
        self._loop = Loop(self._tick, LOCK_INTERVAL, "plant-patch")

    # ---- 场上植物 ----
    def list(self) -> list[dict]:
        """读取场上全部植物对象：地址、类型、血量、状态倒计时。"""
        board = self._g.board_address()
        if board is None:
            return []
        with self._g.locked():
            arr = self._g.read_u32(board + PLANT_ARRAY_OFF)
            count = self._g.read_u32(board + PLANT_COUNT_OFF) or 0
            if not arr or arr < PTR_MIN:
                return []
            out = []
            for i in range(min(count, PLANT_OBJECTS_MAX)):
                a = arr + i * PLANT_STRIDE
                t = self._g.read_u32(a + PLANT_TYPE_OFF)
                if t is None or t > 60:
                    continue
                out.append({
                    "addr": a, "type": t, "name": plant_name(t),
                    "hp": self._g.read_u32(a + PLANT_HP_OFF),
                    "maxhp": self._g.read_u32(a + PLANT_MAXHP_OFF),
                    "countdown": self._g.read_u32(a + PLANT_COUNTDOWN_OFF),
                    "launch": self._g.read_u32(a + PLANT_LAUNCH_OFF),
                    "rate": self._g.read_u32(a + PLANT_RATE_OFF),
                })
            return out

    # ---- 自定义血量（同种植物通用，不持续回血）----
    @property
    def hp_targets(self) -> dict[int, int]:
        """当前自定义血量表：植物类型 → 设定血量。"""
        return dict(self._hp_targets)

    def hp_default(self, plant_id: int) -> int:
        """该植物的原始血量（首次修改前实测，否则用已知默认）。"""
        return self._hp_defaults.get(plant_id, DEFAULT_HP.get(plant_id, 300))

    def _record_default(self, plant_id: int):
        """首次修改前记录场上该植物的原始最大血量（供恢复）。"""
        if plant_id in self._hp_defaults:
            return
        found = [p["maxhp"] for p in self.list()
                 if p["type"] == plant_id and p["maxhp"]]
        self._hp_defaults[plant_id] = (
            found[0] if found else DEFAULT_HP.get(plant_id, 300))

    def set_hp(self, plant_id: int, hp: int):
        """把该种植物（场上现有 + 之后种下）的血量设为设定值，只写一次。

        首次修改前记录场上原始最大血量（无则用已知默认），供恢复。
        改的是当前/最大血量上限，植物之后仍会正常被咬掉血。
        """
        if not 0 <= plant_id < PLANT_COUNT:
            return
        self._record_default(plant_id)
        target = max(1, min(PLANT_HP_MAX, int(hp)))
        self._hp_targets[plant_id] = target
        # 场上已有的立刻改一次（含当前血量，等于设值时回满一次）
        with self._g.locked():
            for p in self.list():
                if p["type"] == plant_id:
                    self._write_hp(p["addr"], target)
        self._loop.start()

    @property
    def invincible_types(self) -> set[int]:
        """当前开启无敌的植物类型。"""
        return set(self._hp_invincible)

    def set_invincible(self, plant_id: int, on: bool):
        """开启/关闭该种植物的无敌（每 0.1 秒把当前血量回满到最大血量）。

        无敌与自定义血量独立：没有自定义血量时回满到场上原始最大血量。
        """
        if not 0 <= plant_id < PLANT_COUNT:
            return
        if not on:
            self._hp_invincible.discard(plant_id)
            self._stop_if_idle()
            return
        self._record_default(plant_id)
        self._hp_invincible.add(plant_id)
        target = self._hp_targets.get(plant_id)
        with self._g.locked():
            for p in self.list():
                if p["type"] == plant_id:
                    full = target if target is not None else p["maxhp"]
                    if full is not None:
                        self._g.write_u32(p["addr"] + PLANT_HP_OFF, full)
        self._loop.start()

    def clear_hp(self, plant_id: int, restore: bool = True) -> int:
        """取消该种植物的自定义血量与无敌；restore=True 时写回原始血量。"""
        self._hp_targets.pop(plant_id, None)
        self._hp_invincible.discard(plant_id)
        n = 0
        if restore:
            d = self._hp_defaults.get(plant_id, DEFAULT_HP.get(plant_id, 300))
            with self._g.locked():
                for p in self.list():
                    if p["type"] == plant_id:
                        self._write_hp(p["addr"], d)
                        n += 1
        self._stop_if_idle()
        return n

    def clear_all_hp(self, restore: bool = False) -> int:
        """取消全部自定义血量与无敌；restore=True 时把场上写回原始血量。"""
        n = 0
        for t in set(self._hp_targets) | self._hp_invincible:
            n += self.clear_hp(t, restore)
        self._stop_if_idle()
        return n

    def clear_all_cheats(self):
        """脱离游戏时调用：取消血量/间隔/发育/咀嚼设置并停线程。"""
        self.clear_all_hp()
        self.clear_all_rates()
        self._arm = None
        self._chew = None
        self._chew_busy.clear()
        self._loop.stop()

    # ---- 行动/产出间隔同步（射手开火、向日葵等产出）----
    @property
    def rate_targets(self) -> dict[int, int]:
        """当前同步到运行时字段的间隔：植物类型 → 间隔（厘秒）。"""
        return dict(self._rate_targets)

    def set_rate(self, plant_id: int, centiseconds: int,
                 apply_current: bool = True) -> int:
        """把该种植物的运行时行动/产出间隔设为设定值。

        apply_current=True 时立即改写场上现有植株（并纠正异常大的倒计时），
        返回改写株数；False 时跳过当前这批植株，只对之后新种下的生效。
        无论哪种模式，后台巡检都会让之后新种下的同种植物跟上设定值。
        """
        if not 0 <= plant_id < PLANT_COUNT:
            return 0
        target = max(0, min(REFRESH_MAX, int(centiseconds)))
        self._rate_targets[plant_id] = target
        if apply_current:
            self._rate_skip.pop(plant_id, None)
            n = self._apply_rate_now(plant_id)
        else:
            self._rate_skip[plant_id] = {
                p["addr"] for p in self.list() if p["type"] == plant_id}
            n = 0
        self._loop.start()
        return n

    def _apply_rate_now(self, plant_id: int) -> int:
        target = self._rate_targets.get(plant_id)
        if target is None:
            return 0
        n = 0
        with self._g.locked():
            for p in self.list():
                if p["type"] == plant_id:
                    self._write_rate(p, target)
                    n += 1
        return n

    def _write_rate(self, p: dict, target: int):
        a = p["addr"]
        if p["rate"] != target:
            self._g.write_u32(a + PLANT_RATE_OFF, target)
        launch = p["launch"]
        if target > 0 and launch is not None and launch > target:
            # 改过定义表后新种下的植物可能带异常大的初始倒计时，钳回一个周期
            self._g.write_u32(a + PLANT_LAUNCH_OFF, target)

    def clear_rate(self, plant_id: int):
        """取消该种植物的运行时间隔同步（不改写场上现有植株）。"""
        self._rate_targets.pop(plant_id, None)
        self._rate_skip.pop(plant_id, None)
        self._stop_if_idle()

    def clear_all_rates(self):
        """取消全部运行时间隔同步。"""
        self._rate_targets.clear()
        self._rate_skip.clear()
        self._stop_if_idle()

    # ---- 土豆发育锁定 ----
    @property
    def arm(self) -> int | None:
        """土豆发育锁定值（厘秒），None 未锁。"""
        return self._arm

    def set_arm(self, arm_cs: int | None):
        """锁定土豆发育时间（厘秒）；None 解除。"""
        self._arm = (None if arm_cs is None
                     else max(0, min(REFRESH_MAX, int(arm_cs))))
        if self._arm is None:
            self._stop_if_idle()
        else:
            self._loop.start()

    # ---- 大嘴花咀嚼时长 ----
    @property
    def chew(self) -> int | None:
        """大嘴花咀嚼时长设定（厘秒），None 表示不改写。"""
        return self._chew

    def set_chew(self, chew_cs: int | None):
        """设定大嘴花吞噬后的咀嚼时长（厘秒）；None 解除。

        不长于默认：立即把进行中/新一次咀嚼的剩余时间压到设定值；
        长于默认：在每次咀嚼刚开始（倒计时≈4000）时延长，当前这次不追改。
        """
        self._chew = (None if chew_cs is None
                      else max(0, min(REFRESH_MAX, int(chew_cs))))
        self._chew_busy.clear()
        if self._chew is None:
            self._stop_if_idle()
        else:
            self._loop.start()

    def _apply_chew(self, addr: int, cd: int | None):
        cd = cd if cd is not None else 0
        target = self._chew
        if target is None:
            return
        if target > CHOMPER_CHEW_DEFAULT:
            # 只在新一次咀嚼的初始窗口内延长；已延长过的同一轮不再重复
            if CHOMPER_CHEW_FRESH <= cd <= CHOMPER_CHEW_DEFAULT:
                if addr not in self._chew_busy:
                    if self._g.write_u32(addr + PLANT_COUNTDOWN_OFF, target):
                        self._chew_busy.add(addr)
            elif cd < CHOMPER_CHEW_FRESH:
                self._chew_busy.discard(addr)
        else:
            # 缩短/回到默认：不触碰约 70 的啃咬动画短倒计时
            if cd >= CHEW_MIN_WRITE and cd > target:
                self._g.write_u32(addr + PLANT_COUNTDOWN_OFF, target)

    def _stop_if_idle(self):
        if (not self._hp_targets and not self._hp_invincible
                and not self._rate_targets
                and self._arm is None and self._chew is None):
            self._loop.stop()

    # ---- 后台巡检 ----
    def _write_hp(self, addr: int, hp: int):
        self._g.write_u32(addr + PLANT_HP_OFF, hp)
        self._g.write_u32(addr + PLANT_MAXHP_OFF, hp)

    def _tick(self):
        if not self._g.attached:
            return
        with self._g.locked():
            present = set()
            for p in self.list():
                t, a = p["type"], p["addr"]
                present.add(a)
                hp = self._hp_targets.get(t)
                if hp is not None and p["maxhp"] != hp:
                    # 只给新出现的该种植物补写一次；改过之后（maxhp 已等于
                    # 目标）即使被咬也不再回写，植物照常掉血
                    self._write_hp(a, hp)
                if t in self._hp_invincible:
                    # 无敌：持续把当前血量回满（有自定义血量则回满到目标值）
                    full = hp if hp is not None else p["maxhp"]
                    if full is not None and p["hp"] != full:
                        self._g.write_u32(a + PLANT_HP_OFF, full)
                target = self._rate_targets.get(t)
                if target is not None:
                    skip = self._rate_skip.get(t)
                    if skip is None or a not in skip:
                        self._write_rate(p, target)
                if t == POTATO_ID and self._arm is not None:
                    cd = p["countdown"]
                    if cd is None:
                        continue
                    # 发育中：压到目标值；目标被拉长时对新种的也一次性拉长
                    if cd > self._arm or (self._arm > POTATO_ARM_DEFAULT
                                          and cd >= POTATO_ARM_DEFAULT - 10):
                        self._g.write_u32(a + PLANT_COUNTDOWN_OFF, self._arm)
                if t == CHOMPER_ID and self._chew is not None:
                    self._apply_chew(a, p["countdown"])
            # 植物对象可能被移除/复用，丢弃已不存在的轮次标记
            self._chew_busy &= present
            for skip in self._rate_skip.values():
                skip &= present
# -*- coding: utf-8 -*-
"""失焦不暂停：直接禁用“窗口失去焦点 → 游戏暂停”的那段代码。

游戏失去焦点时会调用 RVA 0x502C0 处的函数：冻结关卡并弹出
“游戏暂停 / 点击返回游戏”面板。函数入口为标准的
`push ebp; mov ebp, esp; and esp, -8`，把首字节替换成 `ret`（C3）
即可立即返回，整个失焦暂停功能失效；写回原字节（55）即恢复。

ESC / 菜单暂停走另一段代码，不受影响（2026-12-28 实测）。
补丁写入的是游戏镜像的可执行页（临时放开写保护），
关闭修改器或重新附加时自动还原。
"""
from __future__ import annotations

from ..constants import (FOCUS_PAUSE_ORIG_BYTE, FOCUS_PAUSE_PATCH_BYTE,
                         FOCUS_PAUSE_RVA, FOCUS_PAUSE_SIGNATURE)
from ..process import GameProcess


class FocusPause:
    """失焦暂停补丁的开关。

    ``wanted`` 记录用户的勾选意图：即使中途脱离/重新附加进程，
    只要重新附加成功就会自动重新打补丁。
    """

    def __init__(self, proc: GameProcess):
        self._proc = proc
        self._want = False
        self._patched = False

    # ---- 状态 ----
    @property
    def enabled(self) -> bool:
        """当前已附加的进程是否处于补丁状态。"""
        return self._patched

    @property
    def wanted(self) -> bool:
        """用户是否勾选“失焦不暂停”。"""
        return self._want

    # ---- 开关 ----
    def set_enabled(self, on: bool) -> bool:
        """勾选 / 取消勾选。操作失败返回 False。"""
        self._want = bool(on)
        return self.apply() if on else self.restore()

    def apply(self) -> bool:
        """给当前进程打补丁；未附加或代码特征不符返回 False。"""
        if not self._proc.attached:
            return False
        addr = self._proc.base + FOCUS_PAUSE_RVA
        cur = self._proc.read_bytes(addr, 1)
        if not cur:
            return False
        if cur[0] == FOCUS_PAUSE_PATCH_BYTE:   # 已是补丁状态
            self._patched = True
            return True
        sig = self._proc.read_bytes(addr, len(FOCUS_PAUSE_SIGNATURE))
        if sig != FOCUS_PAUSE_SIGNATURE:       # 版本不同，拒绝盲写
            return False
        self._patched = self._proc.write_code(
            addr, bytes((FOCUS_PAUSE_PATCH_BYTE,)))
        return self._patched

    def restore(self) -> bool:
        """还原原始字节。进程已退出时视为成功。"""
        if not self._proc.attached:
            self._patched = False
            return True
        if not self._patched:
            return True
        addr = self._proc.base + FOCUS_PAUSE_RVA
        cur = self._proc.read_bytes(addr, 1)
        if cur and cur[0] == FOCUS_PAUSE_PATCH_BYTE:
            self._proc.write_code(addr, bytes((FOCUS_PAUSE_ORIG_BYTE,)))
        self._patched = False
        return True

    def reattach(self):
        """重新附加进程后调用：仍在勾选状态则自动重新打补丁。"""
        self._patched = False
        if self._want:
            self.apply()
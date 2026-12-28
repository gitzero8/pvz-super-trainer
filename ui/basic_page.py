# -*- coding: utf-8 -*-
"""功能页：基础修改（阳光 / 游戏变速 / 失焦设置）。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.constants import SUN_MAX
from ui.page import Page
from ui.theme import COLOR_SUN, UI_FONT
from ui.widgets import num_key_validator

SPEED_PRESETS = (("0.25×", 0.25), ("0.5×", 0.5), ("1×", 1.0), ("2×", 2.0),
                 ("3×", 3.0), ("5×", 5.0), ("10×", 10.0))


class BasicPage(Page):
    title = "基础修改"

    def __init__(self, master, app):
        super().__init__(master, app)
        edit = ttk.LabelFrame(self, text="阳光")
        edit.pack(fill="x")
        sun_row = ttk.Frame(edit)
        sun_row.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Label(sun_row, text="当前阳光：").pack(side="left")
        self.sun_var = tk.StringVar(value="--")
        ttk.Label(sun_row, textvariable=self.sun_var,
                  font=(UI_FONT, 14, "bold"),
                  foreground=COLOR_SUN).pack(side="left", padx=(4, 0))
        row = ttk.Frame(edit)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Label(row, text="目标值：").pack(side="left")
        self.value_var = tk.StringVar(value="9990")
        vcmd = (self.register(num_key_validator(6)), "%P")
        ttk.Entry(row, textvariable=self.value_var, width=10,
                  validate="key", validatecommand=vcmd).pack(side="left", padx=6)
        ttk.Button(row, text="写入", width=8,
                   command=self._write).pack(side="left", padx=4)
        ttk.Button(row, text="+1000", width=8,
                   command=lambda: self._add(1000)).pack(side="left", padx=4)

        row2 = ttk.Frame(edit)
        row2.pack(fill="x", padx=10, pady=(0, 10))
        self.freeze_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="锁定阳光（消耗后自动回写为目标值）",
                        variable=self.freeze_var,
                        command=self._toggle_freeze).pack(side="left")

        speed = ttk.LabelFrame(self, text="游戏变速")
        speed.pack(fill="x", pady=(12, 0))
        srow = ttk.Frame(speed)
        srow.pack(fill="x", padx=10, pady=8)
        ttk.Label(srow, text="当前速度：").pack(side="left")
        self.game_speed_var = tk.StringVar(value="—")
        ttk.Label(srow, textvariable=self.game_speed_var,
                  font=(UI_FONT, 11, "bold"),
                  foreground=COLOR_SUN).pack(side="left", padx=(0, 10))
        for text, mult in SPEED_PRESETS:
            ttk.Button(srow, text=text, width=5,
                       command=lambda v=mult: self._set_speed(v)).pack(
                side="left", padx=2)

        focus = ttk.LabelFrame(self, text="失焦设置")
        focus.pack(fill="x", pady=(12, 0))
        self.keep_focus_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(focus, text="失焦不暂停（切到其他窗口时游戏继续运行）",
                        variable=self.keep_focus_var,
                        command=self._toggle_keep_focus).pack(
            anchor="w", padx=10, pady=8)

    # ---- 阳光 ----
    def _target(self) -> int:
        try:
            return max(0, min(SUN_MAX, int(self.value_var.get() or "0")))
        except ValueError:
            return 0

    def _write(self):
        v = self._target()
        if self.pvz.sun.write(v):
            self.log(f"阳光已写入 {v}")
        else:
            self.log("阳光写入失败：未附加进程或不在关卡内")

    def _set(self, value: int):
        self.value_var.set(str(value))
        self._write()

    def _add(self, delta: int):
        cur = self.pvz.sun.read()
        if cur is None:
            self.log("阳光读取失败：未附加进程或不在关卡内")
            return
        self._set(cur + delta)

    def _toggle_freeze(self):
        if not self.freeze_var.get():
            self.pvz.sun.unlock()
            self.log("已解除阳光锁定")
            return
        if self.pvz.sun.read() is None:
            self.log("锁定失败：未附加进程或不在关卡内")
            self.freeze_var.set(False)
            return
        v = self._target()
        self.pvz.sun.lock(v)
        self.log(f"阳光已锁定为 {v}")

    # ---- 变速 ----
    def _set_speed(self, mult: float):
        actual = self.pvz.speed.set(mult)
        if actual is None:
            self.log("变速失败：未附加游戏进程或代码特征不符")
            return
        self.log(f"游戏速度已设为 ×{actual:g}")
        self._update_speed_label()

    def _update_speed_label(self):
        speed = self.pvz.speed.read() if self.pvz.attached else None
        self.game_speed_var.set(f"×{speed:g}" if speed is not None else "—")

    # ---- 失焦暂停 ----
    def _toggle_keep_focus(self):
        on = self.keep_focus_var.get()
        if self.pvz.focus_pause.set_enabled(on):
            self.log("已开启失焦不暂停（切出窗口游戏不会暂停）" if on
                     else "已恢复失焦暂停")
            return
        self.keep_focus_var.set(not on)
        self.log("开启失败：未附加游戏进程或游戏版本不符")

    # ---- 刷新 ----
    def refresh(self):
        self._update_speed_label()
        if not self.pvz.attached:
            self.sun_var.set("--")
            if self.freeze_var.get():
                self.freeze_var.set(False)
                self.pvz.sun.unlock()
            return
        sun = self.pvz.sun.read()
        self.sun_var.set(str(sun) if sun is not None else "不在关卡内")
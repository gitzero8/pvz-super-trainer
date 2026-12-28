# -*- coding: utf-8 -*-
"""主窗口：顶部状态栏 + 左侧功能导航 + 右侧内容区 + 底部日志。

新增功能只需写一个 Page 子类并在 App.PAGES 注册一行，导航自动多一项。
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from core import PVZ
from ui.basic_page import BasicPage
from ui.belt_page import BeltPage
from ui.plant_page import PlantEditPage
from ui.theme import (ATTACH_EVERY, COLOR_OK, COLOR_SUN, MONO_FONT, NAV_ACTIVE,
                      NAV_BG, NAV_FG, NAV_FOOTER, NAV_SEL, NAV_WHITE, POLL_MS,
                      UI_FONT, WINDOW_SIZE, WINDOW_TITLE)
from ui.widgets import num_key_validator


class App:
    PAGES = (BasicPage, PlantEditPage, BeltPage)  # 新功能在此注册一行即可

    def __init__(self, root: tk.Tk):
        self.root = root
        self.pvz = PVZ()
        self._tick = 0
        self._nav_buttons: list[tk.Button] = []
        self._pages = []

        root.title(WINDOW_TITLE)
        root.geometry(WINDOW_SIZE)
        root.resizable(False, False)  # 固定窗口大小，避免误拖动缩放

        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")

        self._build_ui()
        self._select_page(0)
        self.root.after(POLL_MS, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- UI 骨架 ----------
    def _build_ui(self):
        top = ttk.Frame(self.root, padding=(12, 8))
        top.pack(fill="x")
        ttk.Label(top, text=WINDOW_TITLE,
                  font=(UI_FONT, 11, "bold")).pack(side="left")
        # 右侧先排固定控件，保证状态文字过长时只裁剪状态本身
        ttk.Button(top, text="重新附加", width=10,
                   command=self._reattach).pack(side="right")
        self._build_coin_box(top)
        self.status_var = tk.StringVar(value="正在查找游戏进程…")
        self.status_label = ttk.Label(top, textvariable=self.status_var)
        self.status_label.pack(side="left", padx=(12, 8))

        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)

        nav = tk.Frame(body, bg=NAV_BG, width=150)
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)
        content = ttk.Frame(body)
        content.pack(side="left", fill="both", expand=True)
        for idx, cls in enumerate(self.PAGES):
            btn = tk.Button(
                nav, text="  " + cls.title, anchor="w",
                bg=NAV_BG, fg=NAV_FG, activebackground=NAV_ACTIVE,
                activeforeground=NAV_WHITE, relief="flat", bd=0,
                font=(UI_FONT, 10), padx=14, pady=10,
                highlightthickness=0, cursor="hand2",
                command=lambda i=idx: self._select_page(i))
            btn.pack(fill="x")
            self._nav_buttons.append(btn)
            self._pages.append(cls(content, self))
        tk.Label(nav, text="更多功能敬请期待", bg=NAV_BG, fg=NAV_FOOTER,
                 font=(UI_FONT, 8)).pack(side="bottom", pady=10)

        log_frame = ttk.LabelFrame(self.root, text="日志")
        log_frame.pack(fill="x", padx=12, pady=(0, 10))
        self.log = tk.Text(log_frame, height=5, state="disabled",
                           font=(MONO_FONT, 9))
        self.log.pack(fill="x", padx=8, pady=6)

    def _build_coin_box(self, top):
        """标题栏右侧的金币显示与修改控件。"""
        box = ttk.Frame(top)
        box.pack(side="right", padx=(10, 10))
        ttk.Label(box, text="金币").pack(side="left")
        self.coin_var = tk.StringVar(value="--")
        ttk.Label(box, textvariable=self.coin_var, foreground=COLOR_SUN,
                  font=(UI_FONT, 10, "bold")).pack(side="left", padx=(4, 8))
        self.coin_entry_var = tk.StringVar(value="")
        vcmd = (self.root.register(num_key_validator(10)), "%P")
        self.coin_entry = ttk.Entry(box, textvariable=self.coin_entry_var,
                                    width=9, validate="key",
                                    validatecommand=vcmd)
        self.coin_entry.pack(side="left")
        ttk.Button(box, text="写入", width=6,
                   command=self._write_coins).pack(side="left", padx=(4, 0))
        ttk.Button(box, text="茅山剑法", width=10,
                   command=self._sword_technique).pack(side="left", padx=(8, 0))

    def _update_coin_label(self):
        coins = self.pvz.coins.read() if self.pvz.attached else None
        self.coin_var.set(f"{coins:,}" if coins is not None else "--")

    def _write_coins(self):
        text = self.coin_entry_var.get().strip()
        if not text.isdigit():
            self.log_msg("金币写入失败：请输入非负整数")
            return
        actual = self.pvz.coins.write(int(text)) if self.pvz.attached else None
        if actual is None:
            self._update_coin_label()
            self.log_msg("金币写入失败：未附加游戏进程或未读到玩家资料")
            return
        self.log_msg(f"金币已写入 {actual:,}")
        self._update_coin_label()

    def _sword_technique(self):
        """茅山剑法：取消僵尸护盾并把血量压到 1（下一次中弹即死）。"""
        if not self.pvz.attached:
            self.log_msg("茅山剑法：未附加游戏进程")
            return
        n = self.pvz.zombies.clear_hp()
        if n:
            self.log_msg(
                f"茅山剑法：{n} 只僵尸护盾已清零、血量压到 1（下一次中弹即死）")
        else:
            self.log_msg("茅山剑法：当前没有僵尸（或不在关卡内）")

    def _select_page(self, idx: int):
        for i, btn in enumerate(self._nav_buttons):
            selected = i == idx
            btn.configure(bg=NAV_SEL if selected else NAV_BG,
                          fg=NAV_WHITE if selected else NAV_FG)
        for p in self._pages:
            p.pack_forget()
        self._active = self._pages[idx]
        self._active.pack(fill="both", expand=True)
        self._active.refresh()

    # ---------- 动作 ----------
    def _reattach(self):
        self.pvz.detach()
        if self.pvz.attach():
            self.log_msg(f"已附加 PID {self.pvz.pid}")
            self._update_coin_label()
        else:
            self.log_msg("未找到游戏进程")

    # ---------- 轮询 ----------
    def _poll(self):
        self._tick += 1
        if not self.pvz.attached:
            if self._tick % ATTACH_EVERY == 1 and self.pvz.attach():
                self.log_msg(f"已附加 PlantsVsZombies.exe (PID {self.pvz.pid})")
        if self.pvz.attached:
            self.status_var.set(f"已附加 PID {self.pvz.pid}")
            self.status_label.configure(foreground=COLOR_OK)
        else:
            self.status_var.set("未找到游戏进程，等待启动…")
            self.status_label.configure(foreground="black")
        self._update_coin_label()
        self._active.refresh()
        self.root.after(POLL_MS, self._poll)

    # ---------- 日志 / 退出 ----------
    def log_msg(self, msg: str):
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("[%H:%M:%S] ") + msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _on_close(self):
        self.pvz.detach()
        self.root.destroy()
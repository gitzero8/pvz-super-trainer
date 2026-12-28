# -*- coding: utf-8 -*-
"""功能页基类。"""
from __future__ import annotations

from tkinter import ttk

from core import PVZ


class Page(ttk.Frame):
    """功能页基类：子类设置 title、实现 refresh()（由主循环周期调用）。"""

    title = "未命名"

    def __init__(self, master, app):
        super().__init__(master, padding=14)
        self.app = app
        self.pvz: PVZ = app.pvz

    def refresh(self):
        """周期刷新界面；默认无操作。"""

    def log(self, msg: str):
        self.app.log_msg(msg)
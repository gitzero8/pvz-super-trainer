# -*- coding: utf-8 -*-
"""植物大战僵尸超级修改器 —— 入口。

图形界面见 ui/，游戏内存逻辑见 core/；纯标准库实现（tkinter + ctypes）。
"""
from __future__ import annotations

import tkinter as tk

from ui import App


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
# -*- coding: utf-8 -*-
"""界面常量：配色、字体与刷新节奏。"""
from __future__ import annotations

POLL_MS = 500       # 界面刷新周期
ATTACH_EVERY = 4    # 未附加时每隔 N 次刷新尝试重新附加

WINDOW_TITLE = "植物大战僵尸超级修改器"
WINDOW_SIZE = "860x640"      # 固定窗口尺寸（不可缩放，保证日志区完整）

UI_FONT = "Microsoft YaHei UI"
MONO_FONT = "Consolas"

# 左侧导航
NAV_BG = "#2b2f36"
NAV_FG = "#cfd3da"
NAV_ACTIVE = "#3a4049"
NAV_SEL = "#1a73e8"
NAV_WHITE = "#ffffff"
NAV_FOOTER = "#6b7280"

# 内容区
COLOR_SUN = "#e6a817"
COLOR_WARN = "#c0392b"
COLOR_OK = "#27ae60"
COLOR_HINT = "#888888"
COLOR_EMPTY = "#999999"
# -*- coding: utf-8 -*-
"""后台周期任务封装：把“启动/停止守护线程”的样板代码收敛到一处。"""
from __future__ import annotations

import threading
from typing import Callable


class Loop:
    """固定周期的守护线程循环。

    start() 幂等：已在运行时先停止旧线程再启动。
    """

    def __init__(self, fn: Callable[[], None], interval: float, name: str):
        self._fn = fn
        self._interval = interval
        self._name = name
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        t = self._thread
        return t is not None and t.is_alive()

    def start(self):
        self.stop()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name=self._name, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        t = self._thread
        if t and t.is_alive():
            t.join(timeout=1.0)
        self._thread = None

    def _run(self):
        while not self._stop.is_set():
            self._fn()
            self._stop.wait(self._interval)
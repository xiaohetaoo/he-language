# -*- coding: utf-8 -*-
"""主窗顶部的版本状态后台查询。

从 ``核工坊Qt.py`` 抽出的独立服务：读 git 要串行跑 4 个子进程，
必须离开 GUI 线程；同一时刻只允许一个查询在飞，连按保存不会堆出一串
并发子进程。主窗只负责接收 ``好了`` 信号并刷新按钮/提示。
"""

import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

import 版本控制
from 异常边界 import 可恢复异常


class _版本任务(QRunnable):
    """跑一次 git 状态查询。由 版本查询器 丢进线程池。"""

    def __init__(self, 查询器, 目录):
        super().__init__()
        self._查询器 = 查询器
        self._目录 = 目录
        self.setAutoDelete(True)

    def run(self):
        try:
            状态 = 版本控制.状态(self._目录)
        except 可恢复异常 as e:  # noqa: BLE001 - 查询失败也必须回一个结果
            try:
                状态 = dict(版本控制.状态(""))
            except 可恢复异常:  # noqa: BLE001 - 连兜底都失败也要走完成回调
                状态 = {
                    "可用": False, "原因": "", "分支": "", "改动": [],
                    "领先": 0, "落后": 0, "有上游": False, "改动读失败": False,
                }
            状态["原因"] = "读取失败：%s" % e
        # 无论状态怎么来，都必须走到 _完成；否则查询器._飞行中 永远为
        # True，之后所有 查() 都只会覆盖 _待查，再也不会启动新任务。
        self._查询器._完成(self._目录, 状态)


class 版本查询器(QObject):
    """在后台线程里读 git 状态，结果用信号送回主线程。

    为什么必须挪出 GUI 线程：版本控制.状态() 串行跑 4 个 git 子进程
    （--is-inside-work-tree、rev-parse、status --porcelain、rev-list），
    每个超时上限 6 秒。以前 保存() 末尾直接同步调用它 —— 每按一次
    Ctrl+S 都要在 GUI 线程上等 git 返回。本仓库（150 个 blob）实测
    单次 272ms，仓库变大、放进网络盘、或被杀毒软件逐个文件扫描时
    就是秒级冻结。启动时改用 singleShot(0) 只是把它推迟到事件队列末尾，
    仍然在主线程同步跑，没解决卡顿。

    合并策略：同一时刻只允许一个查询在飞。飞行期间来的请求只记下
    「还要再查一次最新的」，落地后自动补跑 —— 连按保存不会堆出一串
    并发子进程，也不会把界面淹在一堆过期结果里。
    """

    好了 = Signal(object, str)  # (状态 dict, 这次查的是哪个目录)

    def __init__(self, 父=None):
        super().__init__(父)
        self._池 = QThreadPool(self)
        self._池.setMaxThreadCount(1)
        self._锁 = threading.Lock()
        self._飞行中 = False
        self._待查 = None
        self._停 = False

    def 查(self, 目录):
        with self._锁:
            if self._停:
                return
            if self._飞行中:
                self._待查 = 目录
                return
            self._飞行中 = True
        self._池.start(_版本任务(self, 目录))

    def _完成(self, 目录, 状态):
        """在工作线程里被调用 —— 只碰锁和信号，不碰界面控件。"""
        with self._锁:
            还有 = self._待查
            self._待查 = None
            # 不要先放成 False、等 emit 完再调 self.查(还有)：中间有一小段
            # 空档，GUI 线程若正好发起新查询，会先占住飞行位；随后这里
            # 再查(还有) 只能把旧目录塞进「待查」，等新查询落地后又回头
            # 跑一遍已经过期的目录。该补跑的请求在锁内直接占位。
            self._飞行中 = 还有 is not None
            if self._停:
                self._飞行中 = False
                return
        try:
            self.好了.emit(状态, 目录)
        except RuntimeError:
            # 窗口已经先被销毁（关掉窗口、测试里 deleteLater），
            # 底层 C++ 对象没了，信号发不出去 —— 直接放弃这次结果。
            return
        if 还有 is not None:
            with self._锁:
                # emit 期间主窗可能已经调用 停()（退出收尾）；停完不能再
                # 往线程池里补一个新查询，否则关窗后还在跑 git。
                if self._停:
                    self._飞行中 = False
                    return
                self._池.start(_版本任务(self, 还有))

    def 停(self):
        """退出前调用：不再回填结果，并等正在跑的任务收尾。"""
        with self._锁:
            self._停 = True
            self._待查 = None
        self._池.waitForDone(3000)

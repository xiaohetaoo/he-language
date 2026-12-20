# -*- coding: utf-8 -*-
"""Qt 界面的通用后台函数任务。

只做一件事：把一段**纯 Python 慢函数**丢到一个单线程池里，结果通过
Qt 信号回到 GUI 线程。调用方负责在回调里检查窗口是否还活着、结果是
否过期；这里不碰任何控件，也不做业务判断。

为什么单独成模块：快速打开、版本控制面板都需要「不阻塞 GUI 的
可取消读取」，以前一个用同步遍历、一个用主窗专用查询器，各写一套。

信号生命周期
------------
每个 `后台池` 只持有一个 `任务信号`，任务用递增的任务号关联回调；
任务完成、失败或被取消后，回调表立即删除对应项。
以前每跑一次就 `任务信号(self)` 一个子对象、从不删除 ——
版本面板反复刷新、快速打开反复开关时，信号对象会一直挂在池上；
现在池里只有一个信号，长期运行不再积累。
"""

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from 异常边界 import 可恢复异常


def _已取消(取消):
    if 取消 is None:
        return False
    if hasattr(取消, "is_set"):
        return bool(取消.is_set())
    try:
        return bool(取消())
    except 可恢复异常:  # noqa: BLE001 - 取消回调坏了不该让后台任务崩
        return False


class 任务信号(QObject):
    """一个后台池共享的完成/失败/取消信号。

    完成/失败信号都带任务号，池按号找到调用方注册的回调；
    这样不需要给每个任务建一个 QObject，也不会留下永久子对象。
    """

    完成 = Signal(object, object)  # (任务号, 结果)
    失败 = Signal(object, str)     # (任务号, 错误说明)
    取消 = Signal(object)          # (任务号)


class 函数任务(QRunnable):
    def __init__(self, 函数, 信号, 任务号=0, 取消=None):
        super().__init__()
        self._函数 = 函数
        self._信号 = 信号
        self._任务号 = 任务号
        self._取消 = 取消
        self.setAutoDelete(True)

    def _发(self, 信号名, *值):
        try:
            # 取出信号属性这个动作本身也可能遇到 C++ 对象已销毁：
            # 池/窗口先关掉、后台 runnable 还在收尾时，self._信号 已经是空壳。
            getattr(self._信号, 信号名).emit(*值)
        except (RuntimeError, AttributeError):
            # 接收方窗口已经销毁，Qt 的 C++ 对象没了。
            pass

    def run(self):
        if _已取消(self._取消):
            self._发("取消", self._任务号)
            return
        try:
            结果 = self._函数()
        except 可恢复异常 as e:  # noqa: BLE001 - 后台错误必须回主线程，不能静默消失
            # 扫描跑到一半被新查询/关窗作废时，函数会抛异常退出；这时任务
            # 已经作废，不能再把空异常文本当「失败」回调给界面。
            if _已取消(self._取消):
                self._发("取消", self._任务号)
            else:
                self._发("失败", self._任务号, "%s: %s" % (type(e).__name__, e))
        else:
            # 函数返回前也可能刚被取消（扫描循环发现取消后正常返回）：
            # 这时不能再把结果交给已经作废的调用方，按取消收尾并清掉回调。
            if _已取消(self._取消):
                self._发("取消", self._任务号)
            else:
                self._发("完成", self._任务号, 结果)


class 后台池(QObject):
    """后台池：默认单线程，同一时刻只跑一个任务，避免连点堆出并发子进程。

    需要「新任务立即顶掉旧任务」场景（如 F9 语法检查）可传 `最大线程=2`，
    配合调用方的取消事件与代次校验，让最新一次检查能马上开跑而旧结果被丢弃。
    """

    def __init__(self, 父=None, 最大线程=1):
        super().__init__(父)
        self._池 = QThreadPool(self)
        try:
            线程数 = max(1, int(最大线程))
        except (TypeError, ValueError):
            线程数 = 1
        self._池.setMaxThreadCount(线程数)
        self._任务号 = 0
        self._完成回调 = {}
        self._失败回调 = {}
        self._信号 = 任务信号(self)
        self._信号.完成.connect(self._完成回来了)
        self._信号.失败.connect(self._失败回来了)
        self._信号.取消.connect(self._取消掉了)

    def 跑(self, 函数, 完成, 失败=None, 取消=None):
        """启动一个任务，返回任务对象（调用方一般不需要保存）。"""
        self._任务号 += 1
        号 = self._任务号
        self._完成回调[号] = 完成
        self._失败回调[号] = 失败
        任务 = 函数任务(函数, self._信号, 号, 取消)
        self._池.start(任务)
        return 任务

    def _清掉(self, 号):
        self._完成回调.pop(号, None)
        self._失败回调.pop(号, None)

    def _完成回来了(self, 号, 结果):
        回调 = self._完成回调.pop(号, None)
        self._失败回调.pop(号, None)
        if 回调 is not None:
            回调(结果)

    def _失败回来了(self, 号, 说明):
        回调 = self._失败回调.pop(号, None)
        self._完成回调.pop(号, None)
        if 回调 is not None:
            回调(说明)

    def _取消掉了(self, 号):
        self._清掉(号)

    def 等(self, 毫秒=3000):
        """退出时等后台任务收尾；返回值同 QThreadPool.waitForDone。"""
        return self._池.waitForDone(毫秒)

    def 关闭(self, 毫秒=1000):
        """统一关闭：先清空回调表（作废在途结果），再等线程池收尾。"""
        self._完成回调.clear()
        self._失败回调.clear()
        return self._池.waitForDone(毫秒)

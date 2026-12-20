# -*- coding: utf-8 -*-
"""故障注入与竞态回归：坏 IO / 坏进程 / 后台任务失败取消关闭 / 并发记录。"""

import os
import subprocess
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from PySide6.QtCore import QCoreApplication  # noqa: E402
from 测试工具 import 检查器, 临时目录  # noqa: E402

应用 = QCoreApplication.instance() or QCoreApplication([])
import 后台任务  # noqa: E402
import 工坊运行  # noqa: E402
import 错误记录  # noqa: E402

验 = 检查器("查故障与竞态")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


def 泵(条件=None, 超时=2.0):
    截止 = time.time() + 超时
    while time.time() < 截止:
        应用.processEvents()
        if 条件 is not None and 条件():
            return True
        time.sleep(0.005)
    应用.processEvents()
    return 条件() if 条件 is not None else True


print("== 一、错误记录在坏路径 / 坏异常对象下绝不抛 ==")
临时 = 临时目录(prefix="核故障_")
原路径 = 错误记录._记录文件路径
原信息 = 错误记录._异常信息
try:
    错误记录.清空()
    错误记录._记录文件路径 = lambda: os.path.join(临时, "不存在的目录", "x.jsonl")
    条 = 错误记录.记录("故障注入", OSError("读失败"))
    检(条 is not None and 条.get("异常类型") == "OSError",
       "写文件失败仍返回内存条目", repr(条))

    def 坏信息(_):
        raise RuntimeError("模拟异常信息提取失败")

    错误记录._异常信息 = 坏信息
    检(错误记录.记录("故障注入2", ValueError("x")) is None,
       "记录器内部失败被吞掉、返回 None 且不抛")
finally:
    错误记录._记录文件路径 = 原路径
    错误记录._异常信息 = 原信息

print("== 二、多线程并发记录不丢不崩、内存有界 ==")
错误记录.清空()
路径 = os.path.join(临时, "并发.jsonl")
错误记录._记录文件路径 = lambda: 路径
错误们 = []


def 工人(号):
    try:
        for i in range(25):
            错误记录.记录("并发-%d" % 号, ValueError("错%d" % i))
    except Exception as e:  # noqa: BLE001 - 测试收集线程异常
        错误们.append(e)


try:
    线们 = [threading.Thread(target=工人, args=(i,)) for i in range(8)]
    for 线 in 线们:
        线.start()
    for 线 in 线们:
        线.join(5)
finally:
    错误记录._记录文件路径 = 原路径
检(not 错误们, "8 线程并发记录无异常", repr(错误们))
检(len(错误记录._内存) <= 错误记录.上限, "内存环形记录不超过上限",
   len(错误记录._内存))
检(len(错误记录.取最近(500)) == len(错误记录._内存),
   "取最近返回数量与内存一致")

print("== 三、工坊运行收尾遇到坏进程 / 坏流也不抛 ==")


class 坏流:
    def close(self):
        raise OSError("管道已坏")


class 坏进程:
    stdin = 坏流()
    stdout = 坏流()

    def wait(self, timeout=0):
        raise subprocess.TimeoutExpired("坏进程", timeout)

    def poll(self):
        raise OSError("进程不存在")


class 活线程:
    def is_alive(self):
        return True

    def join(self, timeout=0):
        raise RuntimeError("线程已销毁")


try:
    结果 = 工坊运行.收尾进程(坏进程(), 活线程(), 等待秒=0.01, 线程等待秒=0.01)
    检(结果 is not None, "收尾坏进程不抛，仍返回未退出的读线程")
    检(工坊运行.收尾进程(None) is None, "None 进程安全返回 None")
except Exception as e:  # noqa: BLE001
    检(False, "收尾坏进程不应抛异常", repr(e))

print("== 四、后台池失败隔离 / 取消 / 关闭 ==")
池 = 后台任务.后台池(最大线程=2)
收到 = []
收到失败 = []


def 慢任务():
    time.sleep(0.08)
    return "慢"


池.跑(lambda: 1 / 0, lambda r: 收到.append(("ok", r)),
      失败=lambda e: 收到失败.append(e))
池.跑(慢任务, lambda r: 收到.append(("慢", r)),
      失败=lambda e: 收到失败.append(e))
泵(lambda: len(收到失败) >= 1, 1.0)
检(len(收到失败) == 1 and "ZeroDivisionError" in (收到失败[0] or ""),
   "任务抛异常走失败回调且不影响后续任务", repr(收到失败))
泵(lambda: any(x[0] == "慢" for x in 收到), 1.0)
检(any(x[0] == "慢" for x in 收到), "失败任务旁边的正常任务仍完成", repr(收到))

池2 = 后台任务.后台池()
结果2 = []
取消事件 = threading.Event()
取消事件.set()
池2.跑(lambda: "不该跑", lambda r: 结果2.append(("ok", r)),
       取消=取消事件)
泵(None, 0.08)
检(结果2 == [], "开跑前已取消的任务不交付结果", repr(结果2))

池3 = 后台任务.后台池()
结果3 = []
池3.跑(lambda: "迟到结果", lambda r: 结果3.append(r))
池3.关闭(500)
泵(None, 0.05)
检(结果3 == [], "关闭后作废回调，迟到结果不再交给界面", repr(结果3))
try:
    池.关闭(1000)
    池2.关闭(1000)
except Exception as e:  # noqa: BLE001
    检(False, "池.关闭不应抛异常", repr(e))

print("== 五、收尾协调器单步失败隔离 / 重复收尾安全 ==")
import 工坊关闭  # noqa: E402


class 假器:
    def stop(self):
        raise RuntimeError("模拟定时器已销毁")


class 假窗:
    def __init__(self):
        self.保存次数 = 0
        self._大纲定时器 = 假器()

    def _恢复缩放光标(self):
        pass

    def _关掉辅助浮窗(self):
        raise RuntimeError("模拟窗口已销毁")

    def 停止(self, 静默=False):
        pass

    def _等后台收尾(self, 秒):
        pass

    def 存配置(self):
        self.保存次数 += 1


原记 = 工坊关闭.错误记录.记录
try:
    工坊关闭.错误记录.记录 = lambda *a, **k: None
    假 = 假窗()
    工坊关闭.收尾(假, 真退出=True)
    工坊关闭.收尾(假, 真退出=True)
    检(假.保存次数 == 2, "辅助步骤失败仍会保存配置且可重复收尾")
finally:
    工坊关闭.错误记录.记录 = 原记

raise SystemExit(验.结束())
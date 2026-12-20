# -*- coding: utf-8 -*-
"""测试目录的公共辅助工具（不是回归测试，登记在 跑全部.非回归脚本）。

只放跨测试脚本复用的薄工具，不改变任何生产代码：
  · 确保离屏：不弹窗、不抢焦点；
  · 临时目录：创建 / 清理一条龙；
  · 检查器：统一 PASS/FAIL 输出与失败汇总；
  · 等条件：让 Qt 事件循环推进到条件成立或超时。
"""

import atexit
import os
import shutil
import tempfile
import time

_登记临时目录 = set()


def _进程退出清理():
    for 路径 in tuple(_登记临时目录):
        清理目录(路径)


atexit.register(_进程退出清理)


def 确保离屏():
    """默认使用离屏 Qt，保留调用方显式设置的值。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")


def 计时倍率():
    """覆盖率插桩会按 3~10 倍拖慢 Python 循环：计时类断言按倍率放宽。"""
    return 8.0 if os.environ.get("COVERAGE_PROCESS_START") else 1.0


def 临时目录(prefix="核测试_", dir=None):
    """创建独立临时目录，返回绝对路径；调用方用 清理目录 收尾。

    同时在进程退出时兜底清理：即使某个脚本忘了写清理，也不会把临时目录
    留在 %TEMP% 里越积越多。需要提前删的场景仍应显式调用 清理目录。
    """
    路径 = tempfile.mkdtemp(prefix=prefix, dir=dir)
    _登记临时目录.add(路径)
    return 路径


def 清理目录(路径):
    """尽力删除临时目录；清理失败不影响断言结果。"""
    if 路径:
        _登记临时目录.discard(路径)
        shutil.rmtree(路径, ignore_errors=True)


def 等条件(判断, 超时=3.0):
    """推进 Qt 事件循环直到 判断() 为真或超时；返回是否成立。"""
    from PySide6.QtWidgets import QApplication

    截止 = time.time() + max(0.0, 超时)
    while time.time() < 截止:
        QApplication.processEvents()
        if 判断():
            return True
        time.sleep(0.005)
    QApplication.processEvents()
    return bool(判断())


def 等语法检查(窗, 超时=10.0):
    """测试专用：等主窗最新一轮 F9 后台检查收尾（生产代码不放等待接口）。"""
    return 等条件(lambda: not getattr(窗, "_检查中", False), 超时)


class 检查器:
    """统一断言计数与失败明细，`结束()` 返回进程退出码。"""

    def __init__(self, 标题="检查"):
        self.标题 = 标题
        self.失败 = []
        self.通过数 = 0

    def 检(self, 条件, 说明, 详情=""):
        条件 = bool(条件)
        if 条件:
            self.通过数 += 1
            print("  ok   %s" % 说明)
        else:
            self.失败.append(说明)
            print("  FAIL %s%s" % (说明, ("  " + str(详情)) if 详情 else ""))
        return 条件

    def 结束(self):
        print("%s：%d 项通过，%d 项失败" % (self.标题, self.通过数, len(self.失败)))
        if self.失败:
            for 项 in self.失败:
                print("   -", 项)
            return 1
        return 0
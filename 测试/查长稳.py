# -*- coding: utf-8 -*-
"""长稳/泄漏回归：多轮主窗与编辑器生命周期，支持 `--秒` 指定持续时长。

默认只跑约几秒作为回归冒烟；夜间/发布前可手动执行：
    py -3 测试/查长稳.py --秒 28800      # 8 小时
脚本持续新建/编辑/关闭文档，并周期性开关主窗，结束时检查文档集、
编辑器对象、QTimer 与后台任务池无残留。
"""

import gc
import os
import sys
import time
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from PySide6.QtCore import QEvent, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

配置临时 = 临时目录(prefix="核长稳配置_")
os.environ["核工坊_配置目录"] = 配置临时
应用 = QApplication.instance() or QApplication([])
import 核工坊Qt  # noqa: E402
import 编辑器  # noqa: E402
import 后台任务  # noqa: E402

验 = 检查器("查长稳")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


持续秒 = 4.0
for i, 项 in enumerate(sys.argv):
    if 项 == "--秒" and i + 1 < len(sys.argv):
        持续秒 = max(1.0, float(sys.argv[i + 1]))


def 泵(毫秒=0):
    截止 = time.time() + 毫秒 / 1000.0
    while True:
        应用.processEvents()
        if 毫秒 <= 0 or time.time() >= 截止:
            break
        time.sleep(0.002)


def 清延迟删除():
    for _ in range(3):
        应用.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        应用.processEvents()


print("== 一、5 轮主窗创建/编辑/关闭：窗口与后台资源无残留 ==")
窗弱引用们 = []
原顶层 = set(应用.topLevelWidgets())
try:
    for 轮 in range(5):
        窗 = 核工坊Qt.主窗()
        窗.show()
        泵(10)
        编 = 窗.新建()
        编.置文本("核定义 算(甲)：\n    核返回 甲 + 1\n核说(算(%d))\n" % 轮)
        泵(5)
        窗._收尾退出(真退出=True)
        窗.close()
        窗.deleteLater()
        泵(10)
        窗弱引用们.append(weakref.ref(窗))
        del 编, 窗
        清延迟删除()
        gc.collect()
    存活窗 = [i for i, w in enumerate(窗弱引用们) if w() is not None]
    检(not 存活窗, "5 轮主窗均被回收", 存活窗)
    剩余顶层 = [w for w in 应用.topLevelWidgets()
              if w not in 原顶层 and w.isVisible()]
    检(not 剩余顶层, "5 轮后没有残留的可见顶层窗口",
      [type(w).__name__ for w in 剩余顶层])
finally:
    for w in 应用.topLevelWidgets():
        if w not in 原顶层:
            try:
                w.close()
            except Exception:  # noqa: BLE001
                pass
    清延迟删除()

print("== 二、持续 %.1f 秒编辑/关闭循环：文档、编辑器、定时器回到基线 ==" % 持续秒)
窗 = None
try:
    窗 = 核工坊Qt.主窗()
    窗.show()
    泵(10)
    清延迟删除()
    基文档 = len(窗.文档集)
    基编 = len(窗.findChildren(编辑器.编辑器))
    基定时 = len(窗.findChildren(QTimer))
    样本 = "\n".join("核说(%d)" % i for i in range(40)) + "\n"
    起 = time.time()
    轮数 = 0
    while time.time() - 起 < 持续秒:
        编 = 窗.新建()
        编.置文本(样本 + "# %d\n" % 轮数)
        编.释放资源()
        窗.关闭文档(编, 强制=True)
        del 编
        轮数 += 1
        if 轮数 % 8 == 0:
            泵(2)
            清延迟删除()
    清延迟删除()
    gc.collect()
    泵(2)
    末文档 = len(窗.文档集)
    末编 = len(窗.findChildren(编辑器.编辑器))
    末定时 = len(窗.findChildren(QTimer))
    print("  完成 %d 轮，耗时 %.1fs；文档 %d→%d，编辑器 %d→%d，定时器 %d→%d"
          % (轮数, time.time() - 起, 基文档, 末文档, 基编, 末编, 基定时, 末定时))
    检(轮数 > 0, "持续循环至少完成一轮")
    检(末文档 == 基文档, "长稳循环后文档集回到基线", (基文档, 末文档))
    检(末编 == 基编, "长稳循环后编辑器对象回到基线", (基编, 末编))
    检(末定时 == 基定时, "长稳循环后 QTimer 数量回到基线", (基定时, 末定时))
finally:
    if 窗 is not None:
        窗._收尾退出(真退出=True)
        窗.close()
        应用.processEvents()
    清延迟删除()
    清理目录(配置临时)

print("== 三、后台任务池关闭后无回调泄漏 ==")
池 = 后台任务.后台池(最大线程=2)
回调们 = []
池.跑(lambda: 1 + 1, lambda r: 回调们.append(("ok", r)),
      失败=lambda e: 回调们.append(("坏", e)))
泵(50)
池.关闭(800)
回放前 = list(回调们)
泵(60)
检(list(回调们) == 回放前, "池关闭后不再追加迟到回调", 回调们)

raise SystemExit(验.结束())
# -*- coding: utf-8 -*-
"""局部放大截图 —— 按**实际像素比例**裁剪。

关键点：`窗.grab()` 出来的是**设备像素**（2250 宽），而
`控件.geometry()` 给的是**逻辑像素**（1500 宽）。两者差 1.5 倍 ——
上一版就是没换算，裁出来的位置全偏了。

所以要先算比例：`比例 = 整图.width() / 窗.width()`。
"""
import os
import sys
import tempfile

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, 根)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = [sys.argv[0]]

输出 = os.path.join(根, "截图审查")
os.makedirs(输出, exist_ok=True)

from PySide6.QtWidgets import QApplication  # noqa: E402
from 测试工具 import 等语法检查  # noqa: E402

import 核工坊Qt  # noqa: E402


def 等(应用, 次=20):
    for _ in range(次):
        应用.processEvents()


def 窗内位置(控件, 顶):
    x, y = 0, 0
    w = 控件
    while w is not None and w is not 顶:
        g = w.geometry()
        x += g.x()
        y += g.y()
        w = w.parentWidget()
    return x, y


def 截(窗, 控件, 名, 外扩=10):
    整图 = 窗.grab().toImage()
    比例 = 整图.width() / max(1, 窗.width())
    x, y = 窗内位置(控件, 窗)
    # 逻辑像素 → 设备像素
    X = int(max(0, (x - 外扩) * 比例))
    Y = int(max(0, (y - 外扩) * 比例))
    W = int(min((控件.width() + 外扩 * 2) * 比例, 整图.width() - X))
    H = int(min((控件.height() + 外扩 * 2) * 比例, 整图.height() - Y))
    if W <= 0 or H <= 0:
        print("  !!  %s 位置算出来是空的" % 名)
        return
    整图.copy(X, Y, W, H).save(os.path.join(输出, 名 + ".png"))
    print("  ok  %s  (%d,%d %dx%d 比例%.2f)" % (名, X, Y, W, H, 比例),
          flush=True)


应用 = QApplication.instance() or QApplication(sys.argv)
窗 = 核工坊Qt.主窗()
窗.resize(1500, 940)
窗.show()
等(应用, 24)
窗.换主题("深色")

# —— A. 语法错误的控制台输出 ——
坏 = os.path.join(tempfile.gettempdir(), "视觉_坏.xht")
with open(坏, "w", encoding="utf-8") as f:
    f.write("核定义 f(:\n    核说(1)\n")
窗.打开(坏)
等(应用, 12)
窗.检查语法()
等语法检查(窗)
等(应用, 16)
截(窗, 窗.控制台, "A_语法错误_控制台")

# —— B. 空状态 ——
窗.新建()
等(应用, 20)
if 窗.当前 is not None:
    截(窗, 窗.当前, "B_空状态_编辑区")

# —— C. 顶行（标题栏）——
窗.打开(os.path.join(根, "例子", "03_容器与函数.xht"))
等(应用, 16)
截(窗, 窗.顶行, "C_顶行")

# —— D. 标签栏 + 面包屑 ——
截(窗, 窗.标签栏, "D_标签栏")
截(窗, 窗.屑, "D2_面包屑")

# —— E. 状态栏三块 ——
截(窗, 窗.状态左, "E1_状态左")
截(窗, 窗.状态项目, "E2_状态项目")
截(窗, 窗.状态右, "E3_状态右")

# —— F. 活动栏 + 项目树 ——
截(窗, 窗.竖条, "F_活动栏")
截(窗, 窗.树, "G_项目树")

# —— H. 语法对照表 ——
截(窗, 窗.对照框, "H_语法对照表")

# —— I. 运行面板 ——
截(窗, 窗.运行框, "I_运行面板")

try:
    os.remove(坏)
except OSError:
    pass
print("完成")

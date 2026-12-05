# -*- coding: utf-8 -*-
"""补上两个对话框的截图（关于 / 版本控制）—— 深度审查 D1 漏掉的。

上一轮脚本里这两个因为参数不对失败了：
    关于对话框(主窗, 内核版本)
    版本控制窗口(主窗, 目录)

这次按正确签名调，并且**不强制 resize**（上一轮把 440×150 的查找框
拉到 760×600，布局散架，看起来像 bug —— 其实是对话框本该固定尺寸，
那个问题已经修了）。
"""
import os
import sys

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, 根)
sys.argv = [sys.argv[0]]

输出 = os.path.join(根, "截图审查", "深度")
os.makedirs(输出, exist_ok=True)

from PySide6.QtWidgets import QApplication  # noqa: E402

import 核工坊Qt  # noqa: E402


def 等(应用, 次=18):
    for _ in range(次):
        应用.processEvents()


应用 = QApplication.instance() or QApplication(sys.argv)
窗 = 核工坊Qt.主窗()
窗.resize(1500, 940)
窗.show()
等(应用, 24)
窗.换主题("深色")
等(应用, 12)

# —— 关于 ——
import 帮助窗口  # noqa: E402

try:
    框 = 帮助窗口.关于对话框(窗, 核工坊Qt.核.版本)
    框.show()
    等(应用, 16)
    框.grab().toImage().save(os.path.join(输出, "D1_关于.png"))
    print("  ok  D1_关于  (%dx%d)" % (框.width(), 框.height()))
    框.close()
except Exception as e:  # noqa: BLE001
    print("  !!  关于 失败：%s" % e)

等(应用, 6)

# —— 版本控制 ——
import 版本控制窗口  # noqa: E402

try:
    框 = 版本控制窗口.版本控制窗口(窗, 根)
    框.show()
    等(应用, 20)
    框.grab().toImage().save(os.path.join(输出, "D1_版本控制.png"))
    print("  ok  D1_版本控制  (%dx%d)" % (框.width(), 框.height()))
    框.close()
except Exception as e:  # noqa: BLE001
    print("  !!  版本控制 失败：%s" % e)

# —— 复验：查找对话框现在应该是固定尺寸 ——
import 查找对话框  # noqa: E402

try:
    框 = 查找对话框.查找对话框(窗, None)
    框.show()
    等(应用, 14)
    # 故意尝试拉大 —— 应该无效
    框.resize(900, 700)
    等(应用, 10)
    框.grab().toImage().save(os.path.join(输出, "D1_查找_固定尺寸复验.png"))
    print("  ok  D1_查找_固定尺寸复验  (拉大后仍是 %dx%d)"
          % (框.width(), 框.height()))
    框.close()
except Exception as e:  # noqa: BLE001
    print("  !!  查找复验 失败：%s" % e)

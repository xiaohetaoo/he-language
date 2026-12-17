# -*- coding: utf-8 -*-
"""全面视觉审查：把所有界面状态各截一张，逐张看。

覆盖：
  1. 主窗 · 深色 · 有文件
  2. 主窗 · 浅色 · 有文件
  3. 主窗 · 无文件（空状态）
  4. 设置窗口
  5. 帮助窗口
  6. 版本历史
  7. 查找替换
  8. 控制台有输出
  9. 窄窗口（1200 宽）
 10. 语法错误状态

截图一律用 窗口.grab()（进程内渲染），不依赖屏幕抓图。

输出到 截图审查/ 目录 —— 不放工作区根，免得乱。

用法：python 测试/视觉审查.py
"""
import os
import shutil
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

记 = []


def 等(应用, 次=16):
    for _ in range(次):
        应用.processEvents()


def 存(窗, 名, 应用):
    等(应用, 12)
    路径 = os.path.join(输出, 名 + ".png")
    窗.grab().toImage().save(路径)
    记.append(名)
    print("  ok  %s" % 名, flush=True)


def 主():
    应用 = QApplication.instance() or QApplication(sys.argv)
    窗 = 核工坊Qt.主窗()
    窗.resize(1500, 940)
    窗.show()
    等(应用, 20)

    # —— 1. 深色 · 有文件 ——
    窗.换主题("深色")
    窗.打开(os.path.join(根, "例子", "03_容器与函数.xht"))
    等(应用, 20)
    存(窗, "01_主窗_深色_有文件", 应用)

    # —— 2. 浅色 · 有文件 ——
    窗.换主题("浅色")
    等(应用, 12)
    存(窗, "02_主窗_浅色_有文件", 应用)

    # —— 3. 无文件（空状态）——
    窗.新建()
    等(应用, 12)
    存(窗, "03_主窗_空状态", 应用)

    # —— 4. 有控制台输出 ——
    窗.打开(os.path.join(根, "例子", "01_你好.xht"))
    等(应用, 10)
    窗._写控制台("核> 你好，核语言！\n核> 3\n核> 运行完成\n")
    存(窗, "04_主窗_控制台有输出", 应用)

    # —— 5. 语法错误 ——
    坏 = os.path.join(tempfile.gettempdir(), "视觉审查_坏.xht")
    with open(坏, "w", encoding="utf-8") as f:
        f.write("核定义 f(:\n    核说(1)\n")
    窗.打开(坏)
    等(应用, 10)
    窗.检查语法()
    等语法检查(窗)
    存(窗, "05_主窗_语法错误", 应用)

    # —— 6. 窄窗口 ——
    窗.打开(os.path.join(根, "例子", "03_容器与函数.xht"))
    窗.resize(1200, 800)
    等(应用, 16)
    存(窗, "06_主窗_窄窗口1200", 应用)
    窗.resize(1500, 940)
    等(应用, 10)

    # —— 7. 设置窗口 ——
    try:
        import 设置窗口Qt
        框 = 设置窗口Qt.设置对话框(窗)
        框.resize(760, 580)
        框.show()
        存(框, "07_设置窗口", 应用)
        框.close()
        等(应用, 5)
    except Exception as e:  # noqa: BLE001
        print("  !! 设置窗口截图失败：%s" % e)

    # —— 8. 帮助窗口 ——
    try:
        import 帮助窗口
        框 = 帮助窗口.帮助对话框(窗) if hasattr(帮助窗口, "帮助对话框") else None
        if 框 is None:
            框 = 帮助窗口.版本历史对话框(窗, 核工坊Qt.核.版本)
        框.resize(760, 620)
        框.show()
        存(框, "08_帮助或版本历史", 应用)
        框.close()
        等(应用, 5)
    except Exception as e:  # noqa: BLE001
        print("  !! 帮助窗口截图失败：%s" % e)

    # —— 9. 查找替换 ——
    try:
        import 查找对话框
        框 = None
        for 名 in ("查找对话框", "查找替换对话框"):
            if hasattr(查找对话框, 名):
                框 = getattr(查找对话框, 名)(窗)
                break
        if 框 is not None:
            框.resize(560, 420)
            框.show()
            存(框, "09_查找替换", 应用)
            框.close()
            等(应用, 5)
    except Exception as e:  # noqa: BLE001
        print("  !! 查找对话框截图失败：%s" % e)

    try:
        os.remove(坏)
    except OSError:
        pass

    print()
    print("共 %d 张，在 %s" % (len(记), 输出))


主()

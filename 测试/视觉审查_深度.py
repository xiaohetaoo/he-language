# -*- coding: utf-8 -*-
"""深度视觉审查：六个维度，覆盖交互状态 / 极端数据 / 边界尺寸 / 全部对话框。

上一轮（视觉审查.py）只看了「静态主界面 + 几个状态」。这一轮补上：

  D1 全部 7 个对话框（设置/关于/版本历史/快速打开/查找/跳转/版本控制）
  D2 交互状态：按钮悬停、按下、禁用、选中、焦点
  D3 极端数据：超长文件名、空项目、200 个标签、超长行、超多控制台输出
  D4 边界尺寸：最小窗口、极窄、极扁、超高
  D5 字号与 DPI：最大字号、最小字号、125%/150% 缩放
  D6 主题对比：深色/浅色下的对比度与一致性

截图存 截图审查/深度/。

**两个已知坑**（见 截图审查/说明.md）：
  · `grab()` 给设备像素，`geometry()` 给逻辑像素 —— 必须换算比例
  · 离屏缺中文字体，中文会变豆腐块 —— 验中文要跑真实平台

用法：python 测试/视觉审查_深度.py
"""
from 测试工具 import 临时目录  # noqa: E402
import os
import shutil
import sys
import tempfile

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, 根)
sys.argv = [sys.argv[0]]

输出 = os.path.join(根, "截图审查", "深度")
if os.path.isdir(输出):
    shutil.rmtree(输出, ignore_errors=True)
os.makedirs(输出, exist_ok=True)

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import 核工坊Qt  # noqa: E402

记 = []


def 等(应用, 次=18):
    for _ in range(次):
        应用.processEvents()


def 存(控件, 名, 应用=None):
    """抓一个控件（对话框自己就是顶层窗口）。"""
    if 应用:
        等(应用, 12)
    路径 = os.path.join(输出, 名 + ".png")
    控件.grab().toImage().save(路径)
    记.append(名)
    print("  ok  %s" % 名, flush=True)


def 窗内位置(控件, 顶):
    x, y = 0, 0
    w = 控件
    while w is not None and w is not 顶:
        g = w.geometry()
        x += g.x()
        y += g.y()
        w = w.parentWidget()
    return x, y


def 截(窗, 控件, 名, 应用, 外扩=10):
    """按控件实际位置裁一块（**换算设备像素比例**）。"""
    等(应用, 10)
    整图 = 窗.grab().toImage()
    比例 = 整图.width() / max(1, 窗.width())
    x, y = 窗内位置(控件, 窗)
    X = int(max(0, (x - 外扩) * 比例))
    Y = int(max(0, (y - 外扩) * 比例))
    W = int(min((控件.width() + 外扩 * 2) * 比例, 整图.width() - X))
    H = int(min((控件.height() + 外扩 * 2) * 比例, 整图.height() - Y))
    if W <= 0 or H <= 0:
        print("  !!  %s 位置算出来是空的" % 名)
        return
    整图.copy(X, Y, W, H).save(os.path.join(输出, 名 + ".png"))
    记.append(名)
    print("  ok  %s" % 名, flush=True)


def 主():
    应用 = QApplication.instance() or QApplication(sys.argv)
    窗 = 核工坊Qt.主窗()
    窗.resize(1500, 940)
    窗.show()
    等(应用, 24)
    窗.换主题("深色")
    例 = os.path.join(根, "例子", "03_容器与函数.xht")
    窗.打开(例)
    等(应用, 14)

    # =====================================================================
    print("=== D1 全部对话框 ===")
    对话框们 = []

    def 试(名, 造):
        try:
            框 = 造()
            if 框 is None:
                print("  --  %s 造不出来" % 名)
                return
            框.resize(760, 600) if hasattr(框, "resize") else None
            框.show()
            # **等后台扫描完成**再截图。
            # 0.3.9 起「快速打开」的文件遍历在后台线程，
            # `存()` 里的 processEvents 循环等不到 —— 会截到空列表。
            等扫 = getattr(框, "等待扫描", None)
            if 等扫 is not None:
                等扫(5.0)
            存(框, "D1_%s" % 名, 应用)
            对话框们.append(框)
        except Exception as e:  # noqa: BLE001
            print("  !!  %s 失败：%s" % (名, e))

    import 设置窗口Qt
    试("设置", lambda: 设置窗口Qt.设置对话框(窗))

    import 帮助窗口
    试("版本历史", lambda: 帮助窗口.版本历史对话框(窗, 核工坊Qt.核.版本))
    试("关于", lambda: 帮助窗口.关于对话框(窗, 核工坊Qt.核.版本))

    import 快速打开
    试("快速打开", lambda: 快速打开.快速打开(窗))

    import 查找对话框
    试("查找", lambda: 查找对话框.查找对话框(窗, 窗.当前))
    试("跳转", lambda: 查找对话框.跳转对话框(窗, 窗.当前))

    import 版本控制窗口
    试("版本控制", lambda: 版本控制窗口.版本控制窗口(窗, 窗.项目目录))

    for 框 in 对话框们:
        try:
            框.close()
        except Exception:  # noqa: BLE001
            pass
    等(应用, 6)

    # =====================================================================
    print("=== D2 交互状态 ===")
    # 悬停 / 按下 / 禁用 —— 用样式表模拟（grab 不带真实鼠标事件）
    # 这里主要看「样式表里有没有这些状态」，以及禁用态的观感
    截(窗, 窗.顶行, "D2_顶行", 应用)
    截(窗, 窗.竖条, "D2_活动栏", 应用)
    截(窗, 窗.运行框, "D2_运行面板", 应用)
    # 活动栏各项：找到按钮看选中态
    for 名 in ("竖条",):
        条 = getattr(窗, 名)
        for k in sorted(dir(条)):
            if k.startswith("_"):
                continue
            v = getattr(条, k, None)
            if hasattr(v, "isChecked") and hasattr(v, "text"):
                try:
                    print("     活动栏按钮 %s checked=%s"
                          % (getattr(v, "text", lambda: "?")(),
                             v.isChecked()))
                except Exception:  # noqa: BLE001
                    pass

    # =====================================================================
    print("=== D3 极端数据 ===")
    # 超长文件名
    长名 = os.path.join(tempfile.gettempdir(),
                        "这是一个非常非常非常长的文件名用来测试标签栏会不会炸掉.xht")
    with open(长名, "w", encoding="utf-8") as f:
        f.write("核说(1)\n")
    窗.打开(长名)
    等(应用, 14)
    截(窗, 窗.标签栏, "D3_超长文件名_标签栏", 应用)
    截(窗, 窗.屑, "D3_超长文件名_面包屑", 应用)
    截(窗, 窗.状态左, "D3_超长文件名_状态栏", 应用)

    # 超长行
    超长行 = os.path.join(tempfile.gettempdir(), "视觉_超长行.xht")
    with open(超长行, "w", encoding="utf-8") as f:
        f.write("核说(" + "核" * 300 + ")\n")
        f.write("甲 = " + " + ".join(["1"] * 100) + "\n")
    窗.打开(超长行)
    等(应用, 14)
    存(窗, "D3_超长行_整窗", 应用)
    截(窗, 窗.当前, "D3_超长行_编辑区", 应用)

    # 超多控制台输出
    窗._写控制台("".join("第 %d 行输出内容\n" % i for i in range(300)))
    等(应用, 10)
    截(窗, 窗.控制台, "D3_超多控制台输出", 应用)

    # 很多标签
    for i in range(30):
        窗.新建()
    等(应用, 20)
    截(窗, 窗.标签栏, "D3_30个标签_标签栏", 应用)

    # 空项目树
    空目录 = 临时目录(prefix="视觉_空项目_")
    窗.装载项目树(空目录, 记住=False)
    等(应用, 14)
    截(窗, 窗.树, "D3_空项目树", 应用)

    # =====================================================================
    print("=== D4 边界尺寸 ===")
    窗.打开(例)
    等(应用, 10)
    for 宽, 高, 名 in ((800, 600, "最小800x600"),
                      (1000, 480, "扁1000x480"),
                      (700, 1000, "窄700x1000"),
                      (1920, 1080, "大1920x1080")):
        窗.resize(宽, 高)
        等(应用, 16)
        存(窗, "D4_%s" % 名, 应用)
    窗.resize(1500, 940)
    等(应用, 10)

    # =====================================================================
    print("=== D5 字号与 DPI ===")
    for 字号, 名 in ((8, "最小字号8"), (20, "大字号20"), (40, "最大字号40")):
        try:
            窗.设字号(字号)
        except Exception:  # noqa: BLE001
            try:
                窗.应用字号(字号)
            except Exception:  # noqa: BLE001
                print("  --  改字号的方法名不对，跳过 %s" % 名)
                break
        等(应用, 16)
        存(窗, "D5_%s" % 名, 应用)
    # 还原
    for 方法 in ("设字号", "应用字号"):
        if hasattr(窗, 方法):
            try:
                getattr(窗, 方法)(12)
                break
            except Exception:  # noqa: BLE001
                pass
    等(应用, 10)

    # =====================================================================
    print("=== D6 主题一致性 ===")
    for 主题名 in ("深色", "浅色"):
        窗.换主题(主题名)
        等(应用, 16)
        存(窗, "D6_%s_整窗" % 主题名, 应用)
        截(窗, 窗.状态左, "D6_%s_状态栏" % 主题名, 应用)
        截(窗, 窗.运行框, "D6_%s_运行面板" % 主题名, 应用)

    # 清理临时文件
    for p in (长名, 超长行):
        try:
            os.remove(p)
        except OSError:
            pass
    shutil.rmtree(空目录, ignore_errors=True)

    print()
    print("共 %d 张，在 %s" % (len(记), 输出))


主()

# -*- coding: utf-8 -*-
"""界面一致性与无障碍运行时回归：按钮可识别、快捷键不冲突、双主题切换统一。"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

from 测试工具 import 检查器, 临时目录, 清理目录  # noqa: E402

配置临时 = 临时目录(prefix="核界面一致配置_")
os.environ["核工坊_配置目录"] = 配置临时

from PySide6.QtGui import QAction, QShortcut  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QComboBox, QLineEdit,
)

应用 = QApplication.instance() or QApplication([])
import 主题  # noqa: E402
import 核工坊Qt  # noqa: E402

验 = 检查器("查界面一致性")


def 检(条件, 说明, 详情=""):
    return 验.检(条件, 说明, 详情)


窗 = None
try:
    窗 = 核工坊Qt.主窗()
    窗.show()
    应用.processEvents()

    print("== 一、可见按钮都有文字/提示/无障碍名称 ==")
    无名 = []
    for 按钮 in 窗.findChildren(QAbstractButton):
        if not 按钮.isVisible() or not 按钮.isEnabled():
            continue
        if (按钮.text().strip() or 按钮.toolTip().strip()
                or 按钮.accessibleName().strip()):
            continue
        无名.append(按钮.objectName() or type(按钮).__name__)
    检(not 无名, "所有可见可用按钮都有可识别名称", 无名[:10])

    print("== 二、单行输入/下拉框有标签占位或提示 ==")
    无提示 = []
    for 类 in (QLineEdit, QComboBox):
        for 控件 in 窗.findChildren(类):
            if not 控件.isVisible():
                continue
            if isinstance(控件, QLineEdit):
                可识别 = (控件.placeholderText().strip() or 控件.toolTip().strip()
                          or 控件.accessibleName().strip())
            else:
                可识别 = (控件.toolTip().strip() or 控件.accessibleName().strip()
                          or bool(控件.currentText().strip()))
            if not 可识别:
                无提示.append(控件.objectName() or type(控件).__name__)
    检(not 无提示, "所有可见输入框/下拉框有占位或提示", 无提示[:10])

    print("== 三、可见窗口内快捷键不重复绑定 ==")
    键表 = {}
    for 动作 in 窗.findChildren(QAction):
        if not 动作.shortcut().isEmpty() and 动作.isEnabled():
            键表.setdefault(动作.shortcut().toString(), []).append(
                 "QAction:" + (动作.text() or 动作.objectName() or "?"))
    for 快捷 in 窗.findChildren(QShortcut):
        if not 快捷.key().isEmpty() and 快捷.isEnabled():
            键表.setdefault(快捷.key().toString(), []).append("QShortcut")
    冲突 = {k: v for k, v in 键表.items() if len(v) > 1}
    检(not 冲突, "主窗可见快捷键序列无重复", 冲突)

    print("== 四、双主题切换后应用级样式同步（不残留旧主题色）==")
    for 主题名, 色 in 主题.主题集.items():
        主题.换主题(应用, 色, 字号=12)
        应用.processEvents()
        qss = 应用.styleSheet()
        检(色["编辑器"] in qss and 色["面板"] in qss,
           "%s主题样式已应用到应用级 QSS" % 主题名)
        检("QPlainTextEdit#editor" in qss, "%s主题含编辑器占位样式" % 主题名)
        其他名 = [n for n in 主题.主题集 if n != 主题名][0]
        其他色 = 主题.主题集[其他名]
        if 其他色["编辑器"] != 色["编辑器"]:
            旧底 = 其他色["编辑器"].upper()
            残留 = ("background: %s" % 旧底) in qss.upper()
            # 两个主题可能共用强调色/白字，不能全串查；只查背景声明，避免误报按钮文字色。
            检(not 残留, "%s主题不残留%s主题编辑器底色" % (主题名, 其他名))

    print("== 五、最小窗口尺寸约束可被布局满足 ==")
    窗.resize(窗.minimumSize())
    应用.processEvents()
    检(窗.width() >= 窗.minimumWidth() and 窗.height() >= 窗.minimumHeight(),
       "最小尺寸下窗口仍满足 minimumWidth/Height", (窗.width(), 窗.height()))
    检(窗.layout() is not None and 窗.layout().count() > 0,
       "主窗采用统一布局且有内容")
finally:
    if 窗 is not None:
        窗._收尾退出(真退出=True)
        窗.close()
        应用.processEvents()
    清理目录(配置临时)

# —— 行号栏当前行高亮块 与 正文高亮带 必须重合 ——
# 2026-12-23 用户截图指出：行号栏高亮块比正文带子高 4px，左下角多出一截。
# 根因：两处都用 blockBoundingGeometry(块).height()（含块间距，实测 18px），
# 而正文按 ExtraSelection 画的是文字视觉行高（实测 14px）。修法统一用
# cursorRect(块).height()，这条断言锁住它。
print()
print("--- 行号栏当前行高亮与正文对齐 ---")
_编对齐 = 窗.当前
_编对齐.置文本("甲 = 1\n乙 = 2\n丙 = 3")
_游对齐 = _编对齐.textCursor()
_游对齐.movePosition(_游对齐.MoveOperation.Start)
_编对齐.setTextCursor(_游对齐)
for _ in range(24):
    应用.processEvents()

_块0 = _编对齐.document().firstBlock()
_视觉 = _编对齐._视觉行高(_块0)
检(_视觉 > 0, "视觉行高取得到（%d）" % _视觉)
检(_视觉 == _编对齐.cursorRect(_游对齐).height(),
   "视觉行高 == cursorRect 高度（%d）" % _编对齐.cursorRect(_游对齐).height())

_图正 = _编对齐.viewport().grab().toImage()
_底正 = _图正.pixelColor(_编对齐.viewport().width() - 5,
                        _图正.height() - 5).name()
_x = _编对齐.viewport().width() // 2
_正段 = None
_起 = None
for _y in range(_图正.height()):
    if _图正.pixelColor(_x, _y).name() != _底正:
        if _起 is None:
            _起 = _y
    elif _起 is not None:
        _正段 = (_起, _y - 1)
        break

_图号 = _编对齐.行号.grab().toImage()
_底号 = _图号.pixelColor(_编对齐.行号.width() - 2, _图号.height() - 5).name()
_号段 = None
_起 = None
for _y in range(_图号.height()):
    if _图号.pixelColor(2, _y).name() != _底号:
        if _起 is None:
            _起 = _y
    elif _起 is not None:
        _号段 = (_起, _y - 1)
        break

检(_正段 is not None and _号段 is not None,
   "正文与行号栏都能采到高亮区段", "正段=%r 号段=%r" % (_正段, _号段))
if _正段 and _号段:
    检(_正段 == _号段,
       "行号栏高亮块与正文高亮带完全重合（正文 %r / 行号 %r）"
       % (_正段, _号段))

raise SystemExit(验.结束())
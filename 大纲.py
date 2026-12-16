# -*- coding: utf-8 -*-
"""当前文件的函数 / 类大纲（项目栏下方那棵小树）。

提取逻辑是纯函数 `取大纲(文本)`：逐行扫，跳过三引号字符串与注释，
认出 `核定义`、`核类`（前面可带 `核异步`）以及英文 `def` / `class`
（可带 `async`）和它们的缩进层级，
返回 [(缩进列数, 种类, 名字, 行号), …]。

界面部分是 `大纲树(QTreeWidget)`：按缩进拼成可展开的树，单击发
`跳转(行号)` 信号，由主窗把光标跳到当前文档的那一行。
"""

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

import 核

_定义 = re.compile(
    r"^[ \t\u3000]*(?:(?:核异步|async)[ \t\u3000]+)?"
    r"(?P<种类>核定义|def|核类|class)[ \t\u3000]+(?P<名>[^\s(（:：,，]+)"
)


def _缩进列数(空白, 制表宽=4):
    宽 = max(1, int(制表宽 or 4))
    列 = 0
    for 字 in 空白:
        if 字 == "\t":
            列 += 宽 - (列 % 宽)
        elif 字 == "\u3000":
            列 += 2
        else:
            列 += 1
    return 列


def 取大纲(文本, 制表宽=4):
    """扫出文本里全部 核定义 / 核类，带缩进列数、种类、名字和 1 起行号。

    `制表宽` 与编辑器的制表符显示宽度一致（可设置 1–16，默认 4）；
    制表符按制表位对齐，混用 Tab 与空格时的层级才和屏幕上看到的一样。
    """
    结果 = []
    起始引号 = None
    宽 = max(1, int(制表宽 or 4))
    for 号, 行 in enumerate((文本 or "").splitlines(), 1):
        _, 注释起, 未闭合 = 核.扫描行(行, 起始引号)
        在串里 = 起始引号 is not None
        起始引号 = 未闭合
        if 在串里:
            continue
        码 = 行[:注释起] if 注释起 is not None and 注释起 >= 0 else 行
        m = _定义.match(码)
        if not m:
            continue
        名 = m.group("名")
        缩进文本 = 码[:len(码) - len(码.lstrip(" \t\u3000"))]
        种类 = "核类" if m.group("种类") in ("核类", "class") else "核定义"
        结果.append((
            _缩进列数(缩进文本, 宽),
            种类,
            名,
            号,
        ))
    return 结果


class 大纲树(QTreeWidget):
    """显示当前文件大纲的树，单击条目发出 跳转(行号)。"""

    跳转 = Signal(int)

    def __init__(self, 父=None):
        super().__init__(父)
        self.setObjectName("大纲树")
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setIndentation(14)
        self.itemClicked.connect(self._点了)
        self.itemActivated.connect(self._点了)

    def 设大纲(self, 条目):
        """按 取大纲 的返回值重建整棵树。

        每次编辑都会重建，但用户手动折叠起来的分支不能跟着被重置成
        全部展开；先记下折叠项的路径，重建后按路径恢复。
        """
        折叠 = set()

        def 记折叠(项, 路):
            键 = 路 + (项.text(0),)
            if not 项.isExpanded():
                折叠.add(键)
            for 序 in range(项.childCount()):
                记折叠(项.child(序), 键 + (序,))

        for 序 in range(self.topLevelItemCount()):
            记折叠(self.topLevelItem(序), (序,))
        self.clear()
        栈 = []
        for 缩进, 种类, 名, 行号 in 条目:
            while 栈 and 缩进 <= 栈[-1][0]:
                栈.pop()
            文本 = ("类 " + 名) if 种类 == "核类" else (名 + "()")
            项 = QTreeWidgetItem([文本])
            项.setData(0, Qt.UserRole, 行号)
            项.setToolTip(0, "第 %d 行" % 行号)
            if 栈:
                栈[-1][1].addChild(项)
            else:
                self.addTopLevelItem(项)
            栈.append((缩进, 项))

        def 恢复(项, 路):
            键 = 路 + (项.text(0),)
            项.setExpanded(键 not in 折叠)
            for 序 in range(项.childCount()):
                恢复(项.child(序), 键 + (序,))

        for 序 in range(self.topLevelItemCount()):
            恢复(self.topLevelItem(序), (序,))

    def _点了(self, 项, _列=0):
        if 项 is None:
            return
        行号 = 项.data(0, Qt.UserRole)
        if 行号:
            try:
                self.跳转.emit(int(行号))
            except (TypeError, ValueError):
                pass
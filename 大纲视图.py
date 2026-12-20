# -*- coding: utf-8 -*-
"""大纲树控件（Qt 界面部分，从 大纲.py 拆出）。

`大纲.py` 保持纯逻辑（不导入 Qt），界面层从这里取 QTreeWidget 子类；
大纲.py 通过惰性 __getattr__ 继续兼容旧的 `大纲.大纲树` 写法。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem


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
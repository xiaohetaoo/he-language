# -*- coding: utf-8 -*-
"""查找 / 替换 对话框（Qt 版）。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout,
)

import 主题
import 界面核心


def _还活着(对象):
    """PySide6 包装对象底下的 C++ 对象还在不在。

    查找框是**非模态**的：开着的期间用户完全可以去关掉那个标签
    （`关闭文档` 会 setParent(None) + deleteLater）。之后 Python 这边
    仍攥着旧的 编辑器 引用，读任何属性都会抛
    RuntimeError: Internal C++ object (编辑器) already deleted ——
    而且抛在 Qt 的槽里，界面上什么都不显示，只往 stderr 打一行，
    用户看到的就是「按了查找下一个，没反应」。
    """
    if 对象 is None:
        return False
    try:
        from shiboken6 import isValid
    except ImportError:       # 理论上不会发生，PySide6 一定带 shiboken6
        return True
    try:
        return bool(isValid(对象))
    except RuntimeError:
        return False


class 查找对话框(QDialog):
    """非模态的查找替换框，像 PyCharm 那样停在编辑器上方。"""

    def __init__(self, 主窗: 界面核心.查找对话框宿主, 编辑器):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.编辑器 = 编辑器
        self.setWindowTitle("查找 / 替换")
        self.setModal(False)
        self.resize(440, 150)
        self.setStyleSheet(主窗.styleSheet())
        # 主窗换主题时要被 核工坊Qt.主窗._同步对话框样式 重新套一遍
        self.跟主题 = True
        # **不再设 WindowStaysOnTopHint**（本轮修）。
        #
        # 那个标志是「压在所有窗口之上」，不分是不是本程序的窗口：用户切到
        # 浏览器、资源管理器，这个查找框仍然盖在最上层，还抢不到焦点、
        # 关不掉 —— 只能先点回核工坊。它想要的效果（浮在编辑器上面）本来
        # 就由「父窗口是主窗」保证了：有父窗口的对话框始终在主窗之上。
        #
        # 顺带也能进任务栏之外的正常层级，与设置/帮助/版本控制几个对话框
        # 的窗口行为保持一致。
        self.setWindowFlag(Qt.WindowStaysOnTopHint, False)

        if 编辑器 is not None:
            游 = 编辑器.textCursor()
            if 游.hasSelection():
                # 只预填**单行**选区：QTextCursor.selectedText() 用 U+2029
                # 当换行符，多行选区塞进单行 QLineEdit 后显示成一条长串，
                # 按「查找下一个」永远匹配不到（编辑器里的换行是 \n）。
                # 用户选中两三行再 Ctrl+F 很常见，以前搜索框里会出现
                # 一个看着像空格、实际是 U+2029 的怪字符。
                初 = 游.selectedText()
                if "\u2029" not in 初 and "\n" not in 初 and len(初) <= 500:
                    self._初选 = 初

        self._建界面()

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        网 = QGridLayout()
        网.setHorizontalSpacing(主题.间距)
        网.setVerticalSpacing(主题.间距)

        查找标 = QLabel("查找")
        网.addWidget(查找标, 0, 0)
        self.查找框 = QLineEdit()
        self.查找框.setObjectName("输入框")
        self.查找框.setAccessibleName("查找内容")
        self.查找框.setToolTip("要查找的文字")
        查找标.setBuddy(self.查找框)
        self.查找框.returnPressed.connect(self.查找下一个)
        网.addWidget(self.查找框, 0, 1)

        替换标 = QLabel("替换")
        网.addWidget(替换标, 1, 0)
        self.替换框 = QLineEdit()
        self.替换框.setObjectName("输入框")
        self.替换框.setAccessibleName("替换为")
        self.替换框.setToolTip("替换成的文字")
        替换标.setBuddy(self.替换框)
        self.替换框.returnPressed.connect(self.替换当前)
        网.addWidget(self.替换框, 1, 1)

        钮列 = QVBoxLayout()
        钮列.setSpacing(4)
        for 文本, 槽 in (
            ("查找下一个", self.查找下一个),
            ("替换", self.替换当前),
            ("全部替换", self.全部替换),
        ):
            钮 = QPushButton(文本)
            # 不设 autoDefault：否则对话框显示时 Qt 会把「默认按钮」
            # 转给其中一个，回车键就去执行它，而不是用户以为的那个动作。
            钮.setAutoDefault(False)
            # 主操作给主按钮色：查找框回车本来就走「查找下一个」，
            # 视觉上要能看出这一列里哪个是默认动作；其余三个保持次级色。
            if 文本 == "查找下一个":
                钮.setProperty("primary", "true")
            钮.clicked.connect(槽)
            钮列.addWidget(钮)
        网.addLayout(钮列, 0, 2, 2, 1)

        布局.addLayout(网)

        行 = QHBoxLayout()
        self.勾区分 = QCheckBox("区分大小写")
        行.addWidget(self.勾区分)
        行.addStretch(1)
        self.计数 = QLabel("")
        # 用 objectName 交给 QSS，而不是行内写死颜色：
        # 行内颜色在换主题时不会更新（浅底上会变成看不清的浅灰）。
        self.计数.setObjectName("hintText")
        行.addWidget(self.计数)
        关 = QPushButton("关闭")
        关.setAutoDefault(False)
        关.clicked.connect(self.close)
        行.addWidget(关)
        布局.addLayout(行)

        if getattr(self, "_初选", ""):
            self.查找框.setText(self._初选)
            self.查找框.selectAll()
        self.查找框.setFocus()
        # **固定尺寸，不让用户拉伸**（深度审查 D1 发现的问题）。
        #
        # 这个框的内容是固定的（两个输入框 + 三个按钮 + 一行选项），
        # 拉大只会让控件散架 —— 实测拉到 760×600 时按钮和选项被甩到
        # 上下两端，中间大片空白，看着像布局坏了。
        #
        # 必须在**建完界面之后**才调：sizeHint() 要等所有子控件
        # 都加进布局才有正确值。
        提示 = self.sizeHint()
        self.setFixedSize(max(440, 提示.width()), max(150, 提示.height()))

    def _当前编辑器(self):
        if self.主窗.当前 is not None:
            self.编辑器 = self.主窗.当前
        # 主窗已经没有当前文档（标签被关光了）时，不能退回那个旧引用 ——
        # 它可能已经被 deleteLater 销毁。这里判一次活，死了就当没有编辑器。
        if not _还活着(self.编辑器):
            self.编辑器 = None
        return self.编辑器

    def _没编辑器(self):
        self.计数.setText("没有打开的文档")
        return None

    def 查找下一个(self):
        编 = self._当前编辑器()
        if 编 is None:
            return self._没编辑器()
        词 = self.查找框.text()
        if not 词:
            return
        if 编.查找下一个(词, self.勾区分.isChecked()):
            self.计数.setText("已定位")
        else:
            self.计数.setText("没找到")

    def 替换当前(self):
        编 = self._当前编辑器()
        if 编 is None:
            return self._没编辑器()
        词 = self.查找框.text()
        if not 词:
            return
        if 编.替换当前(词, self.替换框.text(), self.勾区分.isChecked()):
            # 不能先写「已替换 1 处」再调 查找下一个() —— 后者会把计数
            # 立刻改写成「已定位」，用户根本看不到替换成功的提示。
            # 这里自己往下找一次，把两件事合成一句话说清楚。
            还有 = 编.查找下一个(词, self.勾区分.isChecked())
            self.计数.setText("已替换 1 处，已定位下一处" if 还有 else "已替换 1 处，没有更多了")
        else:
            self.计数.setText("没找到")

    def 全部替换(self):
        编 = self._当前编辑器()
        if 编 is None:
            return self._没编辑器()
        词 = self.查找框.text()
        if not 词:
            return
        次数 = 编.全部替换(词, self.替换框.text(), self.勾区分.isChecked())
        self.计数.setText("没找到" if 次数 == 0 else "已替换 %d 处" % 次数)


class 跳转对话框(QDialog):
    """转到指定行。"""

    def __init__(self, 主窗: 界面核心.跳转对话框宿主, 编辑器):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.编辑器 = 编辑器
        self.setWindowTitle("转到行")
        self.setModal(True)
        self.setStyleSheet(主窗.styleSheet())
        self.跟主题 = True

        布局 = QHBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        行号标 = QLabel("行号")
        布局.addWidget(行号标)
        self.框 = QLineEdit()
        self.框.setObjectName("输入框")
        self.框.setAccessibleName("行号")
        self.框.setToolTip("输入要跳转的行号")
        行号标.setBuddy(self.框)
        # 行号最多四五位，不需要 QLineEdit 默认的 200px 理想宽。
        # 不限的话 sizeHint 是 371，而对话框原来固定 260，输入框只剩 100px。
        self.框.setMaximumWidth(180)
        self.框.returnPressed.connect(self.跳)
        布局.addWidget(self.框, 1)
        钮 = QPushButton("跳转")
        # 这是本对话框唯一的主动作，明确标成主按钮；
        # autoDefault 关掉，免得被 Qt 换成别的按钮抢走回车。
        钮.setAutoDefault(False)
        钮.setDefault(True)
        钮.setProperty("primary", "true")
        钮.clicked.connect(self.跳)
        布局.addWidget(钮)

        # 内容固定（一个标签 + 一个输入框 + 一个按钮），拉伸只会散架；
        # 但按内容 hint 定尺寸，不再写死 260×90，避免高 DPI/大字体下
        # 把「行号」或「跳转」裁掉。
        self.setFixedSize(max(260, self.sizeHint().width()),
                          max(90, self.sizeHint().height()))

        if 编辑器 is not None:
            行, _ = 编辑器.当前行列()
            self.框.setText(str(行))
            self.框.selectAll()

    def 跳(self):
        文 = self.框.text().strip()
        # 中文输入法下很容易打出全角数字「１２」—— int("１２") 直接 ValueError，
        # 用户明明看着是数字，却收到「行号要写 1 到 N 之间的整数」。
        # 先把全角数字折成半角，再解析。
        文 = 文.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
        try:
            行 = int(文)
        except ValueError:
            行 = 0
        编 = self.编辑器
        if 编 is not None and not _还活着(编):
            编 = None
        if 编 is not None and 行 >= 1 and 编.跳到行(行):
            # close() 结束模态循环；回收交给调用方（主窗.跳到行 在 exec()
            # 之后有一句 deleteLater）。两处都排删除的话，同一个对象会收到
            # 两次 DeferredDelete —— 第一次已销毁，第二次拿到空壳。
            self.close()
            return
        # 跳不过去要**说出来**。以前输错（空、字母、0、超出末行）时
        # 什么都不发生：对话框不动、没有任何提示，用户以为按钮坏了。
        总 = 编.document().blockCount() if 编 is not None else 0
        提示 = ("行号要写 1 到 %d 之间的整数" % 总) if 总 else "先打开一个文件再跳转"
        状态 = getattr(self.主窗, "状态", None)
        if 状态 is not None:
            状态(提示)
        self.框.setFocus()
        self.框.selectAll()

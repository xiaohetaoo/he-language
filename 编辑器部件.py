# -*- coding: utf-8 -*-
"""编辑器附属控件：行号栏（含折叠三角）与块折叠数据。

从 编辑器.py 拆出，降低单文件体积；编辑器.py 仍重新导出这些名字，
旧调用方不受影响。
"""

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPen, QTextBlockUserData
from PySide6.QtWidgets import QWidget

import 主题


def 挑等宽字体():
    """挑一个系统里有的等宽字体。"""
    已有 = set(QFontDatabase.families())
    for 名 in 主题.等宽候选:
        if 名 in 已有:
            return 名
    return "Courier New"


class 折叠数据(QTextBlockUserData):
    """挂在块上的折叠标记。

    为什么不用 QTextBlock.setUserState()：
    **userState 被 QSyntaxHighlighter 内部占用** —— Qt 每次重新高亮都会
    把上一块的 userState 往下一块传播（默认值 -1，即所有位都是 1）。
    用一个位当折叠标记会和它打架：新文档里每一块都「看起来已折叠」；
    而高亮一跑，真正的折叠标记又会被传播过来的值冲掉。
    QTextBlockUserData 才是 Qt 给「用户自己的块级数据」准备的位置，
    高亮器不碰它，且它会跟着块一起在编辑中搬运。
    """

    __slots__ = ("折叠", "区头文本", "区止块", "区界块")

    def __init__(self):
        super().__init__()
        self.折叠 = False
        # 折叠区缓存。折叠区() 要向下扫到区域结束，800 个并列折叠头
        # 实测一次全文重算 32ms —— 是「有折叠时每敲一键重算全文」里
        # 最贵的一项。而区域边界只由「本行的缩进与行尾冒号」和
        # 「区域外第一个缩进不深于本行的行」两处决定，只要这两处没被
        # 改到，缓存就依然成立（见 折叠区 / _缓存边界）。
        self.区头文本 = None    # 建缓存时本行的文本
        self.区止块 = None      # 区域最后一块
        self.区界块 = None      # 让区域停下来的那一块（None = 一直到最后）


class 行号区(QWidget):
    #: 折叠三角占用的左边距（像素）。行号是右对齐的，两者不会打架。
    #: 这是**初值**：按行号调整宽度 会按当前字体把它调成 16~28，
    #: 行号栏的宽度里也照这个数留白，三角才不会压到数字上。
    折叠栏宽 = 16

    def __init__(self, 编辑器):
        super().__init__(编辑器)
        self.编辑器 = 编辑器
        # 给 QSS 一个钩子：行号栏是 QWidget 子类，会被全局 QWidget 的
        # font-size 覆盖，必须靠 #gutter 规则才能跟正文字号一致。
        self.setObjectName("gutter")
        # 宽度按「最大行号位数」自适应，至少 3 位（58px）。
        # 太窄时两位数就挤到边缘，正文看起来像被行号压住了。
        self.宽度 = 58
        self.setFixedWidth(self.宽度)
        # 折叠三角的悬停高亮：移上去变亮，让用户知道这里能点
        self._悬停块 = -1
        self.setMouseTracking(True)

    def 按行号调整宽度(self, 总行数):
        """按「最大行号位数」和当前字体的实际字宽算宽度。

        以前是 `16 + 位数*9`，9 这个系数只在小字号下凑巧够用：
        字号调到 20/22 时，三位数字实测要 35~39px，而宽度仍是 43，
        减掉右边距 10 就只剩 33 —— 数字被裁掉一部分，
        看起来就像行号「缺了一半」。
        """
        位数 = max(3, len(str(max(1, 总行数))))
        fm = self.fontMetrics()
        数字宽 = fm.horizontalAdvance("8" * 位数)
        # 折叠栏跟着字号长：小字号 16px 够用，40 号字时三角要 24px 宽，
        # 还按 16 算就会挤到行号上。上限 28，免得行号栏左边空一大块。
        self.折叠栏宽 = max(16, min(28, fm.height() + 2))
        # 10 = 右边距（paintEvent 里 drawText 用的是 宽度-10）；
        # 左边要留够**整个折叠栏**，不是原来的 8px ——
        # 行号右对齐后左端正好落在「宽度-10-数字宽」＝8，
        # 而三角画在 2~16（大字号更宽），第一位数字被压在三角底下。
        # 实测 9~40 号字全都重叠，40 号字时压掉 14px。
        新宽 = max(28, 数字宽 + 10 + self.折叠栏宽)
        if 新宽 != self.宽度:
            self.宽度 = 新宽
            self.setFixedWidth(新宽)
            return True
        return False

    def sizeHint(self):
        return QSize(self.宽度, 0)

    def paintEvent(self, 事件):
        色 = self.编辑器.主窗.主题
        绘 = QPainter(self)
        绘.fillRect(self.rect(), QColor(色["行号底"]))
        绘.setFont(self.编辑器.font())

        编辑器 = self.编辑器
        块 = 编辑器.firstVisibleBlock()
        号 = 块.blockNumber() + 1
        # 坐标换算（这里错过两次，两次都表现为「行标是歪的」）：
        #   blockBoundingGeometry 给的是**内容坐标**；加 contentOffset() 后
        #   得到的是**视口坐标**，而不是行号栏自己的坐标。
        #   行号栏和视口同属编辑器，但左上角并不重合：视口被 setViewportMargins
        #   推到行号栏右边，视口上方还有样式表的 padding-top。
        #   所以必须补上「视口 y - 行号栏 y」这个差。
        #   上一版减的是 self.y()——行号栏的 y 恰好等于它自己的内边距（6px），
        #   相当于把行号整体上移 6px，用户看到的就是行标歪、和正文对不齐。
        偏移 = 编辑器.viewport().y() - self.y()
        顶 = (
            int(
                编辑器.blockBoundingGeometry(块)
                .translated(编辑器.contentOffset())
                .top()
            )
            + 偏移
        )

        当前号 = 编辑器.当前行号()
        while 块.isValid() and 顶 <= 事件.rect().bottom():
            高 = int(编辑器.blockBoundingRect(块).height())
            if 块.isVisible() and 顶 + 高 >= 事件.rect().top():
                是当前 = 块.blockNumber() == 当前号
                # 高亮块只用「文字视觉行高」，与正文那条带子同高；
                # 块几何高度含块间距，会多出几像素（见 编辑器绘制._补当前行边）。
                # 当前行的高亮带要**贯穿行号栏**。正文里那条带子画到
                # 视口左边就断了，行号栏还是底色，看着像高亮少了半截；
                # PyCharm / VS Code 都是整行连起来的。
                if 是当前:
                    高亮高 = 编辑器._视觉行高(块) or 高
                    绘.fillRect(0, 顶, self.宽度, 高亮高, QColor(色["当前行"]))
                # 当前行的行号用正文色，其余用行号灰（与 PyCharm 一致）；
                # 眼睛跟着光标走时能立刻找到「我在第几行」。
                if 是当前:
                    绘.setPen(QPen(QColor(色["文本"])))
                else:
                    绘.setPen(QPen(QColor(色["行号字"])))
                # 矩形高度用这一块的实际高度，垂直居中交给 AlignVCenter。
                # 换字体（Cascadia/Consolas 行高不同）也不会错位。
                绘.drawText(
                    0, 顶, self.宽度 - 10, 高,
                    Qt.AlignRight | Qt.AlignVCenter, str(号),
                )
                if 编辑器.可折叠(块):
                    self._画折叠三角(绘, 块, 顶, 高, 色)
            块 = 块.next()
            顶 += 高
            号 += 1

    def _画折叠三角(self, 绘, 块, 顶, 高, 色):
        """在行号左侧画折叠三角：展开是 ▼，已折叠是 ▶。

        **尺寸随行高缩放**（P2-24）。以前三角写死 7×6 像素：
        12 号字下勉强能看，把字号拉到 40 时行高 56px，
        那个小三角缩在行的正中间，既看不清也不好点。
        现在按行高的 22% 算半宽，夹在 [3, 折叠栏宽-4] 之内。
        """
        展开 = not self.编辑器.已折叠(块)
        色键 = "行号字"
        if 块.blockNumber() == self._悬停块:
            色键 = "文本"          # 悬停时变亮，提示可点
        绘.setPen(Qt.NoPen)
        绘.setBrush(QColor(色.get(色键, 色["行号字"])))
        中 = 顶 + 高 // 2
        # 半宽上限按**折叠栏**算（栏宽随字号变），保证三角右缘始终
        # 落在折叠栏内，不会压到右边的行号数字上。
        半 = max(3, min(int(高 * 0.22), max(3, (self.折叠栏宽 - 4) // 2)))
        横 = 半 * 2          # 横向占的格数
        左 = max(2, (self.折叠栏宽 - 横) // 2)
        if 展开:
            # ▼ 向下的三角
            绘.drawPolygon([
                QPoint(左, 中 - 半), QPoint(左 + 横, 中 - 半),
                QPoint(左 + 横 // 2, 中 + 半),
            ])
        else:
            # ▶ 向右的三角
            绘.drawPolygon([
                QPoint(左, 中 - 半), QPoint(左, 中 + 半),
                QPoint(左 + 横, 中),
            ])
        绘.setBrush(Qt.NoBrush)

    def 折叠三角处(self, 位置):
        """这个坐标是不是落在某个折叠三角上？是则返回块，否则 None。"""
        if 位置.x() > self.折叠栏宽:
            return None
        块 = self.编辑器._块在y(位置.y())
        if 块 is None or not 块.isVisible():
            return None
        return 块 if self.编辑器.可折叠(块) else None

    def mousePressEvent(self, 事件):
        if 事件.button() == Qt.LeftButton:
            块 = self.折叠三角处(事件.position().toPoint())
            if 块 is not None:
                self.编辑器.切换折叠(块)
                return
        super().mousePressEvent(事件)

    def mouseMoveEvent(self, 事件):
        块 = self.折叠三角处(事件.position().toPoint())
        新 = 块.blockNumber() if 块 is not None else -1
        if 新 != self._悬停块:
            self._悬停块 = 新
            self.update()
        self.setCursor(Qt.PointingHandCursor if 块 is not None else Qt.ArrowCursor)
        super().mouseMoveEvent(事件)

    def leaveEvent(self, 事件):
        if self._悬停块 != -1:
            self._悬停块 = -1
            self.update()
        super().leaveEvent(事件)


# -*- coding: utf-8 -*-
"""核工坊 Qt 主窗的顶行、左侧栏和图标绘制部件。

从 ``核工坊Qt.py`` 抽出的纯 UI 部件；主窗只负责组装和业务动作。
这些类通过构造参数接收主窗对象，不反向 import 主窗，避免循环依赖。
"""

import os
import sys

这里 = os.path.dirname(os.path.abspath(__file__))
if 这里 not in sys.path:
    sys.path.insert(0, 这里)

from PySide6.QtCore import QEvent, QSize, Qt  # noqa: E402
from PySide6.QtGui import QIcon, QPixmap  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QProxyStyle,
    QSizePolicy, QStyle, QToolButton, QVBoxLayout, QWidget,
)

import 主题  # noqa: E402
import 界面核心  # noqa: E402
import 核  # noqa: E402


class _控件样式(QProxyStyle):
    """只接管「复选框指示器」的代理样式（P2-24）。

    为什么需要它：QSS 里 `QCheckBox::indicator` 一旦写了 background，
    整个指示器子控件就交给样式表画 —— 而 QSS **画不出对勾**
    （没有图片资源，也不支持 CSS 的 border 拼三角形）。
    于是选中态只剩一块纯色方块，和未选中态仅靠颜色区分，
    色弱用户和小字号下基本分不出来。

    这里用 QProxyStyle 自绘：底 + 边框 + 一条真正的对勾路径，
    尺寸固定 14×14（界面控件不跟随编辑器字号，见 pixelMetric）。
    其它所有绘制原样交给基础样式，不影响别处。
    """

    #: 当前配色（由 主窗 在换主题时写入）
    配色 = {}

    def drawPrimitive(self, 元素, 选项, 画笔, 控件=None):
        if 元素 == QStyle.PE_IndicatorCheckBox:
            self._画复选框(选项, 画笔)
            return
        super().drawPrimitive(元素, 选项, 画笔, 控件)

    def pixelMetric(self, 度量, 选项=None, 控件=None):
        """复选框指示器**固定** 14×14（P2-2）。

        上一版这里声称「随字号 13→24 缩放」，其实读的是
        `选项.fontMetrics` —— 那是 QCheckBox 自己的字体，来自应用默认
        9pt，根本不跟编辑器字号走。实测 12 号与 40 号字号下
        sizeHint 都是 34x13、指示器都是 13px，两张证据截图逐像素相同。
        声称能缩放而实际不能，比不缩放更糟。

        现在的设计是明确的：**界面控件是固定字号，只有编辑区正文跟随
        字号**（和 控制台 / 版本历史 / diffView 的处理一致）。
        所以指示器就是固定 14px，不再假装缩放。
        """
        if 度量 in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight):
            return 14
        return super().pixelMetric(度量, 选项, 控件)

    def _画复选框(self, 选项, 画笔):
        from PySide6.QtCore import QPointF, Qt as _Qt
        from PySide6.QtGui import QColor, QPainterPath, QPen

        区域 = 选项.rect.adjusted(1, 1, -1, -1)
        边 = min(区域.width(), 区域.height())
        if 边 <= 0:
            return
        # 摆正成正方形（QSS 去掉之后光标区可能给一个偏宽的区域）
        区域.setWidth(边)
        状态 = 选项.state
        选中 = bool(状态 & QStyle.State_On)
        半选 = bool(状态 & QStyle.State_NoChange)
        可用 = bool(状态 & QStyle.State_Enabled)
        配色 = self.配色 or {}
        强调 = QColor(配色.get("强调", "#3574F0"))
        # 未选中态的边框不能用 边框 色（#393B40）：它和面板底只差一点点，
        # 在深色主题上看上去就是「一个黑方块」，用户分不清那是选择框
        # 还是选中的实心块。用「次要文本」这一档（深 #B2B6BE / 浅 #5F6672）
        # 才能一眼看出「这里有个空框可以勾」。
        边框 = QColor(配色.get("次要文本", "#B2B6BE"))
        底 = QColor(配色.get("编辑器", "#1E1F22"))
        # 勾线用白色，**不跟「文本」色走**：选中态的底是强调蓝(#3574F0)，
        # 深色主题的文本色 #DFE1E5 在上面 3.27:1、浅色主题的 #1F2329 更是
        # 只有 3.69:1 且是「深字压蓝底」，两套主题的勾看起来一深一浅。
        # 白勾在两套主题下都是 4.28:1，观感也统一（禁用态另算）。
        字 = QColor("#FFFFFF")
        if not 可用:
            强调 = 强调.darker(160)
            边框 = 边框.darker(130)
            字 = QColor(配色.get("禁用文本", "#6F737A"))

        画笔.save()
        画笔.setRenderHint(画笔.RenderHint.Antialiasing, True)
        画笔.setPen(QPen(强调 if 选中 or 半选 else 边框, 1.2))
        画笔.setBrush(强调 if 选中 or 半选 else 底)
        半径 = max(3.0, 边 * 0.22)
        画笔.drawRoundedRect(区域, 半径, 半径)

        if 选中 or 半选:
            路径 = QPainterPath()
            if 半选:
                # 半选：一条短横线（三态里「部分选中」的通用画法）
                左 = 区域.left() + 边 * 0.25
                右 = 区域.right() - 边 * 0.25
                中 = 区域.center().y()
                路径.moveTo(QPointF(左, 中))
                路径.lineTo(QPointF(右, 中))
            else:
                # 对勾：两段折线，比例按边长算，缩放不变形
                路径.moveTo(QPointF(区域.left() + 边 * 0.24, 区域.top() + 边 * 0.52))
                路径.lineTo(QPointF(区域.left() + 边 * 0.42, 区域.top() + 边 * 0.70))
                路径.lineTo(QPointF(区域.left() + 边 * 0.77, 区域.top() + 边 * 0.30))
            画笔.setPen(QPen(字, max(1.6, 边 * 0.14), _Qt.SolidLine, _Qt.RoundCap, _Qt.RoundJoin))
            画笔.setBrush(_Qt.NoBrush)
            画笔.drawPath(路径)
        画笔.restore()


def 安装控件样式():
    """把 _控件样式 装到当前 QApplication 上（幂等）。"""
    应用 = QApplication.instance()
    if 应用 is None:
        return None
    已有 = getattr(应用, "_核控件样式", None)
    if 已有 is not None:
        return 已有
    样式 = _控件样式(应用.style())
    应用.setStyle(样式)
    应用._核控件样式 = 样式
    return 样式


def _左键才(动作):
    """包一层鼠标按下处理：只有左键才触发动作。

    品牌字、项目名、顶栏按钮和窗口控制钮以前用裸 lambda 直接绑
    mousePressEvent —— 右键（甚至中键）也会打开菜单、运行或关闭窗口，
    与普通按钮的行为不一致。这里统一挡掉非左键。
    """
    def 处理(事件):
        if 事件.button() == Qt.LeftButton:
            动作()
    return 处理


def _按拼音排(条目们):
    """兼容旧调用：真正的拼音排序在 界面核心.按拼音排。"""
    return 界面核心.按拼音排(条目们)


class 省略标签(QLabel):
    """放不下时用省略号收尾、并且把全文放 tooltip 的 QLabel（P2-21）。

    以前状态栏两个 QLabel 都是普通 QLabel：长文本（比如
    「配置文件有 3 处不合法，已回退默认：…」）会把 sizeHint 撑到 693px，
    实际只有 489px 可用 —— Qt 直接**硬裁**，没有省略号，
    而且把右边的编码/行列挤出可视区。用户看到的是一句断在半截的话，
    也分不清右边那栏是没了还是没刷新。
    """

    def __init__(self, 文本="", 父=None):
        super().__init__(文本, 父)
        self._全文 = 文本
        # 构造时就挂上 tooltip：只调 设全文 才挂的话，用构造参数直接
        # 创建的标签在第一次 设全文 之前没有 tooltip —— 被省略号截掉
        # 的用户看不到全文，而这正是这个类存在的意义。
        self.setToolTip(self._全文)
        # 文件名/分支名里可能带 < > & 等字符，QLabel 默认 AutoText
        # 会把它们当富文本标签吃掉。这里明确按纯文本显示。
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def 设全文(self, 文本):
        self._全文 = 文本 or ""
        self.setToolTip(self._全文)
        self._重排()

    def setText(self, 文本):  # noqa: N802 - 覆盖 QLabel.setText，语义是「改全文」
        """直接 setText 也同步 `_全文`。

        以前只有 设全文 会更新 `_全文`；调用方图省事写 `标签.setText(...)`，
        显示先对了，但下一次 resizeEvent 走到 `_重排` 又用旧全文盖回去
        —— 典型症状是状态栏路径缩放一次就变空。把入口收在这里，
        以后不管谁用哪种写法都不会再踩。
        """
        self.设全文(文本)

    def resizeEvent(self, 事件):
        super().resizeEvent(事件)
        self._重排()

    def changeEvent(self, 事件):
        """字号或样式变了也要重新省略。

        以前只在 resizeEvent 里重排：用户把界面字号从 13px 调到 40px，
        标签宽度没变，旧显示文本却还是按 13px 算出来的 —— 字变大了，
        省略号还停在原来的位置，文字直接顶出标签或被硬裁。字号变化
        和 QSS 内边距变化 Qt 会发 FontChange / StyleChange，这里补一次
        重排。构造期间事件可能早于 `_全文` 初始化，先判存在性。
        """
        super().changeEvent(事件)
        if (事件.type() in (QEvent.FontChange, QEvent.StyleChange)
                and hasattr(self, "_全文")):
            self._重排()

    def _重排(self):
        # 必须按内容区算，不能按整个控件宽度：状态栏 QSS 给了
        # padding-right: 10px（状态路径左右各 10px），按 width() 省略出来的
        # 文本会多出这 10px，末尾的省略号正好被 QSS 的内边距裁掉。
        可用 = max(0, self.contentsRect().width())
        显示 = self.fontMetrics().elidedText(
            self._全文, Qt.ElideRight, 可用)
        # 用 super 直接写，避免 setText 递归
        super().setText(显示)

    def text(self):  # noqa: A003 - 与 QLabel 同名，语义就是「显示出来的文本」
        return super().text()

    def 全文(self):
        return self._全文


def 图标路径(名):
    return os.path.join(这里, "素材", 名)


#: 项目树里不显示的条目、能当文本打开的后缀都收在 界面核心：
#: Qt/Tk/快速打开共用一份，避免加一个后缀或隐藏项时漏掉一处。
_隐藏项 = 界面核心.项目隐藏项
可打开后缀 = 界面核心.可打开后缀


def _默认项目目录():
    """打包版不能用 _MEIPASS 临时目录当项目根。

    exe 双击时工作目录是 exe 所在处；若在 dist 里则上移一级，
    这样用户能看到源码与例子，而不是一堆解包临时文件。
    """
    if getattr(sys, "frozen", False):
        目录 = os.path.dirname(os.path.abspath(sys.executable))
        if os.path.basename(目录).lower() in ("dist", "release", "build"):
            父 = os.path.dirname(目录)
            if os.path.isdir(父):
                return 父
        if os.path.isdir(目录):
            return 目录
    return os.getcwd()


class 窗口钮(QLabel):
    """顶行右上角的最小化 / 最大化 / 关闭。

    尺寸与「同一条顶行里的其他控件」对齐（0.2.7 整理）：
    顶行高 44，所有控件都在垂直居中位置上。
      · 窗口钮 46x32，居中 → y = (44-32)/2 = 6
      · 搜索框高 28，居中 → y = (44-28)/2 = 8
    两者高度不同是正常的（按钮要比输入框高一点才好点），
    但**都必须居中**；以前搜索框直接由布局摆放，窗口钮用 setFixedSize，
    在 44px 的顶行里一高一低，右半边看起来是斜的。
    """

    宽 = 46
    高 = 32

    def __init__(self, 字, 提示, 关闭类=False, 父=None):
        super().__init__(字, 父)
        self.setObjectName("关闭钮" if 关闭类 else "窗口钮")
        self.setToolTip(提示)
        self.setAccessibleName(提示)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(self.宽, self.高)
        self.setCursor(Qt.PointingHandCursor)


class 带箭头下拉框(QComboBox):
    """下拉框：自带画出来的小三角箭头。

    为什么不用 QSS 的 `::down-arrow`：
      · QSS 不支持 CSS 里「用透明边框拼三角形」那套写法，写了会渲染成
        一个实心方块（实测是一个 8x8 的灰块，很难看）；
      · 用图片的话，单文件打包后 QSS 里的相对路径会失效。
    所以箭头在这里自己画，颜色跟主题走，深/浅色都能看清。
    """

    def __init__(self, 父=None):
        super().__init__(父)
        self.箭头色 = "#B2B6BE"

    def 设箭头色(self, 色):
        self.箭头色 = 色
        self.update()

    def paintEvent(self, 事件):
        super().paintEvent(事件)
        from PySide6.QtCore import QPointF, Qt as _Qt
        from PySide6.QtGui import QBrush, QColor, QPainter, QPolygonF

        绘 = QPainter(self)
        绘.setRenderHint(QPainter.Antialiasing, True)
        绘.setPen(_Qt.NoPen)
        绘.setBrush(QBrush(QColor(self.箭头色)))
        # 贴在右侧，垂直居中，尺寸固定 4x5（太小看不出，太大会挤文字）
        右 = self.width() - 12
        中 = self.height() / 2
        三角 = QPolygonF([
            QPointF(右 - 4, 中 - 2.5),
            QPointF(右 + 4, 中 - 2.5),
            QPointF(右, 中 + 3.5),
        ])
        绘.drawPolygon(三角)
        绘.end()


class 顶行(QWidget):
    """顶部单行：PyCharm 新 UI 把菜单、工具栏、搜索合并到一行。"""

    def __init__(self, 主窗):
        super().__init__(主窗)
        self.主窗 = 主窗
        self._拖点 = None
        self.setObjectName("topRow")
        self.setFixedHeight(主题.高_顶行)

        布局 = QHBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 0, 0, 0)
        布局.setSpacing(主题.间距_紧)

        标 = QLabel()
        标.setObjectName("brandMark")
        self.品牌 = 标
        标.setToolTip("核工坊")
        标.setAccessibleName("核工坊标志")
        # 用大图让 Qt 自己平滑缩放。
        # 千万不能用 核图标_32.png 这种预缩好的小图：32px 版本只有 3% 的
        # 不透明像素、16px 版本是 0% —— 细轨道线在预缩时被抹掉了，
        # 画上去几乎是空的，看起来像图标丢了。
        # 26px 是顶栏高度 44 下仍能看清原子轨道与彩色立方体的最小尺寸。
        尺寸 = 26
        self._品牌图 = 缩放品牌图(尺寸)
        if self._品牌图 is not None:
            标.setPixmap(self._品牌图)
        布局.addWidget(标)

        # 标志后面跟「核工坊」字样 —— 这是用户明确要求保留的，别改
        self.品牌字 = QLabel("核工坊")
        self.品牌字.setObjectName("品牌字")
        self.品牌字.setCursor(Qt.PointingHandCursor)
        self.品牌字.setToolTip("核工坊 v%s" % 核.版本)
        self.品牌字.setAccessibleName("核工坊主菜单")
        self.品牌字.mousePressEvent = _左键才(lambda: 主窗.弹主菜单(self.品牌字))
        布局.addWidget(self.品牌字)
        布局.addSpacing(8)

        self.菜单钮 = QLabel("☰")
        self.菜单钮.setObjectName("menuBtn")
        self.菜单钮.setCursor(Qt.PointingHandCursor)
        self.菜单钮.setToolTip("主菜单")
        self.菜单钮.setAccessibleName("主菜单")
        self.菜单钮.mousePressEvent = _左键才(lambda: 主窗.弹主菜单(self.菜单钮))
        布局.addWidget(self.菜单钮)
        布局.addSpacing(4)

        self.项目名 = 省略标签("核语言")
        self.项目名.setObjectName("projectName")
        # 项目名也走省略：目录名可能很长，裸 QLabel 会把搜索框挤到右边，
        # 窄窗口甚至挤出可视区。50px 是能放下三个汉字的底宽；宽窗口
        # 最多给到 240px（原来 120px 在 1920 宽屏上仍只显示七八个字，
        # 左边空出一大截）。窄窗口没有余量时仍会回落到 50px 并自动省略。
        self.项目名.setMinimumWidth(50)
        self.项目名.setMaximumWidth(240)
        # 宽窗口把它从最小 50px 撑到 120px，能多显示几个字；
        # 窄窗口没有余量时仍会回落到 50px 并自动省略。
        self.项目名.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.项目名.setCursor(Qt.PointingHandCursor)
        self.项目名.setAccessibleName("当前项目")
        self.项目名.mousePressEvent = _左键才(lambda: 主窗.弹出项目菜单(self.项目名))
        # 给项目名一个拉伸因子：顶行右侧已有 addStretch，若这里不抢，
        # 宽窗口多出来的空间全被空白吃掉，项目名永远只有 sizeHint 的 52px
        # （实测 1400px 窗口仍然只显示三个字）。有拉伸因子后它会长到
        # 120px 上限；窄窗口先满足固定宽度的版本钮/搜索框，不会被挤爆。
        布局.addWidget(self.项目名, 1)

        布局.addSpacing(10)
        # 版本控制：显示当前分支和改动数，点开看具体改了哪些文件。
        # 原来这里是个死的占位标签，点一下只弹一句「尚未接入 git」。
        # 分支名也可能很长（feature/xxx…），用省略标签封顶，避免把
        # 顶行搜索框挤出去；150px 在 760 宽窗口里仍能完整放下摘要，
        # 且不会把最右侧的关闭按钮挤出 760px 边界（160px 实测会多 8px）。
        self.版本钮 = 省略标签("⎇ 版本控制")
        self.版本钮.setObjectName("topBtn")
        self.版本钮.setMinimumWidth(150)
        self.版本钮.setMaximumWidth(220)
        self.版本钮.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.版本钮.setCursor(Qt.PointingHandCursor)
        self.版本钮.setToolTip("版本控制（只读：分支与改动文件）")
        self.版本钮.setAccessibleName("版本控制状态")
        self.版本钮.mousePressEvent = _左键才(lambda: 主窗.版本控制面板())
        # 窄窗口保底 150px（760px 下不会把关闭按钮挤出边界）；
        # 宽窗口最多长到 220px，完整摘要（约 195px）终于不用一直省略。
        布局.addWidget(self.版本钮, 1)

        布局.addStretch(1)

        self.运行钮 = QLabel()
        self.运行钮.setObjectName("runBtn")
        self.运行钮.setCursor(Qt.PointingHandCursor)
        self.运行钮.setToolTip("运行（F5）")
        self.运行钮.setAccessibleName("运行")
        self.运行钮.setAlignment(Qt.AlignCenter)
        # 给一个「正方形可点区域」而不是只包住 14px 的图标：
        # 以前设的是 setFixedWidth(30) 却没有高度约束，QLabel 会撑满顶行高（44），
        # 于是可点区是个 30x44 的竖条 —— 看起来像图标上下各空一大块，
        # 和右边等高的搜索框（28）视觉重心也不一致。
        self.运行钮.setFixedSize(32, 32)
        self.运行钮.mousePressEvent = _左键才(lambda: 主窗.运行())
        布局.addWidget(self.运行钮)
        布局.addSpacing(主题.间距_紧)
        self._建搜索与窗钮(布局)

    def _建搜索与窗钮(self, 布局):
        # 设置入口只在左侧竖条底部保留一个（顶行不再重复放齿轮）
        self.搜索 = QLineEdit()
        self.搜索.setObjectName("searchBox")
        self.搜索.setPlaceholderText("搜索（回车找下一处）")
        self.搜索.setAccessibleName("在当前文档中查找")
        self.搜索.setToolTip("搜索当前文档（回车找下一处）")
        self.搜索.setFixedWidth(170)
        self.搜索.returnPressed.connect(self.主窗.搜索回车)
        布局.addWidget(self.搜索)
        布局.addSpacing(主题.间距_紧)

        self.最小化 = 窗口钮("—", "最小化")
        self.最大化 = 窗口钮("□", "最大化 / 还原")
        self.关闭 = 窗口钮("✕", "关闭", 关闭类=True)
        for 钮 in (self.最小化, self.最大化, self.关闭):
            布局.addWidget(钮)
        self.最小化.mousePressEvent = _左键才(lambda: self.主窗.showMinimized())
        self.最大化.mousePressEvent = _左键才(lambda: self.切最大化())
        self.关闭.mousePressEvent = _左键才(lambda: self.主窗.退出())

    def 刷新图标(self, 主题表=None):
        """重画顶行的运行三角。品牌标记用原图，不在这里改。"""
        表 = 主题表 or {}
        运色 = 表.get("图标运行", "#4CAF6E")
        self.运行钮.setPixmap(画图标("三角", 运色, 14))

    def 切最大化(self):
        if self.主窗.isMaximized():
            self.主窗.showNormal()
        else:
            self.主窗.showMaximized()
        self.同步窗口钮()

    def 同步窗口钮(self):
        """按真实窗态回填「最大化 / 还原」那个字形。

        以前只有点这个按钮（或双击顶栏）才会改字形：用户用 Win+↑、
        拖到屏幕上沿贴边、或从任务栏还原时，窗口已经最大化了，
        按钮却还画着 □ —— 顶栏状态和窗口状态对不上。
        主窗.changeEvent 里也会调它，任何一条改窗态的路都能同步。
        """
        try:
            self.最大化.setText("❐" if self.主窗.isMaximized() else "□")
        except (AttributeError, RuntimeError):
            pass

    def 设项目名(self, 文本):
        # 每敲一个字都会走 _刷新标题；项目名几乎从不变化，
        # 每次 setText 都会触发一次标签重排，白白增加 IME 组字期间的重绘。
        # 项目名现在是 省略标签，必须比较完整文本，不能比较带 … 的显示文本。
        if self.项目名.全文() != 文本:
            self.项目名.setText(文本)
            self.项目名.setToolTip(文本)

    def mousePressEvent(self, 事件):
        if 事件.button() == Qt.LeftButton:
            self._拖点 = (
                事件.globalPosition().toPoint() - self.主窗.frameGeometry().topLeft()
            )
        super().mousePressEvent(事件)

    def mouseMoveEvent(self, 事件):
        if (
            self._拖点 is not None
            and 事件.buttons() & Qt.LeftButton
            and not self.主窗.isMaximized()
        ):
            self.主窗.move(事件.globalPosition().toPoint() - self._拖点)
        super().mouseMoveEvent(事件)

    def mouseReleaseEvent(self, 事件):
        self._拖点 = None
        super().mouseReleaseEvent(事件)

    def mouseDoubleClickEvent(self, 事件):
        if 事件.button() == Qt.LeftButton:
            self.切最大化()
        super().mouseDoubleClickEvent(事件)


def 缩放品牌图(边长):
    """把工作室标志（原子 + 彩色立方体）按目标边长平滑缩放。

    直接用最原始的大图（图标PNG，530x470），绝不用 素材/核图标_16/24/32.png
    这类预缩小图：实测 32px 版只有 3% 不透明像素、16px 版是 0%，
    细轨道线在预缩阶段就被抹平了，贴上去几乎是空白。
    """
    源 = 图标路径("核图标.png")
    if not os.path.exists(源):
        源 = 图标路径("核图标_256.png")
    if not os.path.exists(源):
        return None
    原 = QPixmap(源)
    if 原.isNull():
        return None
    return 原.scaled(
        边长, 边长, Qt.KeepAspectRatio, Qt.SmoothTransformation
    )


def _画图标_常用形状(画, 形状, 色, 点, 单位):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen, QPolygonF
    if 形状 == "文件夹":
        # 后板（带标签）
        路 = QPainterPath()
        路.moveTo(点(1.5, 4.5))
        路.lineTo(点(6.5, 4.5))
        路.lineTo(点(8.0, 6.5))
        路.lineTo(点(16.5, 6.5))
        路.lineTo(点(16.5, 14.5))
        路.lineTo(点(1.5, 14.5))
        路.closeSubpath()
        画.setPen(Qt.NoPen)
        画.setBrush(QBrush(色))
        画.drawPath(路)
        # 前板（略亮），形成文件夹的层次
        亮 = QColor(色).lighter(125)
        画.setBrush(QBrush(亮))
        画.drawRoundedRect(QRectF(点(1.5, 7.5), 点(16.5, 14.5)), 1.6 * 单位, 1.6 * 单位)

    elif 形状 == "列表":
        # 左侧三个圆点 + 右侧三条横线（结构/大纲）
        画.setPen(Qt.NoPen)
        画.setBrush(QBrush(色))
        for i, y in enumerate((4.5, 9.0, 13.5)):
            画.drawEllipse(点(3.0, y), 1.5 * 单位, 1.5 * 单位)
            宽 = 8.5 if i != 1 else 6.0  # 中间那条短一点，更像大纲
            画.drawRoundedRect(QRectF(点(6.5, y - 1.0), 点(6.5 + 宽, y + 1.0)), 0.8 * 单位, 0.8 * 单位)

    elif 形状 == "三角":
        # 实心播放三角
        画.setPen(Qt.NoPen)
        画.setBrush(QBrush(色))
        画.drawPolygon(QPolygonF([点(6.0, 4.0), 点(14.5, 9.0), 点(6.0, 14.0)]))

    elif 形状 == "文件":
        # 单页文档：右上折角 + 三条正文线。不用系统 QFileIconProvider：
        # 它在浅色主题下给的是白页，白底白图标几乎看不见；深色下又和
        # 目录的黄色系统图标不是一套。统一用主题「次要文本」色描边，
        # 两种主题都清楚，项目树里也不会每行只剩一个空方框。
        画.setPen(QPen(色, 1.3 * 单位))
        画.setBrush(Qt.NoBrush)
        路 = QPainterPath()
        路.moveTo(点(4.0, 2.5))
        路.lineTo(点(10.5, 2.5))
        路.lineTo(点(14.0, 6.0))
        路.lineTo(点(14.0, 15.5))
        路.lineTo(点(4.0, 15.5))
        路.closeSubpath()
        画.drawPath(路)
        画.drawLine(点(10.5, 2.5), 点(10.5, 6.0))
        画.drawLine(点(10.5, 6.0), 点(14.0, 6.0))
        # 正文线用更淡的色，避免 16px 下糊成一团
        淡 = QColor(色)
        淡.setAlpha(150)
        画.setPen(QPen(淡, 1.1 * 单位))
        for y in (9.0, 11.3, 13.6):
            画.drawLine(点(6.2, y), 点(11.8, y))

    elif 形状 == "终端":
        # 运行窗口（控制台面板）的开关。
        # 以前这里也用播放三角，和顶行「运行」按钮的三角撞脸，分不出哪个是
        # 执行、哪个只是开面板；改成终端窗口造型，一眼能区分。
        画.setPen(QPen(色, 1.5 * 单位))
        画.setBrush(Qt.NoBrush)
        画.drawRoundedRect(QRectF(点(2.0, 3.5), 点(16.0, 14.5)), 1.8 * 单位, 1.8 * 单位)
        画.setPen(QPen(色, 1.6 * 单位, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        路 = QPainterPath()
        路.moveTo(点(5.0, 7.2))
        路.lineTo(点(7.4, 9.0))
        路.lineTo(点(5.0, 10.8))
        画.drawPath(路)
        画.setPen(QPen(色, 1.6 * 单位, Qt.SolidLine, Qt.RoundCap))
        画.drawLine(点(9.2, 11.0), 点(13.0, 11.0))

    elif 形状 == "齿轮":
        画.setPen(QPen(色, 1.7 * 单位))
        画.setBrush(Qt.NoBrush)
        # 用「滑块」造型代替齿轮：三条带柄横线，小尺寸下更清楚
        for y, 柄 in ((5.0, 6.5), (9.0, 11.5), (13.0, 7.5)):
            画.drawLine(点(3.0, y), 点(15.0, y))
            画.setBrush(QBrush(色))
            画.drawEllipse(点(柄, y), 1.7 * 单位, 1.7 * 单位)
            画.setBrush(Qt.NoBrush)

    elif 形状 == "圆点":
        画.setPen(Qt.NoPen)
        画.setBrush(QBrush(色))
        画.drawEllipse(点(9.0, 9.0), 4.0 * 单位, 4.0 * 单位)



def _画图标_原子(画, 色, 点, 单位):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QBrush, QPen
    画.setPen(QPen(色, 1.6 * 单位))
    画.setBrush(Qt.NoBrush)
    画.save()
    画.translate(点(9.0, 9.0))
    画.drawEllipse(QPointF(0, 0), 7.0 * 单位, 3.0 * 单位)
    画.rotate(60)
    画.drawEllipse(QPointF(0, 0), 7.0 * 单位, 3.0 * 单位)
    画.restore()
    画.setPen(Qt.NoPen)
    画.setBrush(QBrush(色))
    画.drawEllipse(点(9.0, 9.0), 2.3 * 单位, 2.3 * 单位)


def 画图标(形状, 颜色, 大小=18):
    """自己画竖条图标。

    以前用 ▤ ☰ ▶ ⚙ 这类符号当图标，全是细线条，缩到 18px 后彼此分不清
    （用户反馈「功能图标太像了，没有区分度」）。这里改成实心几何形状；
    颜色由调用方传入，同一形状在不同选中状态可用不同颜色重画。
    """
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPainter

    倍 = 2  # 按 2 倍画再缩放，边缘更干净
    图 = QPixmap(大小 * 倍, 大小 * 倍)
    图.fill(Qt.transparent)
    画 = QPainter(图)
    画.setRenderHint(QPainter.Antialiasing, True)
    色 = QColor(颜色)
    S = 大小 * 倍
    单位 = S / 18.0

    def 点(x, y):
        return QPointF(x * 单位, y * 单位)

    if 形状 == "原子":
        _画图标_原子(画, 色, 点, 单位)
    else:
        _画图标_常用形状(画, 形状, 色, 点, 单位)

    画.end()
    # 2 倍位图 + devicePixelRatio：100% 屏上 Qt 平滑缩到 16/18，
    # 150%/200% 屏上直接用 2 倍像素，不再把 16px 位图放大糊掉。
    图.setDevicePixelRatio(倍)
    return 图


class 栏钮(QToolButton):
    """左竖条上的图标按钮。

    为什么不是 QLabel：QLabel 根本没有「按下/选中」这两个状态，
    主题里那条 `#railBtn:checked` 永远匹配不到 —— 项目栏 / 对照表 /
    运行窗 三个开关看不出当前是开还是关（用户只能点一下再观察界面变化）。
    QToolButton 自带 hover / pressed / checked，QSS 那几条规则才真正生效；
    图标仍由 画图标() 生成，随主题重画。
    """

    def __init__(self, 提示, 父=None):
        super().__init__(父)
        self.setObjectName("railBtn")
        self.setFixedSize(32, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(提示)
        self.setAccessibleName(提示)
        self.setAutoRaise(True)
        self.setIconSize(QSize(18, 18))


class 左竖条(QWidget):
    """左侧竖排图标栏（PyCharm 的工具窗口按钮）。"""

    def __init__(self, 主窗):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.setObjectName("leftRail")
        self.setFixedWidth(44)

        布局 = QVBoxLayout(self)
        # 左右边距必须按「竖条宽 - 按钮宽」对半分：
        # 以前用的是 主题.内边距(12)，而竖条固定 44、按钮固定 32 ——
        # 12+32+12=56 > 44，布局挤不下就保住左边距、把右边距吃掉，
        # 图标于是贴着竖条右边线、左侧空 12px，整列看着是歪的。
        横边 = max(0, (44 - 32) // 2)
        布局.setContentsMargins(横边, 主题.内边距, 横边, 主题.内边距)
        布局.setSpacing(主题.间距)

        # 每个按钮用不同「形状 + 颜色」，避免全是线条符号看不出区别。
        # 颜色不写死，改成主题表里的键，主题一换整体重画。
        self.钮们 = {}
        self._图标表 = [
            ("项目", "文件夹", "图标项目", "项目栏（Ctrl+1）", lambda: 主窗.切换项目栏()),
            ("结构", "列表", "图标结构", "语法对照表（Ctrl+2）", lambda: 主窗.切换对照表()),
            ("运行", "终端", "图标运行", "运行窗口（Ctrl+3）", lambda: 主窗.切换运行窗()),
        ]
        for 键, 形状, 色键, 提示, 命令 in self._图标表:
            钮 = 栏钮(提示, self)
            钮.setCheckable(True)
            钮.clicked.connect(lambda _=False, c=命令: c())
            钮.toggled.connect(lambda _=False, k=键: self._刷新一键图标(k))
            布局.addWidget(钮)
            self.钮们[键] = 钮
        self._形状表 = {键: 形状 for 键, 形状, _, _, _ in self._图标表}
        self._形状表["设置"] = "齿轮"
        self._当前主题表 = {}

        布局.addStretch(1)

        # 设置放最底下，和 PyCharm 一致；顶行不再重复放齿轮
        设 = 栏钮("设置（Ctrl+,）", self)
        设.clicked.connect(lambda: 主窗.打开设置())
        布局.addWidget(设)
        self.钮们["设置"] = 设

        self.状态点 = QLabel()
        self.状态点.setObjectName("railBtn")
        self.状态点.setAlignment(Qt.AlignCenter)
        self.状态点.setFixedSize(32, 32)
        self.状态点.setToolTip("运行状态")
        self.状态点.setAccessibleName("运行状态")
        布局.addWidget(self.状态点)
        #: 当前运行状态：空闲 / 运行
        self._状态 = "空闲"

        self.刷新图标()
        self.设状态点("空闲")

    def 设状态点(self, 状态):
        """切换竖条底部状态点的颜色。

        这个点是 画图标("圆点") 生成的 **QPixmap**，不是文字 ——
        以前用 setStyleSheet("color: …") 改它，QSS 的 color 对 pixmap
        毫无作用，所以「运行中」那个点永远是绿的，视觉反馈等于不存在。
        要改就得按新颜色重画一张。
        """
        self._状态 = 状态
        表 = getattr(self.主窗, "主题", {}) or {}
        if 状态 == "运行":
            色 = 表.get("强调", "#3574F0")
            self.状态点.setToolTip("正在运行")
        else:
            色 = 表.get("图标状态点", "#6AAB73")
            self.状态点.setToolTip("运行状态：空闲")
        self.状态点.setPixmap(画图标("圆点", 色))

    def _图标颜色(self, 键, 主题表):
        """按钮图标当前该用什么颜色：选中态用正文亮色，未选中用次要文本色。

        选中态不能直接用「强调」蓝：深色主题里 #3574F0 压在选中底色
        #393B40 上只有 2.62:1，低于图标 3:1 的可见性门槛。正文色
        # 在深浅两套主题的选中底色上都足够亮；强调色由左侧 2px 竖条承担。
        """
        钮 = self.钮们.get(键)
        if 钮 is not None and 钮.isCheckable() and 钮.isChecked():
            return 主题表.get("文本", 主题表.get("强调", "#DFE1E5"))
        return 主题表.get("活动栏图标", 主题表.get("次要文本", "#6F737A"))

    def _刷新一键图标(self, 键, 主题表=None):
        形状 = self._形状表.get(键)
        钮 = self.钮们.get(键)
        if not 形状 or 钮 is None:
            return
        表 = 主题表 or self._当前主题表 or getattr(self.主窗, "主题", {}) or {}
        钮.setIcon(QIcon(画图标(形状, self._图标颜色(键, 表))))

    def 刷新图标(self, 主题表=None):
        """按当前主题重画竖条图标。

        **图标用单色**（PyCharm New UI 的做法）：
        以前三个按钮各用一种彩色（蓝/紫/绿），活动栏看起来像玩具，
        而且彩色和编辑器里的语法高亮抢注意力。PyCharm 的活动栏图标
        是单色的 —— 未选中是次要文本色，选中换成正文亮色，彩色只留给语法高亮。

        图标是 QPixmap，QSS 的 `color` 不会重新着色它（见 主题.py 的
        #railBtn 说明）。所以选中/取消选中时要按当前状态重新画图标；
        按钮的 toggled 信号和换主题都会走到这里。
        """
        表 = 主题表 or getattr(self.主窗, "主题", {}) or {}
        self._当前主题表 = 表
        for 键 in self._形状表:
            self._刷新一键图标(键, 表)
        # 状态点的颜色由运行状态决定，不能在这里无条件重置成空闲色
        self.设状态点(getattr(self, "_状态", "空闲"))

    def 设栏开(self, 键, 开):
        """回填某个开关按钮的「按下」状态（项目栏 / 对照表 / 运行窗）。

        真实状态在 主窗._项目可见 等字段里；按钮只是它的显示。
        无论从菜单、快捷键、设置窗口还是点按钮本身改的状态，都要走这里，
        否则 QSS 的 :checked 底色和图标颜色会和实际面板开合对不上。
        """
        钮 = self.钮们.get(键)
        if 钮 is not None and 钮.isCheckable():
            钮.setChecked(bool(开))
            self._刷新一键图标(键)



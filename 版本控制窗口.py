# -*- coding: utf-8 -*-
"""版本控制面板（Qt 版，**只读**）。

只展示「当前分支 / 有哪些文件改过 / 与上游差几个提交」，
双击一行把那个文件在编辑器里打开。

**刻意不做提交、暂存、推送** —— 原因写在 版本控制.py 的模块注释里：
推送有硬约定，界面上的按钮会变成绕过约定的快捷路径。
这里给一句提示，让想提交的人知道该去哪儿做。
"""

import os
import threading
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter,
    QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

import 后台任务
import 主题
import 界面核心
import 版本控制
from 异常边界 import 可恢复异常


def 等宽字体():
    """挑一个系统上真实存在的等宽字体。

    diff 必须等宽，否则 `-` / `+` 开头的行对不齐。
    先问 QFontDatabase 要一个可用的族名，都没有就退回 QFont 的等宽风格 ——
    不能凭名字猜：名字不存在时 Qt 会静默替换成默认字体，
    等宽对齐就悄悄失效了（看不出报错，只是看着歪）。

    **候选表统一从 主题 取**（0.2.7 修）：以前这里自己抄了一份，
    比 主题.等宽候选 少了 JetBrains Mono、多了 DejaVu Sans Mono。
    于是同一台机器上编辑器用 Cascadia、diff 用 DejaVu —— 两边行高不一致，
    diff 里 `+`/`-` 行与上下文的间距也对不齐，看着就是「没对齐」。
    现在两者共用一份：编辑器挑到哪个，diff 就用哪个。
    字号则**固定 13px**（输出视图的统一口径，见 等宽字体对象）。
    """
    from PySide6.QtGui import QFontDatabase

    候选 = 主题.等宽候选
    已装 = set(QFontDatabase.families())
    for 名 in 候选:
        if 名 in 已装:
            return 名
    return 候选[-1]


def 等宽字体对象(主窗=None):
    """等宽 QFont（给 diff 预览用）。

    **字号固定 13px，不跟编辑器字号走**：diff 是只读输出视图，
    主题里 `#diffView { font-size: 13px }` 已经把它钉死了（P2-24）——
    编辑器拉到 40px 时，面板里的占位文字不该跟着变成一屏三个字。
    这里以前按 主窗.字号 建 QFont，QSS 又会把它盖掉：
    代码写着「跟字号走」、屏幕上却是固定 13px，注释与行为对不上，
    重套样式时还白设一次。统一成像素字号，和 QSS 说同一件事。
    """
    字体 = QFont(等宽字体())
    字体.setPixelSize(13)
    字体.setStyleHint(QFont.Monospace)
    return 字体



class 版本控制窗口(QDialog):
    def __init__(self, 主窗: 界面核心.版本控制窗口宿主, 目录):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.目录 = 目录
        self.setWindowTitle("版本控制")
        self.setModal(False)
        self.resize(620, 460)
        self.setStyleSheet(主窗.styleSheet())
        # 主窗换主题时由 核工坊Qt.主窗._同步对话框样式 重新套一遍
        self.跟主题 = True
        self._建界面()
        # 首次读取也走后台：git status / rev-list 在大仓库、网络盘上会
        # 串行跑好几条子进程，不能为了“打开就有内容”卡住 GUI。
        # 面板先显示“正在读取”，结果回来后自动填表。
        self._状态代 = 0
        self._状态中 = False
        self._状态取消 = threading.Event()
        self._状态池 = 后台任务.后台池(self)
        self._差异代 = 0
        self._差异中 = False
        # 当前真正在飞的 diff 属于哪一代：旧结果回来时只清自己那一代，
        # 避免把后来那次 diff 的“正在读取”状态误关掉。
        self._差异飞行代 = None
        self._差异取消 = threading.Event()
        self._差异池 = 后台任务.后台池(self)
        self._建成 = True
        self.刷新()

    def _建界面(self):
        布局 = QVBoxLayout(self)
        布局.setContentsMargins(主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        布局.setSpacing(主题.间距)

        标 = QLabel("版本控制")
        标.setObjectName("pageTitle")
        布局.addWidget(标)

        self.概要 = QLabel("")
        self.概要.setObjectName("hintText")
        self.概要.setAccessibleName("版本控制概要")
        # 分支名可能很长，且可能带 < & 等字符；换行 + 纯文本避免被裁掉
        # 或误当成富文本。
        self.概要.setWordWrap(True)
        self.概要.setTextFormat(Qt.PlainText)
        布局.addWidget(self.概要)

        self.树 = QTreeWidget()
        self.树.setColumnCount(2)
        self.树.setHeaderLabels(["状态", "文件"])
        self.树.setRootIsDecorated(False)
        self.树.setAlternatingRowColors(False)
        self.树.setColumnWidth(0, 90)
        self.树.setAccessibleName("改动文件列表")
        self.树.setToolTip("单击看差异，双击或回车在编辑器中打开")
        self.树.itemActivated.connect(self._双击)
        # 选中即预览：单击一行就把它摆到下面的 diff 区里看。
        # 双击留给「在编辑器里打开」—— 两件事分开，不会互相抢。
        self.树.currentItemChanged.connect(self._选中变化)

        # —— diff 预览 ——
        #
        # 以前面板只列「哪些文件改了」，想知道改了什么只能去命令行。
        # 现在点一行就能看只读 diff。**仍然只读**：没有暂存、提交、推送的
        # 任何入口（原因见 版本控制.py 的模块说明 —— 推送有硬约定）。
        self.差异 = QPlainTextEdit()
        self.差异.setObjectName("diffView")
        self.差异.setReadOnly(True)
        self.差异.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.差异.setFont(等宽字体对象(self.主窗))
        self.差异.setPlaceholderText("选中上面的文件，这里显示它的差异")
        self.差异.setAccessibleName("差异预览")
        self.差异.setToolTip("只读差异视图")

        分栏 = QSplitter(Qt.Vertical)
        分栏.addWidget(self.树)
        分栏.addWidget(self.差异)
        分栏.setSizes([160, 300])
        # 只有一两个改动文件时，文件树那 160px 会空出一小块，
        # 而 diff 反而被挤窄。把额外高度全部给 diff：树拿到初始
        # 160px（约 6~7 行）后不再随窗口长高，需要看更多文件时拖分栏
        # 或滚动即可。窗口变小时两边仍有各自的最小高度。
        分栏.setStretchFactor(0, 0)
        分栏.setStretchFactor(1, 1)
        分栏.setChildrenCollapsible(False)
        # **文件树要有最小高度**（深度审查 D1 发现的问题）：
        # 原来没设，窗口小的时候 diff 面板把文件列表挤到只剩 5 行半，
        # 第 6 个文件被裁一半 —— 用户看不到完整的改动清单。
        # 150px ≈ 6~7 行，够看清列表；再挤就该滚动而不是被裁。
        self.树.setMinimumHeight(150)
        self.差异.setMinimumHeight(120)
        布局.addWidget(分栏, 1)
        self._分栏 = 分栏


        self.空提示 = QLabel("")
        self.空提示.setObjectName("hintText")
        self.空提示.setWordWrap(True)
        self.空提示.setTextFormat(Qt.PlainText)
        布局.addWidget(self.空提示)

        行 = QHBoxLayout()
        行.addStretch(1)
        for 文本, 槽, 主钮 in (
            ("刷新", self.刷新, False),
            ("打开所在目录", self._打开目录, False),
            ("关闭", self.close, True),
        ):
            钮 = QPushButton(文本)
            # 不设 autoDefault：否则 Qt 会把默认按钮转给其中一个，
            # 回车键就去执行它，而不是用户以为的动作。
            钮.setAutoDefault(False)
            if 主钮:
                钮.setProperty("primary", "true")
            钮.clicked.connect(槽)
            if 文本 == "刷新":
                self.刷新按钮 = 钮
            行.addWidget(钮)
        布局.addLayout(行)

    # —— 刷新 ——

    def 刷新(self, 同步=None):
        """重新读一次仓库状态。

        **默认走后台线程**。以前这里直接同步调 版本控制.状态()，会串行跑
        4 个 git 子进程（每个超时 6 秒）；大仓库、网络盘、或杀毒软件逐个
        文件扫描时，点一下刷新整个界面就白屏几秒。现在面板自己持有一个
        `后台池`（最大线程数 1），连续点刷新只会排队，不会堆出并发子进程；
        代际号保证旧结果不会覆盖新结果。

        `同步` 参数只保留给测试/截图脚本：传 True 时当场读、当场填，
        调用方拿到的一定是完成态。正常构造和点「刷新」都是异步，打开面板
        先显示“正在读取”，结果回来后自动填表。
        """
        if 同步 is None:
            同步 = False
        self._状态代 += 1
        代 = self._状态代
        self._状态取消.set()
        self._状态取消 = threading.Event()
        self._状态中 = True
        if hasattr(self, "刷新按钮"):
            self.刷新按钮.setEnabled(False)
            self.刷新按钮.setText("正在读取…")
            self.刷新按钮.setToolTip("正在读 git 状态；完成后会恢复")
        self.树.clear()
        self.概要.setText("正在读取版本控制状态…")
        self.空提示.setText("")
        # 刷新会清空文件列表，若上一次选中行的 0ms 延时任务还没跑，
        # 它会把旧文件的 diff 在空列表右边重新画出来 —— 看起来像刷新
        # 没生效、或者新状态里还有那个改动。把待看目标一起清掉。
        self._待看 = None
        # 刷新后不会再展示旧 diff：代际号必须往前走，并取消在飞任务；
        # 否则旧结果回来时代际仍然匹配，会把刚清空的 diff 又填回去。
        # 同时把“差异中”放下，否则等待方会一直以为还在读。
        self._差异代 += 1
        self._差异取消.set()
        self._差异取消 = threading.Event()
        self._差异中 = False
        self._差异飞行代 = None
        # 用 self.差异（控件本体）。这里以前写的是 getattr(self, "_差异", None)：
        # 全文件根本没有 `_差异` 这个属性，于是永远拿到 None、永远不清空 ——
        # 刷新之后下面那个差异框还留着上一次选中文件的旧差异，
        # 看着像是「这个文件的 diff 就是这样」，其实是过期内容（P2-26）。
        差异 = getattr(self, "差异", None)
        if 差异 is not None:
            差异.clear()
            # clear() 只清文字，**不清上一次的 extraSelections** ——
            # 上色是按行号挂的，刷新后同一批行号会带着旧底色。
            差异.setExtraSelections([])
        if 同步:
            self._状态回来了(版本控制.状态(self.目录), self.目录, 代)
            return
        目录 = self.目录
        取消 = self._状态取消
        self._状态池.跑(
            lambda: 版本控制.状态(目录),
            lambda 状态: self._状态回来了(状态, 目录, 代),
            lambda 错: self._状态失败(错, 代),
            取消,
        )

    def _状态回来了(self, 状态, 目录, 代=None):
        """后台查询结果回来了（主线程执行）。"""
        if 代 is not None and 代 != getattr(self, "_状态代", 0):
            return  # 连续点刷新时，旧结果不能覆盖新结果
        if 目录 != self.目录:
            return  # 期间换了目录，这次结果过期
        self._状态中 = False
        try:
            self._填状态(状态)
        except RuntimeError:
            pass  # 面板已经关掉了
        finally:
            self._恢复刷新按钮()

    def _恢复刷新按钮(self):
        if not hasattr(self, "刷新按钮"):
            return
        self.刷新按钮.setEnabled(True)
        self.刷新按钮.setText("刷新")
        self.刷新按钮.setToolTip("重新读取当前仓库的版本控制状态")

    def _状态失败(self, 说明, 代):
        if 代 != getattr(self, "_状态代", 0):
            return
        self._状态中 = False
        self._恢复刷新按钮()
        try:
            self._填状态({
                "可用": False,
                "原因": "读取失败：%s" % (说明 or "未知错误"),
                "分支": "", "改动": [], "领先": 0, "落后": 0,
                "有上游": False, "改动读失败": False,
            })
        except RuntimeError:
            pass

    def 等待刷新(self, 超时=10.0):
        """测试/截图脚本用：等当前状态查询回填。"""
        截止 = time.time() + max(0.0, 超时)
        while self._状态中 and time.time() < 截止:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()
            time.sleep(0.005)
        return not self._状态中

    def _填状态(self, 状态):
        self.状态 = 状态
        self.树.clear()
        if not 状态["可用"]:
            原因 = 状态.get("原因") or "不可用"
            self.概要.setText("未启用：%s" % 原因)
            self.空提示.setText(
                "版本控制面板需要 git。\n"
                "没装 git、或者当前项目目录不在 git 仓库里时，这里会一直是空的。\n"
                "代码编辑、运行、保存都不受这个面板影响。"
            )
            return

        分支 = 状态["分支"]
        改 = 状态["改动"]
        if 状态.get("改动读失败"):
            # 不能把「git status 没跑成」显示成「工作区干净」：
            # 空列表和真·零改动在面板上长得一模一样，用户会以为
            # 可以放心去提交。明确说这一栏没读到。
            self.概要.setText("分支 %s　·　改动列表读取失败" % 分支)
            self.空提示.setText(
                "读不到改动列表：%s\n\n"
                "分支信息是读到了，但 git status 没跑成功（超时、被占用、"
                "权限不足都可能）。点「刷新」重试；代码编辑和保存不受影响。"
                % (状态.get("原因") or "未知原因")
            )
            return
        尾 = []
        if 状态["有上游"]:
            if 状态["领先"]:
                尾.append("领先上游 %d 个提交" % 状态["领先"])
            if 状态["落后"]:
                尾.append("落后上游 %d 个提交" % 状态["落后"])
            if not 尾:
                尾.append("与上游一致")
        else:
            尾.append("没有配置上游")
        self.概要.setText(
            "分支 %s　·　%d 个文件有改动　·　%s" % (分支, len(改), "，".join(尾))
        )

        for 码位, 路径 in 改:
            说明, _色 = 版本控制.说明状态(码位)
            项 = QTreeWidgetItem([说明, 路径])
            项.setData(0, Qt.UserRole, 路径)
            项.setToolTip(1, os.path.join(self.目录, 路径))
            self.树.addTopLevelItem(项)

        if 改:
            self.空提示.setText(
                "单击一行看差异，双击或回车在编辑器里打开。"
                "本面板只做展示 —— 提交与推送请在命令行或 git 客户端里进行"
                "（推送前需要确认）。"
            )
        else:
            self.空提示.setText("工作区干净，没有未提交的改动。")

    # —— diff 预览 ——

    def _选中变化(self, 现在, _以前):
        """选中某一行 → 把它的差异摆到下面。

        读 diff 会跑一条 git 子进程（小文件实测十几毫秒，大文件能到几百
        毫秒），现在交给 `_差异池` 在后台读，结果回主线程填。这里仍用
        0 延时单发做防抖：用户连按方向键换选时，中间那些选区不会各触发
        一次 git 调用，只有停下来之后那一次真正执行；代际号保证旧结果
        不会回填到后来选中的文件。
        """
        self._待看 = 现在.data(0, Qt.UserRole) if 现在 is not None else None
        self._差异代 += 1
        self._差异取消.set()
        self._差异取消 = threading.Event()
        if 现在 is None:
            self._差异中 = False
            self._差异飞行代 = None
            self.差异.clear()
            # clear() 只清文字，不清 extraSelections；上一次 diff 的红绿
            # 底色是按块挂的，不清掉会留在这片空白上，看着像还有改动。
            self.差异.setExtraSelections([])
            return
        # 复用同一个定时器。
        # 以前每次换选都新建一个 QTimer(self)，把旧的 stop() 掉就不再管 ——
        # stop 只停计时、不销毁对象，而它的父窗口一直活着，于是方向键
        # 上下翻 N 次就积 N 个 QTimer（实测换选 5 次漏 5 个）。
        任务 = getattr(self, "_看延时", None)
        if 任务 is None:
            任务 = QTimer(self)
            任务.setSingleShot(True)
            任务.timeout.connect(self._显示差异)
            self._看延时 = 任务
        任务.start(0)

    def _显示差异(self):
        # 先把上一次的染色清掉：下面有两条「不产生文本」的早退分支
        # （没有可显示的差异 / 文本为空），它们不会走到 _上色，
        # 不在这里清的话，旧 diff 的红绿底色会挂在新提示文字上。
        self.差异.setExtraSelections([])
        相对 = getattr(self, "_待看", None)
        if not 相对:
            self._差异中 = False
            self._差异飞行代 = None
            self.差异.clear()
            return
        代 = self._差异代
        取消 = self._差异取消
        self._差异中 = True
        self._差异飞行代 = 代
        self.差异.setPlainText("正在读取差异…")
        目录 = self.目录
        self._差异池.跑(
            lambda: 版本控制.取差异(目录, 相对),
            lambda 结果: self._差异回来了(结果, 代),
            lambda 错: self._差异失败(错, 代),
            取消,
        )

    def _差异回来了(self, 结果, 代):
        if 代 != getattr(self, "_差异代", 0):
            # 只有“这一代确实是最后一个飞行的任务”时才清状态；
            # 如果后来者已经接手，别把它的“正在读取”关掉。
            if getattr(self, "_差异飞行代", None) == 代:
                self._差异中 = False
                self._差异飞行代 = None
            return
        self._差异中 = False
        self._差异飞行代 = None
        文本, 说明 = 结果
        if not 文本:
            self.差异.setPlainText(说明 or "没有可显示的差异")
            return
        if 说明:
            # 说明是给用户看的一句话（「内容过长，已截断」之类），
            # 不该带「核核」这个源码注释前缀 —— 这里是 diff 预览，
            # 不是 .xht 源文件，前缀只会让提示读起来莫名其妙。
            self.差异.setPlainText("%s\n%s" % (说明, 文本))
        else:
            self.差异.setPlainText(文本)
        self._上色()
        # 回到顶部：大 diff 打开时停在文末会让人以为「什么都没变」
        游 = self.差异.textCursor()
        游.movePosition(QTextCursor.Start)
        self.差异.setTextCursor(游)

    def _差异失败(self, 说明, 代):
        if 代 != getattr(self, "_差异代", 0):
            if getattr(self, "_差异飞行代", None) == 代:
                self._差异中 = False
                self._差异飞行代 = None
            return
        self._差异中 = False
        self._差异飞行代 = None
        self.差异.setPlainText("读取差异失败：%s" % (说明 or "未知错误"))

    def 等待差异(self, 超时=10.0):
        """测试/截图脚本用：等当前选中的 diff 读取完成。"""
        截止 = time.time() + max(0.0, 超时)
        while self._差异中 and time.time() < 截止:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()
            time.sleep(0.005)
        return not self._差异中

    def 重套样式(self):
        """主窗换主题时被调用：除了换样式表，还要按新色表重新给 diff 上色。

        为什么必须重染：diff 的增/删底色是 extraSelections 里的行底色，
        不是 QSS —— 换主题时 QSS 会自动跟着换，但已经算好的 ExtraSelection
        颜色不会，于是浅色主题下 diff 还是深色主题的淡绿淡红。

        顺带把等宽字体重设一次：字体族要按当前机器上真实存在的那一个挑，
        **字号固定 13px**（和主题里 #diffView 的规则一致，不跟编辑器字号走，
        理由见 等宽字体对象 的说明）。
        """
        self.setStyleSheet(self.主窗.styleSheet())
        try:
            self.差异.setFont(等宽字体对象(self.主窗))
        except (AttributeError, RuntimeError):
            pass
        self._上色()

    def _上色(self):
        """按行首符号给 diff 上色：+ 绿、- 红、@@ 蓝、其余不动。

        色值一律从主题表取（换主题要跟着换），不写死 ——
        否则切到浅色主题后，深色主题的淡绿底会把浅色界面糊成一片。

        **底色必须铺满整行**（0.2.9 修）：以前逐块 mergeCharFormat，
        底色只盖住「这一行有字的那些字符」，行尾到右边缘那一截仍是
        编辑器底色 —— 深色主题下绿/红行看起来像一截截短横条，
        和 PyCharm 里整行铺满的 diff 观感差得很远。
        改走 extraSelections + FullWidthSelection：格式按块挂上去，
        绘制时自动延伸到视口右缘（编辑器的当前行高亮用的是同一招）。
        走 extraSelections 还顺带解决了另一件事：它不写进文档的
        字符格式，所以「清空重填」不会留下上一次的染色。
        """
        表 = getattr(self.主窗, "主题", {}) or {}
        增底 = 表.get("diff增底")
        删底 = 表.get("diff删底")
        增字 = 表.get("diff增字")
        删字 = 表.get("diff删字")
        头字 = 表.get("diff头字")
        文档 = self.差异.document()
        块 = 文档.firstBlock()
        选择 = []
        在头 = True
        while 块.isValid():
            文本 = 块.text()
            底 = 字 = None
            # 文件头只可能出现在第一个 hunk 之前；进入 hunk 以后，
            # `+++ foo` 可能是「新增的一行内容以 `++ ` 开头」，`--- foo`
            # 同理。只看前缀带空格仍会误染，改为进 hunk 后一律按增删行处理。
            if 文本.startswith("@@"):
                # hunk 头：用强调色，不给底色（它不是增删内容）
                字 = 头字
                在头 = False
            elif 在头 and (
                文本.startswith("+++ ") or 文本.startswith("--- ")
            ):
                # 文件头（第一个 @@ 之前）：同样只给强调色
                字 = 头字
            elif 文本.startswith("+"):
                底, 字 = 增底, 增字
            elif 文本.startswith("-"):
                底, 字 = 删底, 删字
            if 字 or 底:
                格式 = QTextCharFormat()
                if 字:
                    格式.setForeground(QColor(字))
                if 底:
                    格式.setBackground(QColor(底))
                格式.setProperty(QTextFormat.FullWidthSelection, True)
                选 = QTextEdit.ExtraSelection()
                游 = QTextCursor(块)
                游.clearSelection()      # 光标停在块首，配合 FullWidthSelection 铺满整行
                选.cursor = 游
                选.format = 格式
                选择.append(选)
            块 = 块.next()
        self.差异.setExtraSelections(选择)

    # —— 操作 ——

    def _双击(self, 项, _列):
        相对 = 项.data(0, Qt.UserRole)
        if not 相对:
            return
        全 = os.path.join(self.目录, 相对)
        if os.path.isdir(全):
            self.主窗.状态("这是文件夹：%s" % 相对)
            return
        if not os.path.isfile(全):
            self.主窗.状态("文件不在了：%s" % 相对)
            return
        self.主窗.打开(全)

    def _打开目录(self):
        if not os.path.isdir(self.目录):
            self.主窗.状态("目录不存在")
            return
        try:
            os.startfile(self.目录)
        except 可恢复异常 as e:  # noqa: BLE001
            self.主窗.状态("打不开目录：%s" % e)

    def _停后台(self):
        self._状态代 += 1
        self._差异代 += 1
        self._状态取消.set()
        self._差异取消.set()
        延时 = getattr(self, "_看延时", None)
        if 延时 is not None:
            延时.stop()
        self._差异中 = False
        self._差异飞行代 = None

    def closeEvent(self, 事件):
        self._停后台()
        self._关闭中 = True
        try:
            super().closeEvent(事件)
        finally:
            self._关闭中 = False

    def reject(self):
        """Esc / 关闭按钮都会走这里。

        QDialog 默认 reject() 只把窗口隐藏，不触发 closeEvent；以前按 Esc
        既不取消在途的 git 查询，也不回收窗口（主窗还按 WA_DeleteOnClose
        等它自删）。这里补上和 closeEvent 相同的收尾。
        """
        self._停后台()
        super().reject()
        if not getattr(self, "_关闭中", False):
            self.deleteLater()

# -*- coding: utf-8 -*-
"""工坊界面层构建助手：主窗、项目树、编辑区、对照表、运行窗与状态栏的搭建。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QSizePolicy, QSplitter, QTabBar, QTreeWidget,
    QVBoxLayout, QWidget,
)

import 主题
import 配置
import 大纲
from 工坊Qt部件 import (
    _按拼音排, 图标路径, 画图标, 缩放品牌图, 省略标签, 顶行, 左竖条,
)


class 界面助手:
    """工坊界面层构建助手：主窗、项目树、编辑区、对照表、运行窗与状态栏的搭建。"""

    def _提示坏配置(self, 坏字段):
        """把「哪些设置因为值不合法被重置了」告诉用户（P1-7）。"""
        明细 = "、".join("「%s」%s" % (名, 因) for 名, 因 in 坏字段[:4])
        if len(坏字段) > 4:
            明细 += " 等 %d 项" % len(坏字段)
        self.状态("配置文件有 %d 处不合法，已回退默认：%s" % (len(坏字段), 明细))
        try:
            self.状态左.setToolTip(
                "配置里有这些字段不合法，已按默认值启动（文件：%s）：\n%s"
                % (配置.配置路径(), "\n".join("· %s：%s" % (名, 因) for 名, 因 in 坏字段))
            )
        except (AttributeError, RuntimeError):
            pass


    def _解析窗口尺寸(self, 尺寸):
        if not isinstance(尺寸, str) or "x" not in 尺寸:
            return None, None
        try:
            部分 = 尺寸.split("x")
            return int(部分[0]), int(部分[1])
        except (ValueError, IndexError):
            return None, None

    def _夹窗口尺寸(self, 宽, 高, 屏):
        if 宽 is None or 宽 < 900 or 高 < 600:
            宽, 高 = 1400, 880
        if 屏 is None:
            return 宽, 高
        宽 = max(min(宽, 屏.width() - 60), 900)
        高 = max(min(高, 屏.height() - 60), 620)
        return min(宽, 屏.width()), min(高, 屏.height())

    def _还原窗口位置(self, 位置, 应用):
        if not isinstance(位置, str) or "," not in 位置:
            return
        try:
            x, y = (int(v) for v in 位置.split(","))
        except (ValueError, IndexError):
            return
        if 应用 is None:
            return
        for 屏 in 应用.screens():
            if 屏.availableGeometry().contains(x + 50, y + 30):
                self.move(x, y)
                return

    def _还原窗口尺寸(self):
        """按上次保存的尺寸和位置还原；越界或异常就回默认值。"""
        尺寸 = self.配置.get("窗口尺寸", "")
        宽, 高 = self._解析窗口尺寸(尺寸)
        应用 = QApplication.instance()
        屏 = 应用.primaryScreen().availableGeometry() if 应用 else None
        宽, 高 = self._夹窗口尺寸(宽, 高, 屏)
        self.resize(宽, 高)
        self._还原窗口位置(self.配置.get("窗口位置", ""), 应用)



    def _建界面(self):
        外框 = QWidget()
        外框.setObjectName("rootFrame")
        # 存下来：最大化时要摘掉圆角，否则屏幕四角露出桌面
        self.外框 = 外框
        外层 = QVBoxLayout(外框)
        外层.setContentsMargins(0, 0, 0, 0)
        外层.setSpacing(0)

        self.顶行 = 顶行(self)
        外层.addWidget(self.顶行)

        主体行 = QWidget()
        主体布局 = QHBoxLayout(主体行)
        主体布局.setContentsMargins(0, 0, 0, 0)
        主体布局.setSpacing(0)

        self.竖条 = 左竖条(self)
        主体布局.addWidget(self.竖条)

        self.分栏 = QSplitter(Qt.Vertical)
        self.分栏.setChildrenCollapsible(False)
        self.横栏 = QSplitter(Qt.Horizontal)
        self.横栏.setChildrenCollapsible(False)

        self.项目框 = self._建项目树()
        self.编辑框 = self._建编辑区()
        self.对照框 = self._建对照表()
        self.横栏.addWidget(self.项目框)
        self.横栏.addWidget(self.编辑框)
        self.横栏.addWidget(self.对照框)
        self.横栏.setSizes([250, 900, 280])
        self.横栏.setStretchFactor(1, 1)

        self.分栏.addWidget(self.横栏)
        self.运行框 = self._建运行窗()
        self.分栏.addWidget(self.运行框)
        self.分栏.setSizes([640, 200])
        # 编辑器 : 控制台 ≈ 3 : 1。只给编辑器设拉伸因子时，窗口变矮
        # 会先把编辑器压到最小、控制台仍保持 200px（1000×480 实测
        # 编辑器只剩 204px）。两边都设因子，控制台会按比例一起收缩，
        # 到它自己的 120px 下限为止。
        self.分栏.setStretchFactor(0, 3)
        self.分栏.setStretchFactor(1, 1)

        主体布局.addWidget(self.分栏, 1)
        外层.addWidget(主体行, 1)
        外层.addWidget(self._建状态栏())
        self.setCentralWidget(外框)
        # 无边框窗口默认没法用鼠标拖边缘改大小 —— 用户会觉得"窗口不能缩放"。
        # 打开鼠标跟踪，由 event() 在边缘交给系统原生缩放。
        self.setMouseTracking(True)
        外框.setMouseTracking(True)


    def _取面板图标(self, 形状, 键="次要文本"):
        """面板头的小图标；颜色跟主题走，换主题时由 _刷新面板图标() 重画。

        以前三个面板头各自写死 #6F737A，深浅主题都不变色。深色面板底
        #2B2D30 上这颗灰只有 3.5:1，刚过非文本线；浅色主题又显得偏淡。
        现在统一用「次要文本」，和项目树里的文件图标同一档。
        """
        标 = QLabel()
        标.setFixedSize(16, 16)
        标.setPixmap(画图标(形状, self.主题.get(键, self.主题["次要文本"]), 16))
        self._面板头图标 = getattr(self, "_面板头图标", [])
        self._面板头图标.append((标, 形状, 键))
        return 标


    def _刷新面板图标(self):
        for 标, 形状, 键 in getattr(self, "_面板头图标", []):
            标.setPixmap(画图标(形状, self.主题.get(键, self.主题["次要文本"]), 16))


    def _建项目树(self):
        框 = QWidget()
        框.setObjectName("sidePanel")
        布局 = QVBoxLayout(框)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(0)

        头行 = QWidget()
        头行.setObjectName("panelHeader")
        头行.setFixedHeight(主题.高_面板头)
        头布局 = QHBoxLayout(头行)
        头布局.setContentsMargins(主题.内边距, 0, 主题.内边距, 0)
        头布局.setSpacing(主题.间距_紧)
        收起 = QLabel("▾")
        收起.setObjectName("crumb")
        收起.setCursor(Qt.PointingHandCursor)
        收起.setToolTip("全部收起")
        收起.mousePressEvent = lambda e: e.button() == Qt.LeftButton and self.收起项目树()
        头布局.addWidget(收起)
        # **图标 + 名称**（PyCharm New UI 的工具窗口标题都带图标）
        项目图标 = self._取面板图标("文件夹")
        头布局.addWidget(项目图标)
        标 = QLabel("项目")
        标.setObjectName("crumb")
        头布局.addWidget(标)
        # **不要在这里 addStretch()**（本轮修）。
        #
        # 省略标签 的横向 sizePolicy 是 Ignored —— 布局把它的 sizeHint 当成 0。
        # 前面再加一个 addStretch(1) 把剩余空间全吃掉，标签分到的宽度就是 **0**：
        # 实测 设全文("dsh5") 之后 geometry 还是 0x32，显示文本为空，
        # 只有 tooltip 里有内容 —— 也就是说树头的「当前项目目录」这一栏
        # 实际上永远看不见，用户只能把鼠标停上去看提示。
        # 改成让标签自己拿拉伸因子：Ignored 在「有拉伸因子」时表现正常
        # （会拿到剩余空间，再被下面的 150px 上限夹住）。
        # 同样是长名字问题：项目目录名一长，250px 宽的树头会把它硬裁成
        # 半截（没有省略号）。省略标签 + tooltip 给全名。
        self.项目路径标签 = 省略标签("")
        self.项目路径标签.setObjectName("crumb")
        # 只给它 150px 上限：树头同时还要显示「▾ 项目」，把 Preferred
        # 的完整宽度全让给路径的话，长目录名会把「项目」两个字挤出面板。
        自己定 = self.项目路径标签
        自己定.setMaximumWidth(150)
        头布局.addWidget(自己定, 1)
        布局.addWidget(头行)

        self.树 = QTreeWidget()
        self.树.setHeaderHidden(True)
        self.树.setAccessibleName("项目文件树")
        self.树.setToolTip("双击或回车打开文件/展开文件夹，右键更多操作")
        self.树.itemActivated.connect(self._双击树)
        # **展开就加载**（P2-19）。
        # 以前只有双击文件夹时才调 _填目录，点展开箭头展开出来
        # 永远只有一个字面的「…」占位——用户看到的是「这个文件夹是空的」，
        # 或者以为树坏了。
        self.树.itemExpanded.connect(self._展开树)
        self.树.setContextMenuPolicy(Qt.CustomContextMenu)
        self.树.customContextMenuRequested.connect(self._树右键)

        # 项目树 + 大纲上下分栏：树在上（主位）、大纲在下，中间可拖分隔条
        分割 = QSplitter(Qt.Vertical)
        分割.setObjectName("项目分割")
        分割.setChildrenCollapsible(False)
        分割.addWidget(self.树)

        大纲区 = QWidget()
        大纲区.setObjectName("sidePanel")
        大纲布局 = QVBoxLayout(大纲区)
        大纲布局.setContentsMargins(0, 0, 0, 0)
        大纲布局.setSpacing(0)
        大纲头 = QWidget()
        大纲头.setObjectName("panelHeader")
        大纲头.setFixedHeight(主题.高_面板头)
        大纲头布局 = QHBoxLayout(大纲头)
        大纲头布局.setContentsMargins(主题.内边距, 0, 主题.内边距, 0)
        大纲头布局.setSpacing(主题.间距_紧)
        大纲头布局.addWidget(self._取面板图标("列表"))
        大纲标 = QLabel("大纲")
        大纲标.setObjectName("crumb")
        大纲头布局.addWidget(大纲标)
        大纲头布局.addStretch(1)
        self.大纲提示 = QLabel("")
        self.大纲提示.setObjectName("hintText")
        大纲头布局.addWidget(self.大纲提示)
        大纲布局.addWidget(大纲头)

        self.大纲 = 大纲.大纲树()
        self.大纲.setAccessibleName("当前文件大纲")
        self.大纲.setToolTip("当前文件的函数与类；单击跳到对应行")
        self.大纲.跳转.connect(self._大纲跳到)
        大纲布局.addWidget(self.大纲, 1)
        分割.addWidget(大纲区)
        分割.setStretchFactor(0, 3)
        分割.setStretchFactor(1, 2)
        分割.setSizes([380, 240])
        布局.addWidget(分割, 1)

        框.setMinimumWidth(180)
        return 框


    def _大纲跳到(self, 行号):
        if self.当前 is not None:
            try:
                self.当前.跳到行(行号)
            except (TypeError, ValueError):
                pass


    def _大纲_排队刷新(self, *_):
        """编辑器内容变了就让大纲晚 220ms 再重建（连续输入只刷一次）。"""
        任务 = getattr(self, "_大纲定时器", None)
        if 任务 is not None:
            任务.start()


    def _刷新大纲(self):
        if not hasattr(self, "大纲"):
            return
        if self.当前 is None:
            try:
                self.大纲.设大纲([])
            except RuntimeError:
                pass
            self.大纲提示.setText("")
            return
        if getattr(self.当前, "_延迟载入路径", None):
            # 延迟恢复的标签还没读盘；不要为了刷大纲同步把大文件拉进来
            try:
                self.大纲.设大纲([])
                self.大纲提示.setText("")
            except RuntimeError:
                pass
            return
        try:
            宽 = max(1, int(getattr(self.当前, "制表宽", getattr(self, "制表宽", 4)) or 4))
        except (TypeError, ValueError):
            宽 = 4
        取条目 = getattr(self.当前, "大纲条目", None)
        if 取条目 is not None:
            条目 = 取条目(宽)
        else:
            条目 = 大纲.取大纲(self.当前.取文本(), 宽)
        try:
            self.大纲.设大纲(条目)
            self.大纲提示.setText(("%d 项" % len(条目)) if 条目 else "")
        except RuntimeError:
            pass


    def _建编辑区(self):
        框 = QWidget()
        布局 = QVBoxLayout(框)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(0)

        self.标签栏 = QTabBar()
        self.标签栏.setObjectName("tabBar")
        self.标签栏.setExpanding(False)
        # 标签可拖动重排：拖完 tabMoved 会把 文档集 的顺序同步过去，
        # 否则标签顺序变了、文档集还是旧的，点标签会切到别的文件。
        self.标签栏.setMovable(True)
        self.标签栏.tabMoved.connect(self._标签移动)
        self.标签栏.currentChanged.connect(self._切标签)
        self.标签栏.setTabsClosable(True)
        self.标签栏.tabCloseRequested.connect(self._关标签)
        # 中键点击标签关闭（与浏览器/PyCharm 一致）；右键弹菜单
        self.标签栏.setContextMenuPolicy(Qt.CustomContextMenu)
        self.标签栏.customContextMenuRequested.connect(self._标签右键)
        self.标签栏.mousePressEvent = self._标签按下
        # QTabBar 的宽度由主窗布局稍后分配，主窗 resizeEvent 里读到的
        # 还是旧宽度；装一个事件过滤器，等标签栏自己收到 Resize 再算，
        # 截断方式才不会慢一拍。
        self.标签栏.installEventFilter(self)
        # 截断方式**按可用宽度自适应**（见 _调标签截断）：
        #   标签够宽 → ElideRight（保留开头，扩展名在 tooltip）
        #   标签很窄 → ElideMiddle（保留扩展名，能区分文件类型）
        # 写死任何一种都会在另一种场景下失效 ——
        # 上一轮写死 ElideRight，深度审查发现 30 个标签时全部变成「未...」。
        布局.addWidget(self.标签栏)

        self.屑 = 省略标签("  ")
        self.屑.setObjectName("panelHeader")
        self.屑.setFixedHeight(主题.高_状态栏)
        布局.addWidget(self.屑)

        self.容器 = QWidget()
        容器布局 = QVBoxLayout(self.容器)
        容器布局.setContentsMargins(0, 0, 0, 0)

        # 欢迎页：图标 + 标题 + 快捷键提示（对齐 PyCharm 的空编辑器页）
        self.无文档提示 = QWidget()
        欢迎 = QVBoxLayout(self.无文档提示)
        欢迎.setContentsMargins(0, 0, 0, 0)
        欢迎.setSpacing(6)
        欢迎.addStretch(1)

        图 = QLabel()
        # 和顶栏品牌标记同一条规矩：**从原图缩放**，不用预缩好的小图。
        # 实测同样缩到 84px，核图标_128.png 只剩 19.8% 的不透明像素，
        # 而从 核图标.png 原图缩是 23.2% —— 细轨道线在预缩那一步就被抹掉了，
        # 欢迎页上的标志比顶栏那个淡一截。拿不到原图时才退回 128 版。
        图标 = 缩放品牌图(84)
        if 图标 is None:
            图标 = QPixmap(图标路径("核图标_128.png"))
            if not 图标.isNull():
                图标 = 图标.scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if 图标 is not None and not 图标.isNull():
            图.setPixmap(图标)
            图.setAlignment(Qt.AlignCenter)
            欢迎.addWidget(图)

        标题 = QLabel("核语言")
        标题.setAlignment(Qt.AlignCenter)
        # 走 objectName + 主题 QSS，不在代码里写死字号与字重：
        # 行内 setStyleSheet 不会被换主题重生成，也无法随字号设置缩放。
        标题.setObjectName("welcomeTitle")
        欢迎.addWidget(标题)

        副标 = QLabel("用中文写程序")
        副标.setAlignment(Qt.AlignCenter)
        副标.setObjectName("crumb")
        欢迎.addWidget(副标)

        欢迎.addSpacing(14)
        主提示 = QLabel("按 Ctrl+N 新建文件，或按 Ctrl+O 打开 .xht")
        主提示.setAlignment(Qt.AlignCenter)
        主提示.setObjectName("crumb")
        # 欢迎页在 760px 窗口的编辑区只有约 320px 宽：
        # 「按 Ctrl+N…」要约 372px，「F5 运行…」要约 600px。不换行时
        # QLabel 会把文字直接裁掉，用户看不到后半截快捷键。允许换行后
        # 窄窗口变成两行/三行，宽窗口仍然是一行。
        主提示.setWordWrap(True)
        欢迎.addWidget(主提示)

        键 = QLabel("F5 运行      Ctrl+S 保存      Ctrl+F 查找      Ctrl+, 设置")
        键.setAlignment(Qt.AlignCenter)
        键.setObjectName("crumb")
        键.setWordWrap(True)
        欢迎.addWidget(键)
        欢迎.addStretch(1)

        容器布局.addWidget(self.无文档提示)
        布局.addWidget(self.容器, 1)

        框.setMinimumWidth(320)
        return 框


    def _建对照表(self):
        框 = QWidget()
        框.setObjectName("sidePanel")
        布局 = QVBoxLayout(框)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(0)

        头 = QWidget()
        头.setObjectName("panelHeader")
        头.setFixedHeight(主题.高_面板头)
        头布局 = QHBoxLayout(头)
        头布局.setContentsMargins(主题.内边距, 0, 主题.内边距, 0)
        头布局.setSpacing(主题.间距_紧)
        # **图标 + 名称**（与「项目」「运行」两个面板头保持一致）
        对照图标 = self._取面板图标("列表")
        头布局.addWidget(对照图标)
        标 = QLabel("语法对照表")
        头布局.addWidget(标)
        头布局.addStretch(1)
        布局.addWidget(头)

        self.对照 = QPlainTextEdit()
        self.对照.setObjectName("refTable")
        self.对照.setReadOnly(True)
        self.对照.setAccessibleName("语法对照表")
        self.对照.setToolTip("内置关键字、函数与模块速查（只读）")
        布局.addWidget(self.对照, 1)

        框.setMinimumWidth(200)
        self._填对照表()
        return 框


    @staticmethod
    def _显示宽度(文):
        """按「屏幕占几列」算宽度：中文/全角算 2，其余算 1（P2-25）。

        `"%-10s"` 是按**字符个数**补空格的。中文名的字符数是 3、显示占 6 列，
        英文名 `print` 是 5 个字符占 5 列 —— 混在一列里 `=` 就参差不齐：
        中文行提前 3 格碰到等号，英文行准时。等宽字体下看得出来，
        这一栏本来就是为了「一眼对照」，歪着看很难受。
        """
        宽 = 0
        for 字 in 文:
            码 = ord(字)
            if (
                0x1100 <= 码 <= 0x115F          # 谚文字母
                or 0x2E80 <= 码 <= 0xA4CF      # 中日韩部首、假名、汉字
                or 0xAC00 <= 码 <= 0xD7A3      # 谚文音节
                or 0xF900 <= 码 <= 0xFAFF      # 兼容汉字
                or 0xFE30 <= 码 <= 0xFE6F      # 兼容形式
                or 0xFF00 <= 码 <= 0xFF60      # 全角
                or 0xFFE0 <= 码 <= 0xFFE6
                or 0x1F300 <= 码 <= 0x1FAFF    # emoji
            ):
                宽 += 2
            else:
                宽 += 1
        return 宽


    @classmethod
    def _补到宽(cls, 文, 宽):
        """把 文 补到**显示宽度** 宽（已经不短就原样返回）。"""
        return 文 + " " * max(0, 宽 - cls._显示宽度(文))


    def _填对照表(self):
        c = self.内核
        行 = []
        for 标题, 表, 宽 in (
            ("关键字", c.关键词表, 10),
            ("内置函数", c.函数表, 12),
            ("方法", c.方法表, 10),
            ("关键字参数", c.参数表, 8),
            ("异常类型", c.异常表, 10),
            ("标准库模块", c.模块表, 12),
            ("库成员", c.库成员表, 14),
        ):
            行.append("%s (%d)" % (标题, len(表)))
            行.append("")
            # **按拼音排序**（截图审查 H 发现的乱序）：
            # 原来 `sorted(表.items())` 按 Unicode 码点排，中文没有字母序，
            # 结果「又核若」排最前、「核匹配」夹在「核删」和「核匿名」之间
            # —— 用户根本找不着。Windows 上 locale 默认就是中文拼音序。
            for 中, 英 in _按拼音排(表.items()):
                行.append("  %s = %s" % (self._补到宽(中, 宽), 英))
            行.append("")
        self.对照.setPlainText("\n".join(行))


    def _建运行窗(self):
        框 = QWidget()
        布局 = QVBoxLayout(框)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(0)

        头 = QWidget()
        头.setObjectName("runHeader")
        # 高度与另外两个面板头对齐（都走 主题.高_面板头）。
        # 以前这里写的是 30，而项目树头与对照表头是 32 —— 三个面板并排时，
        # 运行窗的标题线比另外两个高 2px，横向看过去是歪的。
        头.setFixedHeight(主题.高_面板头)
        头布局 = QHBoxLayout(头)
        头布局.setContentsMargins(主题.内边距, 0, 主题.内边距, 0)
        头布局.setSpacing(主题.间距)

        # **图标 + 名称**（PyCharm New UI 的工具窗口标题就是这样）。
        # 以前只有纯文字「运行」，和右侧的「语法对照表」一样 —
        # 工具窗口标题在 PyCharm 里都带图标，一眼能认出是哪个窗口。
        运行图标 = self._取面板图标("终端")
        头布局.addWidget(运行图标)

        self.运行标题 = QLabel("运行")
        self.运行标题.setObjectName("runTitle")
        self.运行状态 = QLabel("就绪")
        self.运行状态.setObjectName("runStatus")
        头布局.addWidget(self.运行标题)
        头布局.addWidget(self.运行状态)
        头布局.addStretch(1)

        for 文本, 命令 in (
            ("清空", self.清空控制台),
            ("未定义清单", self.打开未定义清单),
        ):
            # **用真正的 QPushButton，不是伪装的 QLabel**
            # （截图审查 I 发现的问题）：
            # 原来用 QLabel + mousePressEvent 冒充按钮，视觉上是纯文本，
            # 用户看不出这里能点。而且没有键盘焦点、不能按回车触发、
            # 也没有按钮的按下反馈。
            #
            # setFlat(True) 让它保持面板头那种「不抢眼」的观感，
            # 但悬停/按下仍有 Qt 的反馈。
            钮 = QPushButton(文本)
            钮.setObjectName("toolBtn")
            钮.setFlat(True)
            钮.setCursor(Qt.PointingHandCursor)
            # 面板头很矮，固定高度让两个按钮一样高、不会顶破布局。
            # 不能用 高_状态栏 - 6（20px）：QSS 里 #toolBtn 有上下各 6px
            # padding，20px 连 13px 的字形都放不下（sizeHint 25px），
            # 实测文字被裁。按面板头高度留 6px 后是 26px，刚好装下。
            钮.setFixedHeight(max(24, 主题.高_面板头 - 6))
            钮.clicked.connect(命令)
            头布局.addWidget(钮)
        布局.addWidget(头)

        self.控制台 = QPlainTextEdit()
        self.控制台.setObjectName("console")
        self.控制台.setReadOnly(True)
        self.控制台.setAccessibleName("运行输出")
        self.控制台.setToolTip("程序运行输出与报错（只读）")
        self.控制台.setMaximumBlockCount(6000)
        # 空控制台不要只是一整块空白：首次打开时给一句“输出会出现在这里”，
        # 用户不用猜这块黑/白区域是干什么的；一有输出占位提示自然消失。
        self.控制台.setPlaceholderText("运行程序后，输出会显示在这里")
        布局.addWidget(self.控制台, 1)

        输入行 = QWidget()
        输入行.setObjectName("runHeader")
        输入行.setFixedHeight(主题.高_输入行)
        输入布局 = QHBoxLayout(输入行)
        输入布局.setContentsMargins(主题.内边距, 主题.内边距_竖, 主题.内边距, 主题.内边距_竖)
        输入布局.setSpacing(主题.间距)
        标 = QLabel("输入")
        标.setObjectName("runStatus")
        输入布局.addWidget(标)
        self.输入框 = QLineEdit()
        self.输入框.setObjectName("inputBox")
        self.输入框.setPlaceholderText("程序运行时在这里输入，回车发送（↑↓ 翻历史，Tab 补全）")
        self.输入框.setAccessibleName("程序标准输入")
        self.输入框.setToolTip("程序运行时在这里输入，回车发送（↑↓ 翻历史，Tab 补全）")
        self.输入框.returnPressed.connect(self.发送输入)
        # —— 输入历史与补全（任务 C）——
        # 当前会话内的历史；不持久化（用户明确说不要求）。
        self._控制台历史 = []
        self._历史位置 = -1          # -1 = 不在翻历史（正常编辑）
        self._历史草稿 = ""           # 开始翻历史前，用户没发出去的那行
        self.输入框.installEventFilter(self)
        输入布局.addWidget(self.输入框, 1)
        布局.addWidget(输入行)

        框.setMinimumHeight(120)
        return 框


    def _建状态栏(self):
        条 = QWidget()
        条.setObjectName("statusBar")
        条.setFixedHeight(主题.高_状态栏)
        布局 = QHBoxLayout(条)
        布局.setContentsMargins(主题.内边距, 0, 主题.内边距, 0)
        布局.setSpacing(主题.间距_段)
        # 项目名固定窄宽度，长文本只在「状态左」里滚动 —— 否则一个很深的
        # 项目路径会把中间那栏挤成 0 宽（P2-21）。
        # 用 省略标签 而不是裸 QLabel：目录名很长时裸 QLabel 是**硬裁**，
        # 断在半截、没有省略号，也没有 tooltip 能看到全名；这一栏和
        # 旁边的「状态左」应当是同一种收尾方式。
        self.状态项目 = 省略标签("")
        self.状态项目.setObjectName("statusLeft")
        self.状态项目.setAccessibleName("当前项目名")
        self.状态项目.setFixedWidth(140)
        # **固定宽度必须配 Fixed 策略**（本轮修）。
        # 省略标签 横向是 Ignored —— 布局把它的 sizeHint 当 0，
        # setFixedWidth(140) 只是立刻把控件改成 140 宽，**布局并不认**：
        # 它按 0 宽排下一个控件，于是「状态左」被放在 x=24，
        # 和 12..152 的项目名标签**重叠 128px**（实测）。
        # 平时状态左是空的看不出来，一旦有「已保存」「找到 3 处」这类提示，
        # 就会直接压在项目名上面。改成 Fixed 后布局按 140 排，间距正常。
        self.状态项目.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.状态项目.setTextInteractionFlags(Qt.NoTextInteraction)
        self.状态左 = 省略标签("")
        self.状态左.setObjectName("statusLeft")
        # **面包屑路径放状态栏**（PyCharm New UI 的做法）：
        # 新 UI 把导航栏从顶部移到了状态栏 —— 顶部那一行留给标签，
        # 状态栏放「当前文件在项目里的路径」，信息密度更高。
        #
        # 以前状态栏中间一大片空白（只有偶尔的「已保存」提示），
        # 路径只在顶部的 屑 里显示一次。
        self.状态路径 = 省略标签("")
        self.状态路径.setObjectName("statusPath")
        self.状态路径.setToolTip("当前文件在项目里的位置（PyCharm 的导航栏）")
        # **必须配 Fixed 策略**（和上面的 状态项目 同一个坑）：
        # 省略标签 横向是 Ignored —— 布局把它的 sizeHint 当 0，
        # 不设策略的话实测 width() 就是 0，文字完全看不见。
        # 240px ≈ 20 个中文字符，够放「目录 › 文件名」；
        # 更长的路径由 省略标签 自己省略成 …。
        self.状态路径.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.状态路径.setFixedWidth(240)
        # **窄窗口下必须让路**（实测踩到的）：
        # 状态栏现在有四块（项目名 140 + 提示 + 路径 240 + 右侧 260）。
        # 窗口收到 760 宽时 140+240+260 已经占满，「提示」那块分到 **0 宽**，
        # 于是 `状态(长文本)` 设进去的文字完全看不见 ——
        # 「长状态文本被省略」那条测试就是这么红的（实测宽度 0、文本空）。
        #
        # 路径是**锦上添花**（顶部面包屑已经给了父目录 › 文件名），
        # 提示是**用户刚做的动作反馈**，后者优先级高得多。
        # 所以窄的时候隐藏路径，把空间还给提示。
        布局.addWidget(self.状态项目)
        布局.addWidget(self.状态左, 1)
        布局.addWidget(self.状态路径)
        self.状态右 = QLabel("核语言   空格 4   UTF-8")
        self.状态右.setObjectName("statusRight")
        self.状态右.setAccessibleName("编辑器状态")
        # 右侧信息不许被挤掉：给它一个最小宽度（内容大约 260px）
        self.状态右.setMinimumWidth(260)
        布局.addWidget(self.状态右)
        return 条


    def _绑快捷键(self):
        for 键, 动作 in (
            ("F5", self.运行),
            ("Shift+F5", lambda: self.停止()),
            ("Ctrl+S", self.保存当前),
            ("Ctrl+Shift+S", self.另存为),
            ("Ctrl+N", self.新建),
            ("Ctrl+O", self.打开文件),
            ("Ctrl+P", self.快速打开),
            ("Ctrl+W", self.关闭当前),
            ("Ctrl+F", self.查找),
            ("Ctrl+G", self.跳到行),
            ("Ctrl+/", self.切换注释),
            ("Ctrl+,", self.打开设置),
            ("F9", self.检查语法),
            ("Ctrl+=", lambda: self.改字号(1)),
            ("Ctrl+-", lambda: self.改字号(-1)),
            ("Ctrl+1", self.切换项目栏),
            ("Ctrl+2", self.切换对照表),
            ("Ctrl+3", self.切换运行窗),
            ("Ctrl+Tab", lambda: self._轮换标签(1)),
            ("Ctrl+Shift+Tab", lambda: self._轮换标签(-1)),
            ("F2", self.重命名当前),
            ("Ctrl+Shift+F", self.在项目中查找),
            ("Ctrl+Alt+E", self.导出为Python),
            # 代码折叠：跟 VS Code 的 Ctrl+Shift+[ / ] 一致，好记
            ("Ctrl+Shift+[", self.折叠当前),
            ("Ctrl+Shift+]", self.展开当前),
            ("Ctrl+Shift+9", self.全部折叠),
            ("Ctrl+Shift+0", self.全部展开),
        ):
            QShortcut(QKeySequence(键), self).activated.connect(动作)


    def _轮换标签(self, 方向):
        """Ctrl+Tab 在标签间循环切换。"""
        if self.标签栏.count() < 2:
            return
        当前 = self.标签栏.currentIndex()
        新 = (当前 + 方向) % self.标签栏.count()
        self.标签栏.setCurrentIndex(新)

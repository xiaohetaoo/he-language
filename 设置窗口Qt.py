# -*- coding: utf-8 -*-
"""核工坊 Qt 版设置对话框（外观 / 编辑器 / 运行 / 关于 四页）。"""

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPlainTextEdit, QPushButton, QSizePolicy, QSlider,
    QStackedWidget, QVBoxLayout, QWidget,
)

import 主题

这里 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 这里)

import 核  # noqa: E402
from 工坊Qt部件 import 带箭头下拉框  # noqa: E402
import 帮助窗口  # noqa: E402
from 异常边界 import 可恢复异常


class 设置对话框(QDialog):
    """四个分类页的设置窗口。改动立即预览，取消则还原。"""

    分类 = ["外观", "编辑器", "运行", "关于"]

    def __init__(self, 主窗):
        super().__init__(主窗)
        self.主窗 = 主窗
        self.结果 = False
        #: 用户点过「应用」没有 —— 点过之后 Esc 只撤销应用之后的改动（P1-3）
        self._已应用过 = False
        # 记住打开时的状态，供「取消」还原
        self.原始 = {
            "主题名": 主窗.主题名,
            "字号": 主窗.字号,
            "制表宽": 主窗.制表宽,
            "缩进线": 主窗.显示缩进线,
            "行号": 主窗.显示行号,
            "自动高亮": 主窗.自动高亮,
            "自动补全": 主窗.自动补全,
            "运行前清空": 主窗.运行前清空,
            "启动自检": bool(getattr(主窗, "启动自检", True)),
            "自动检查更新": bool(getattr(主窗, "自动检查更新", False)),
            # 项目目录也要记：_选目录 会立刻换项目树，
            # 不还原的话按「取消」等于没取消。
            "项目目录": 主窗.项目目录,
            # 拖放临时浏览时 项目目录 与持久目录可能不同；取消时
            # 若只还原项目目录，会把临时目录误写回持久配置。
            "持久项目目录": getattr(主窗, "_持久项目目录", 主窗.项目目录),
        }

        self.setWindowTitle("设置")
        self.setModal(True)
        # 内容 sizeHint 为 450；旧的 560/500 在「外观」页下面留一大块空白。
        # 0.4.1 起「关于」页多了「更新历史」框（QPlainTextEdit 保底 140px），
        # 关于页变成最高的一页：离屏 sizeHint 541、真实字体最小 601。
        # 取 620 让真实字体也装得下，不再被 minimumSizeHint 顶高。
        # 不要再往 420/390 压：那会低于 sizeHint，回归里的「内容高度装得下」断言会失败。
        self.resize(720, 620)
        # 独立窗口不会自动继承父窗口样式，必须显式套一份
        self.setStyleSheet(
            主题.生成样式(主窗.主题, 主窗.字号, 主窗.等宽字体名())
        )
        if os.path.exists(os.path.join(这里, "素材", "核图标.ico")):
            self.setWindowIcon(QIcon(os.path.join(这里, "素材", "核图标.ico")))

        self._建界面()
        self._同步箭头色()
        # 打开设置后进入「预览模式」：这一期间的所有开关改动都**只改内存、
        # 不写盘**（P1-6）。以前 设字号/设制表宽/设行号/设缩进线/设自动高亮
        # 每一个都自己 存配置()，拖动字号滑条就会把磁盘写了一串；
        # 用户按「取消」时磁盘上已经是被预览值覆盖过的状态了。
        self._开始预览()

    # —— 预览模式（P1-6）——

    def _开始预览(self):
        主窗 = getattr(self, "主窗", None)
        if 主窗 is not None:
            主窗._设置预览中 = True

    def _结束预览(self):
        主窗 = getattr(self, "主窗", None)
        if 主窗 is not None:
            主窗._设置预览中 = False

    def reject(self):
        """Esc / 对话框默认的「拒绝」必须走 取消()（P1-6）。

        QDialog 默认的 reject() 只是关掉对话框：不加这一条，
        用户把字号拖到 30、等预览生效、再按 Esc —— 主窗字号停在 30、
        磁盘配置也是 30，可界面上什么都没提示，用户以为已经取消了。
        """
        self.取消()

    def closeEvent(self, 事件):
        """点标题栏 X 也必须走 取消()（P1-6）。

        同 reject()：默认 closeEvent 只接受关闭事件，不还原任何预览改动。
        """
        # 已经在 取消/确定 里走完了流程就别再跑一遍（那会把刚应用的值
        # 又还原回去）。
        if getattr(self, "_已收尾", False):
            事件.accept()
            return
        self._已收尾 = True
        self.取消()

    def _建界面(self):
        外层 = QHBoxLayout(self)
        外层.setContentsMargins(0, 0, 0, 0)
        外层.setSpacing(0)

        # 左侧分类
        self.左栏 = QListWidget()
        self.左栏.setFixedWidth(160)
        self.左栏.setObjectName("sidePanel")
        self.左栏.setAccessibleName("设置分类")
        self.左栏.setToolTip("选择要修改的设置分类")
        for 名 in self.分类:
            QListWidgetItem(名, self.左栏)
        self.左栏.currentRowChanged.connect(self._切页)
        外层.addWidget(self.左栏)

        # 右侧内容 + 底部按钮
        右 = QWidget()
        右布局 = QVBoxLayout(右)
        # 用主题常量，不写死像素（0.3.2 统一）：
        # 其余对话框（查找 / 快速打开 / 帮助 / 版本控制）的边距都是
        # 主题.内边距(12)、间距都是 主题.间距(8)，只有设置窗口写成
        # 24/20/24/16 + 12/10/8 —— setContentsMargins/setSpacing 用的间距
        # 在几个对话框之间来回切换时差一倍，看着不像同一个程序。
        # 以后调主题里的这两个数，这里也一起跟着走。
        右布局.setContentsMargins(
            主题.内边距, 主题.内边距, 主题.内边距, 主题.内边距)
        右布局.setSpacing(主题.间距_段)

        self.标题 = QLabel("外观")
        self.标题.setObjectName("pageTitle")
        右布局.addWidget(self.标题)

        self.说明 = QLabel("")
        self.说明.setObjectName("hintText")
        右布局.addWidget(self.说明)

        self.栈 = QStackedWidget()
        self.栈.addWidget(self._页外观())
        self.栈.addWidget(self._页编辑器())
        self.栈.addWidget(self._页运行())
        self.栈.addWidget(self._页关于())
        右布局.addWidget(self.栈, 1)

        按钮行 = QWidget()
        按钮布局 = QHBoxLayout(按钮行)
        按钮布局.setContentsMargins(0, 0, 0, 0)
        按钮布局.addStretch(1)
        self.按钮们 = {}
        for 文本, 槽, 主要 in (
            ("确定", self.确定, True),
            ("应用", self.应用, False),
            ("取消", self.取消, False),
        ):
            钮 = QPushButton(文本)
            # 关键：要设 autoDefault=False。
            # Qt 对话框里按钮默认 autoDefault=True，一旦有焦点就会成为
            # 「默认按钮」：实测对话框 show 之后 Qt 把默认转给了「更改…」，
            # 于是它变成蓝色主按钮，而且按回车会去弹文件选择框 —— 真 bug。
            钮.setAutoDefault(False)
            钮.setDefault(bool(主要))
            # 主按钮样式用自定义属性控制，不依赖 Qt 的 :default 状态：
            # 那个状态会被 Qt 自己改，颜色就飘走了。
            if 主要:
                钮.setProperty("primary", "true")
            钮.clicked.connect(槽)
            按钮布局.addWidget(钮)
            self.按钮们[文本] = 钮
        右布局.addWidget(按钮行)

        外层.addWidget(右, 1)
        self.左栏.setCurrentRow(0)
        self._切页(0)
        # 全部控件建完之后再确认一次默认按钮，避免被后续 setFocus 抢走
        self.按钮们["确定"].setDefault(True)
        self.按钮们["确定"].setFocus()

    def _分组(self, 文本):
        标 = QLabel(文本)
        标.setObjectName("groupTitle")
        return 标

    def _页外观(self):
        页 = QWidget()
        布局 = QVBoxLayout(页)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(主题.间距)

        布局.addWidget(self._分组("配色"))
        行 = QHBoxLayout()
        self.主题框 = 带箭头下拉框()
        for 名 in 主题.主题集:
            self.主题框.addItem(名)
        self.主题框.setCurrentText(self.主窗.主题名)
        self.主题框.setAccessibleName("界面主题")
        self.主题框.setToolTip("选择界面配色主题")
        self.主题框.currentTextChanged.connect(self._换主题)
        行.addWidget(self.主题框)
        行.addStretch(1)
        布局.addLayout(行)

        布局.addWidget(self._分组("编辑器字号"))
        字号行 = QHBoxLayout()
        字号行.setSpacing(主题.间距)
        # 用滑动条而不是下拉框：
        #   · 下拉列表要枚举所有值，范围一大列表就长得没法看；
        #   · 拖动能连续看到效果，比「选中→看变化」直观得多。
        self.字号条 = QSlider(Qt.Horizontal)
        self.字号条.setMinimum(主题.字号最小)
        self.字号条.setMaximum(主题.字号最大)
        self.字号条.setSingleStep(主题.字号步长)
        self.字号条.setPageStep(2)
        self.字号条.setAccessibleName("编辑器字号")
        self.字号条.setToolTip(
            "拖动调整编辑器字号（范围 %d–%d px）"
            % (主题.字号最小, 主题.字号最大)
        )
        self.字号条.setTickPosition(QSlider.TicksBelow)
        self.字号条.setTickInterval(4)
        self.字号条.setValue(主题.夹字号(self.主窗.字号))
        # 拖动时 valueChanged 会连续触发，是想要的（实时预览）；
        # 但每次都要重建整份样式表，太重 —— 见 _换字号 里的去抖。
        self.字号条.valueChanged.connect(self._换字号)
        # 松手立刻落实最后一个值，不等去抖
        self.字号条.sliderReleased.connect(self._字号松手)
        字号行.addWidget(self.字号条, 1)
        # 当前值单独显示，拖动时眼睛不用在刻度上找
        self.字号标 = QLabel("%d px" % self.字号条.value())
        # 只保底 52px，不固定宽度：界面字号调到 24/40 时 “40 px”
        # 的实际宽度会超过 52，固定宽会把最后一位裁掉。
        self.字号标.setMinimumWidth(52)
        self.字号标.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.字号标.setObjectName("sliderValue")
        字号行.addWidget(self.字号标)
        布局.addLayout(字号行)

        字号范围 = QLabel(
            "范围 %d–%d px　·　代码区域的字号，行号栏会跟着缩放"
            % (主题.字号最小, 主题.字号最大)
        )
        字号范围.setObjectName("hintText")
        布局.addWidget(字号范围)

        布局.addWidget(self._分组("界面元素"))
        self.勾行号 = QCheckBox("显示行号")
        self.勾行号.setChecked(self.主窗.显示行号)
        self.勾行号.stateChanged.connect(self._换行号)
        布局.addWidget(self.勾行号)

        self.勾缩进线 = QCheckBox("显示缩进参考线")
        self.勾缩进线.setChecked(self.主窗.显示缩进线)
        self.勾缩进线.stateChanged.connect(self._换缩进线)
        布局.addWidget(self.勾缩进线)

        布局.addStretch(1)
        return 页

    def _页编辑器(self):
        页 = QWidget()
        布局 = QVBoxLayout(页)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(主题.间距)

        布局.addWidget(self._分组("缩进"))
        行 = QHBoxLayout()
        行.addWidget(QLabel("每级缩进空格数"))
        self.缩进框 = 带箭头下拉框()
        # 同上：当前值必须能在下拉框里找到，否则一按确定就被改成列表首项
        可缩 = [2, 4, 8]
        当前缩 = int(self.主窗.制表宽)
        if 当前缩 not in 可缩:
            可缩.append(当前缩)
            可缩.sort()
        for n in 可缩:
            self.缩进框.addItem("%d 空格" % n, n)
        位缩 = self.缩进框.findData(当前缩)
        self.缩进框.setCurrentIndex(位缩 if 位缩 >= 0 else 0)
        self.缩进框.setAccessibleName("每级缩进空格数")
        self.缩进框.setToolTip("选择每级缩进使用的空格数")
        self.缩进框.currentIndexChanged.connect(self._换制表宽)
        行.addWidget(self.缩进框)
        行.addStretch(1)
        布局.addLayout(行)

        布局.addWidget(self._分组("行为"))
        self.勾高亮 = QCheckBox("输入时自动语法高亮")
        self.勾高亮.setChecked(getattr(self.主窗, "自动高亮", True))
        # 这个勾选框以前根本没连信号 —— 点它什么也不会发生，
        # 用户看到的就是「设置应用不能马上生效」。
        self.勾高亮.stateChanged.connect(self._换高亮)
        布局.addWidget(self.勾高亮)

        self.勾补全 = QCheckBox("输入时弹出代码补全（Ctrl+Space 手动呼出）")
        self.勾补全.setChecked(getattr(self.主窗, "自动补全", True))
        self.勾补全.stateChanged.connect(self._换补全)
        布局.addWidget(self.勾补全)

        self.勾清空 = QCheckBox("每次运行前清空输出窗口")
        self.勾清空.setChecked(getattr(self.主窗, "运行前清空", True))
        self.勾清空.stateChanged.connect(self._换清空)
        布局.addWidget(self.勾清空)

        布局.addStretch(1)
        return 页

    def _页运行(self):
        页 = QWidget()
        布局 = QVBoxLayout(页)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(主题.间距)

        布局.addWidget(self._分组("项目目录"))
        行 = QHBoxLayout()
        self.目录框 = QLineEdit(getattr(self.主窗, "项目目录", 这里))
        self.目录框.setReadOnly(True)
        self.目录框.setAccessibleName("项目目录")
        self.目录框.setToolTip("当前项目所在的文件夹")
        行.addWidget(self.目录框, 1)
        改 = QPushButton("更改…")
        # 不设 autoDefault：否则它会在对话框显示时抢走「默认按钮」，
        # 按回车就弹文件选择框，而不是确认设置。
        改.setAutoDefault(False)
        改.clicked.connect(self._选目录)
        行.addWidget(改)
        布局.addLayout(行)

        布局.addWidget(self._分组("启动"))
        self.勾启动自检 = QCheckBox("启动时在后台运行环境自检")
        self.勾启动自检.setChecked(bool(getattr(self.主窗, "启动自检", True)))
        self.勾启动自检.setAccessibleName("启动时在后台运行环境自检")
        self.勾启动自检.setToolTip(
            "启动后检查 Python、Qt 平台、编码、目录权限、字体与 git；"
            "结果见状态栏徽标，不弹窗、不阻塞界面")
        self.勾启动自检.stateChanged.connect(self._换启动自检)
        布局.addWidget(self.勾启动自检)

        self.勾自动更新 = QCheckBox("每 6 小时在后台检查更新（只提醒，不自动安装）")
        self.勾自动更新.setChecked(bool(getattr(self.主窗, "自动检查更新", False)))
        self.勾自动更新.setAccessibleName("每 6 小时在后台检查更新")
        self.勾自动更新.setToolTip(
            "开启后启动时与每 6 小时检查一次 GitHub 最新发布；"
            "只提示新版本，不会自动下载或替换正在运行的程序")
        self.勾自动更新.stateChanged.connect(self._换自动检查更新)
        布局.addWidget(self.勾自动更新)

        布局.addWidget(self._分组("解释器"))
        布局.addWidget(
            QLabel(
                "核语言 %s  ·  Python %s"
                % (核.版本, sys.version.split()[0])
            )
        )
        布局.addStretch(1)
        return 页

    def _页关于(self):
        页 = QWidget()
        布局 = QVBoxLayout(页)
        布局.setContentsMargins(0, 0, 0, 0)
        布局.setSpacing(主题.间距)

        标 = QLabel("核语言 %s（Qt 版）" % 核.版本)
        标.setObjectName("aboutTitle")
        布局.addWidget(标)
        布局.addWidget(
            QLabel("用中文写程序 · 源文件后缀 %s" % 核.扩展名)
        )

        布局.addSpacing(10)
        # 这里统计的是「中文写法条数」，不是 Python 侧去重后的种类数：
        # 一个英文关键字可以有两种写法（in → 核在 / 遍历），
        # 异常更是大量别名（IndexError 既是 下标错误 也是 越界错误）。
        # 用户会拿这个数字和对照表比，所以下面补一句口径说明。
        for 名, 值 in (
            ("关键字写法", len(核.关键词表)),
            ("内置函数", len(核.函数表)),
            ("方法", len(核.方法表)),
            ("关键字参数", len(核.参数表)),
            ("异常类型", len(核.异常表)),
            ("标准库模块", len(核.模块表)),
            ("库成员", len(核.库成员表)),
        ):
            行 = QHBoxLayout()
            左 = QLabel(名)
            左.setMinimumWidth(84)  # 只保底：大字号下“关键字参数”会超过 84px
            行.addWidget(左)
            行.addWidget(QLabel(str(值)))
            行.addStretch(1)
            布局.addLayout(行)

        说明 = QLabel(
            "上面的数字是「中文写法条数」。一个英文关键字可以对应多种写法"
            "（in 既是 核在 也是 遍历），异常也有别名，"
            "所以按英文去重后的种类数会比这里少。"
        )
        说明.setWordWrap(True)
        说明.setObjectName("hintText")
        布局.addSpacing(4)
        布局.addWidget(说明)

        布局.addSpacing(14)
        链 = QLabel("查看最新版本与下载 → github.com/xiaohetaoo/he-language/releases")
        链.setObjectName("linkLabel")
        链.setAccessibleName("查看最新版本与下载")
        链.setToolTip("打开 GitHub Releases 页面")
        链.setCursor(Qt.PointingHandCursor)
        # 必须允许换行：这条链接不换行时「关于」页的 sizeHint 宽 702，
        # 加上左栏 160 + 边距 24 = 886，而对话框只开 720 ——
        # 页面被压到最小宽度以下，右侧统计数字和链接会被裁掉。
        # 允许换行后页面宽度回落到正常值，窄屏也不会裁。
        链.setWordWrap(True)
        链.mousePressEvent = lambda e: e.button() == Qt.LeftButton and self._打开发布页()
        布局.addWidget(链)

        # —— 更新历史 ——
        # 读 版本记录.md 的「版本列表」表（每个版本一行要点，最新在前），
        # 放在关于页底部随窗口伸缩；不用另开窗口，打开设置→关于就能看。
        布局.addSpacing(6)
        布局.addWidget(self._分组("更新历史"))
        self.更新历史框 = QPlainTextEdit()
        self.更新历史框.setObjectName("更新历史")
        self.更新历史框.setReadOnly(True)
        self.更新历史框.setAccessibleName("更新历史")
        self.更新历史框.setToolTip("各版本更新要点（只读）")
        # 自动换行：要点一条几百字，不换行只能看到开头一截
        self.更新历史框.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        # QPlainTextEdit 默认 sizeHint 高达 192px（256×192 的编辑区尺寸），
        # 会把「关于」页的 sizeHint 撑到 562，设置窗口就得开到 700 高。
        # 垂直方向用 Ignored：sizeHint 不计入页面高度，只保底 140px；
        # 窗口拉高时它照样跟着伸展（Expanding），多出来的高度都给它。
        self.更新历史框.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.更新历史框.setMinimumHeight(140)
        # 路径和主窗「帮助 → 打开版本记录」同一套查找顺序：
        # 源码目录 → 打包解包目录 → 当前项目目录
        找文档 = getattr(self.主窗, "_找文档", None)
        路径 = 找文档("版本记录.md") if 找文档 else None
        self.更新历史框.setPlainText(
            帮助窗口.拼更新历史文本(帮助窗口.读更新历史(路径))
        )
        布局.addWidget(self.更新历史框, 1)
        return 页

    # —— 立即预览 ——

    def _切页(self, 行号):
        if not (0 <= 行号 < len(self.分类)):
            return
        self.栈.setCurrentIndex(行号)
        名 = self.分类[行号]
        self.标题.setText(名)
        self.说明.setText(
            {
                "外观": "主题与界面元素。改动立即预览。",
                "编辑器": "缩进与编辑行为。",
                "运行": "项目位置、启动自检与运行环境。",
                "关于": "",
            }.get(名, "")
        )

    def _换主题(self, 名):
        self.主窗.换主题(名)
        # 对话框是独立窗口，不会自动跟主窗换皮，得自己再套一次
        self.setStyleSheet(
            主题.生成样式(
                self.主窗.主题, self.主窗.字号, self.主窗.等宽字体名()
            )
        )
        self._同步箭头色()

    def _同步箭头色(self):
        """下拉框的三角箭头是自绘的，换主题后要跟着改色。

        只处理真正存在的下拉框。「字号」是 QSlider（没有箭头），
        以前这里还挂着 getattr(self, "字号框", None) —— 那个属性
        根本不存在，永远是 None，是删掉「字号下拉框改成滑动条」时
        留下的死引用。留着会让人误以为还有一个字号下拉框。
        """
        色 = self.主窗.主题["次要文本"]
        for 框 in (getattr(self, "主题框", None), getattr(self, "缩进框", None)):
            if 框 is not None and hasattr(框, "设箭头色"):
                框.设箭头色(色)

    def _换字号(self, 值):
        """拖动滑动条时实时应用。

        拖一次会连续触发很多次 valueChanged，每次都要重建整份样式表
        （几百条 QSS 规则 + 所有文档重新设字体），开销不小。
        用 30ms 去抖把连续事件合成一次：拖动过程中最多每 30ms 应用一次，
        松手后立刻生效。标签是立刻更新的 —— 它只改一个数字，可以忽略。
        """
        self.字号标.setText("%d px" % 值)
        self._待应用字号 = int(值)
        任务 = getattr(self, "_字号任务", None)
        if 任务 is None:
            from PySide6.QtCore import QTimer

            任务 = QTimer(self)
            任务.setSingleShot(True)
            任务.setInterval(30)
            任务.timeout.connect(self._落实字号)
            self._字号任务 = 任务
        任务.start(30)

    def _落实字号(self):
        任务 = getattr(self, "_字号任务", None)
        if 任务 is not None:
            任务.stop()
        值 = getattr(self, "_待应用字号", None)
        self._待应用字号 = None
        if 值 is not None:
            self.主窗.设字号(值)

    def _字号松手(self):
        """松开滑动条：把最后一次待应用的值立刻落实。

        拖动过程中靠 30ms 去抖，最后一个值可能还在定时器里没执行；
        用户松手时应该马上看到最终效果，不能再等 30ms。
        """
        任务 = getattr(self, "_字号任务", None)
        if 任务 is not None:
            任务.stop()
        self._落实字号()

    def _换行号(self, _状态):
        self.主窗.设行号(self.勾行号.isChecked())

    def _换缩进线(self, _状态):
        self.主窗.设缩进线(self.勾缩进线.isChecked())

    def _换制表宽(self, _索引):
        n = self.缩进框.currentData()
        if n:
            self.主窗.设制表宽(int(n))

    def _换高亮(self, _状态):
        self.主窗.设自动高亮(self.勾高亮.isChecked())

    def _换补全(self, _状态):
        self.主窗.设自动补全(self.勾补全.isChecked())

    def _换清空(self, _状态):
        self.主窗.设运行前清空(self.勾清空.isChecked())

    def _换启动自检(self, _状态):
        self.主窗.设启动自检(self.勾启动自检.isChecked())

    def _换自动检查更新(self, _状态):
        self.主窗.设自动检查更新(self.勾自动更新.isChecked())

    def _选目录(self):
        from PySide6.QtWidgets import QFileDialog

        起点 = self.主窗.项目目录
        if not os.path.isdir(起点 or ""):
            起点 = os.path.expanduser("~")
        目录 = QFileDialog.getExistingDirectory(self, "选择项目文件夹", 起点)
        if 目录:
            self.目录框.setText(目录)
            # 立刻换项目树，而不是等下一次启动。**这里不要写盘**：
            # 设置窗口仍处于预览模式，用户可能随后按「取消」；提前
            # 应用设置会把字号、主题等所有预览值一并落到磁盘上。
            self.主窗.装载项目树(目录)
            self.主窗.状态("项目：%s" % 目录)

    def _打开发布页(self):
        地址 = "https://github.com/xiaohetaoo/he-language/releases"
        try:
            os.startfile(地址)
        except 可恢复异常 as e:
            try:
                import 错误记录
                错误记录.记录("打开发布页", e)
            except 可恢复异常:
                pass
            self.主窗.状态("打不开浏览器：%s" % 地址)

    # —— 提交 ——

    def 应用(self):
        """确认所有改动：立刻生效并写盘。

        以前这里只把 结果 置 True、喊一句「已应用」，既不推给编辑器
        也不写盘 —— 所以用户必须关掉软件重开才看得到效果。
        """
        # 先把拖动去抖里还没落实的字号补上，否则快速拖完立刻按确定，
        # 最后一次的值可能还躺在定时器里没生效。
        self._落实字号()
        self.结果 = True
        self._已应用过 = True
        # 提交这一次要真的落盘：先退出预览模式，写完之后再回去 ——
        # 「应用」不关对话框，用户可能接着改。
        self._结束预览()
        self.主窗.应用设置(保存=True)
        self.主窗.状态("设置已应用")
        # **把基线推到当前值**（P1-3）。
        #
        # 不推的话：字号 12 → 拖到 30 → 点「应用」（已生效、已写盘）
        # → 按 Esc，取消() 仍然按「打开设置时的 12」去还原，
        # 于是刚提交的设置被无声撤销，磁盘也退回 12。
        # 应用之后的新改动才算「未提交」，Esc 只该撤销那一部分。
        self._记基线()
        self._开始预览()

    def _记基线(self):
        """把「当前已提交的状态」记成新的还原基线（P1-3）。"""
        主窗 = self.主窗
        self.原始 = {
            "主题名": 主窗.主题名,
            "字号": 主窗.字号,
            "制表宽": 主窗.制表宽,
            "缩进线": bool(主窗.显示缩进线),
            "行号": bool(主窗.显示行号),
            "自动高亮": bool(主窗.自动高亮),
            "自动补全": bool(主窗.自动补全),
            "运行前清空": bool(主窗.运行前清空),
            "启动自检": bool(getattr(主窗, "启动自检", True)),
            "自动检查更新": bool(getattr(主窗, "自动检查更新", False)),
            "项目目录": 主窗.项目目录,
            "持久项目目录": getattr(主窗, "_持久项目目录", 主窗.项目目录),
        }

    def 确定(self):
        self._已收尾 = True
        self.应用()
        self.关闭()

    def 取消(self):
        """把预览过的改动全部还原。

        每一项都要还原：以前只还原了主题和字号，行号/缩进线/高亮
        留在被改过的状态，按「取消」等于没取消。

        X / Esc / 取消按钮三条路径现在都汇到这里（reject / closeEvent
        都转调本方法），所以还原逻辑只此一份。
        """
        self._已收尾 = True
        # 还原过程中仍留在预览模式：各项 设XXX 里的 存配置() 会被跳过，
        # 不会每还原一项就落一次盘；全部还原完再退出预览、统一写一次盘。
        # （以前先退出预览，连续 6～7 个 setter 各写一次磁盘。）
        主窗 = self.主窗
        # 停掉字号去抖，否则还原之后定时器又把它改回去
        任务 = getattr(self, "_字号任务", None)
        if 任务 is not None:
            任务.stop()
        self._待应用字号 = None
        if 主窗.主题名 != self.原始["主题名"]:
            主窗.换主题(self.原始["主题名"])
        主窗.设字号(self.原始["字号"])
        # 滑动条也要回到原值，不然界面显示的仍是刚拖到的位置
        条 = getattr(self, "字号条", None)
        if 条 is not None:
            条.blockSignals(True)
            条.setValue(主题.夹字号(self.原始["字号"]))
            条.blockSignals(False)
            标 = getattr(self, "字号标", None)
            if 标 is not None:
                标.setText("%d px" % 条.value())
        主窗.设制表宽(self.原始["制表宽"])
        主窗.设缩进线(self.原始["缩进线"])
        主窗.设行号(self.原始["行号"])
        主窗.设自动高亮(self.原始["自动高亮"])
        主窗.设自动补全(self.原始["自动补全"])
        主窗.设运行前清空(self.原始["运行前清空"])
        主窗.设启动自检(self.原始.get("启动自检", True))
        勾 = getattr(self, "勾启动自检", None)
        if 勾 is not None:
            勾.blockSignals(True)
            勾.setChecked(bool(self.原始.get("启动自检", True)))
            勾.blockSignals(False)
        主窗.设自动检查更新(self.原始.get("自动检查更新", False))
        升级勾 = getattr(self, "勾自动更新", None)
        if 升级勾 is not None:
            升级勾.blockSignals(True)
            升级勾.setChecked(bool(self.原始.get("自动检查更新", False)))
            升级勾.blockSignals(False)
        # 项目目录也要还原：_选目录 已经换了树，
        # 不还原的话按「取消」等于把项目目录也改了。
        原目录 = self.原始["项目目录"]
        原持久 = self.原始.get("持久项目目录", 原目录)
        if 主窗.项目目录 != 原目录:
            # 只还原本次会话的树；持久值在下面按基线写回，不能在这里
            # 用默认的 记住=True 把临时拖进来的目录写回持久配置。
            主窗.装载项目树(原目录, 记住=False)
            框 = getattr(self, "目录框", None)
            if 框 is not None:
                框.setText(原目录)
        主窗._持久项目目录 = 原持久
        self._结束预览()
        主窗.应用设置(保存=True)
        主窗.状态("设置已取消")
        # 已经「应用」过的值不会被撤销，所以结果仍算「提交过」
        self.结果 = bool(getattr(self, "_已应用过", False))
        self.关闭()

    def 关闭(self):
        """安全关闭对话框。

        用 close() 而不是 destroy()：destroy() 会直接销毁底层对象，
        在 exec() 的模态循环里可能让循环拿不到返回值、表现为卡住。

        **不在这里 deleteLater()**：调用方（主窗.打开设置）在 exec()
        返回之后已经回收了一次。两处都写，同一个对象会排到两次删除 ——
        第一次已经把它销毁，第二次拿到的是空壳，弹窗关掉的瞬间
        状态栏会冒一句英文的「already deleted」。谁创建谁回收，
        对话框只负责 close() 结束模态循环。
        """
        # 任何一条关闭路径走完都要确定「预览模式」已经退出，
        # 否则之后所有设置改动都会被静默地不写盘。
        self._结束预览()
        self.close()

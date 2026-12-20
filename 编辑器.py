# -*- coding: utf-8 -*-
"""核工坊的代码编辑器控件（PySide6 版）。

包含：行号栏、当前行高亮、缩进参考线、语法高亮、自动缩进、
      注释切换、查找定位。

与 tkinter 版行为一致，但代码量少很多 —— 高亮、选区、撤销栈都由 Qt 提供。
"""

import unicodedata

from PySide6.QtCore import QEvent, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QPainter, QPen, QTextCursor, QTextFormat, QKeyEvent,
)
from PySide6.QtWidgets import QPlainTextEdit

import 核


# ---------------------------------------------------------------------------
# 语法高亮
# ---------------------------------------------------------------------------


from 编辑器高亮 import 高亮器  # noqa: E402,F401



# ---------------------------------------------------------------------------
# 行号栏
# ---------------------------------------------------------------------------


from 编辑器部件 import 行号区, 挑等宽字体  # noqa: E402


_兼容导出 = (高亮器, 行号区, 挑等宽字体)



# ---------------------------------------------------------------------------
# 编辑器
# ---------------------------------------------------------------------------


class 编辑器(QPlainTextEdit):
    """PyCharm 风格代码编辑器，带行号、当前行、缩进参考线、代码折叠。"""

    光标移动 = Signal()

    def __init__(self, 主窗, 父=None):
        super().__init__(父)
        # 只给编辑器自己的原生占位改色，不碰控制台/版本历史/diff 的
        # 原生占位（它们还在用 setPlaceholderText 正常显示提示）。
        self.setObjectName("editor")
        self.主窗 = 主窗
        # 空文件时的占位引导（截图审查 B 发现的空白问题）。
        #
        # 以前新建文件后编辑区只有行号「1」和光标，用户面对一片空白
        # 不知道该做什么。Qt 的 `setPlaceholderText` 在文档为空时显示
        # 一行灰字，一打字就消失 —— 原生支持，不用自己画。
        #
        # **只放在 编辑器 类里**（QPlainTextEdit 子类才有这个方法）。
        # 第一次改的时候误加进了 高亮器（QSyntaxHighlighter），
        # 那边没有这个方法，启动直接 AttributeError。
        #
        # 只放一行、最要紧的两件事（怎么写、怎么跑）；
        # 其余快捷键去「关闭所有标签」时的欢迎页看。
        self.setPlaceholderText(
            "在这里写核语言代码，F5 运行。Ctrl+N 新建，Ctrl+O 打开。"
        )
        # 原生 placeholder 只保留文字，不保留绘制。
        #
        # QPlainTextEdit 其实会自己画占位文字：13px 时它和下面的覆盖层
        # 恰好叠在一起，看不出问题；字号拉到 40 时，原生那层用 40px
        # 字体折成两行大字，覆盖层却是 13px 小字 —— 空文档上同时出现
        # 一大一小两套提示（真实字体截图实测）。
        #
        # 由主题里的 `QPlainTextEdit#editor { placeholder-text-color:
        # transparent; }` 把原生那层设透明（只针对编辑器，不影响控制台的
        # 空态提示）。placeholderText() 仍返回原文，_画占位提示 和测试
        # 都靠它取文字；真正显示的只有可缩短的那层 QLabel。
        # 用覆盖层显示（原生那层已设透明，见上）
        self._建占位层()
        self._初始化状态(主窗)

        self.设置字体()

        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabChangesFocus(False)

        self.行号 = 行号区(self)
        self.块数变化 = self.blockCountChanged
        self.块数变化.connect(self._更新行号宽)
        self.updateRequest.connect(self._更新行号区)
        self.cursorPositionChanged.connect(self._当前行变化)
        self.textChanged.connect(self._文本变化)
        # 占位层也要跟着刷新：文档一有内容就该消失
        self.textChanged.connect(self._刷新占位)
        # 文档内容一变，旧候选就作废（不管这次改动来自键盘还是菜单动作：
        # 切换注释、撤销、跳转定位等程序化修改也走 textChanged）。
        self.textChanged.connect(self.隐藏补全)

        self._初始化高亮缓存(主窗)

        # 界面刷新去抖器：文本/光标变化都攒到这里，避免在输入过程中
        # 同步改窗口标题和状态栏（那会引起重排重绘并丢字）
        self._界面刷新任务 = QTimer(self)
        self._界面刷新任务.setSingleShot(True)
        self._界面刷新任务.setInterval(30)
        self._界面刷新任务.timeout.connect(self._补记已改)
        self.cursorPositionChanged.connect(self._排队刷新界面)

        # 尊重主窗口的「显示行号」开关
        self._行号隐藏 = not getattr(主窗, "显示行号", True)
        self._缩进线开 = bool(getattr(主窗, "显示缩进线", True))
        if self._行号隐藏:
            self.行号.setVisible(False)
        self._更新行号宽()
        self._当前行变化()


    def _初始化状态(self, 主窗):
        self.文件路径 = None
        # 会话恢复用的延迟装载：先建空编辑器占住标签，切到该标签/保存/运行/
        # 取文本时再读盘，避免启动时同步读取并高亮几十个大文件。
        self._延迟载入路径 = None
        self._延迟载入中 = False
        self._载入中 = False
        self._高亮刷新中 = False
        self.已改 = False
        # 文件的原始编码（由 核.读源码(路径, 返回编码=True) 给出）。
        # 保存时按它写回 —— 以前一律 UTF-8，打开 GBK 文件改一个字再存
        # 就把编码**静默**改掉了，别的老工具打开全是乱码。
        # 新建文档默认 UTF-8。
        self.编码 = "utf-8"
        self.行尾 = "\n"
        # 制表宽从主窗读：设置里改缩进要作用于**已打开**的文档，
        # 以前写死 4，只有新建的文档才拿到新值。
        try:
            self.制表宽 = min(16, max(1, int(getattr(主窗, "制表宽", 4))))
        except (TypeError, ValueError):
            self.制表宽 = 4
        # 输入法组字状态（由 inputMethodEvent 维护）
        self._组字中 = False
        # 当前折起来的块数。0 表示没有折叠 —— 文本变化时据此跳过全文重算。
        self._折叠数 = 0
        # 最近一次文本改动落在哪个字符位置（-1 = 自上次建缓存以来没改过）。
        # 折叠区缓存靠它判断缓存是否还成立，见 折叠区 / _缓存边界。
        self._编辑位置 = -1
        # 代码补全：弹出列表第一次用到才建（见 _建补全层），平时不占资源。
        self._补全开 = bool(getattr(主窗, "自动补全", True))
        self._补全列表 = None
        self._补全前缀 = ""
        self._补全起点 = None
        # **去抖**：自动弹补全要算候选，而候选要遍历全文找定义。
        # 实测 5000 行文档每次按键 34ms、20000 行 140ms —— 每次按键都算
        # 会明显卡手。改成停顿 180ms 后才算（和 大纲 的 220ms 同一模式）。
        self._补全定时器 = QTimer(self)
        self._补全定时器.setSingleShot(True)
        self._补全定时器.setInterval(180)
        self._补全定时器.timeout.connect(self.显示补全)
        # 出错行高亮（运行报错 / 语法检查定位用）：None 表示没有。
        self._错误行 = None
        # 当前行选区与出错行选区必须**共存**：两者都走 setExtraSelections，
        # 各自直接覆盖会把对方冲掉（光标一动错误行高亮就消失）。
        self._错误选区 = []
        self._当前行选区 = None

    def _初始化高亮缓存(self, 主窗):
        self.高亮 = 高亮器(self.document(), 主窗)

        # 大文档高亮分批调度：置文本/换主题时不超过一批的同步染完，
        # 超过的按块分批 rehighlightBlock，让 GUI 线程能处理输入和重绘。
        self._高亮待刷新 = False
        self._高亮块 = 0
        self._高亮总块 = 0
        self._高亮批大小 = 320
        self._高亮定时器 = QTimer(self)
        self._高亮定时器.setSingleShot(False)
        self._高亮定时器.setInterval(1)
        self._高亮定时器.timeout.connect(self._高亮下一批)

        # 文档符号与大纲的文档级缓存（按内容版本失效）：
        # 切换标签、重复请求大纲/补全时直接命中，不再每次全文重扫。
        self._内容版本 = 0
        self._符号缓存版本 = -1
        self._符号缓存 = None
        self._大纲缓存版本 = -1
        self._大纲缓存宽 = None
        self._大纲缓存 = None


    # —— 字体与主题 ——






    # —— 文档级分析缓存 ——





    # —— 设置项（改完立刻生效，不用重启）——





    # —— 代码补全 ——
    #
    # 不依赖语言服务器：候选来自 补全.py 拼的对照表词表 + 当前文档的
    # 核定义/核类/核导入 名字，输入前缀就弹一个 QListWidget。
    # 列表挂在编辑器 viewport 里、设焦点策略 NoFocus —— 按键由
    # _补全_处理按键 统一接管（keyPressEvent 与 eventFilter 两条路都走它），
    # 这样列表弹着的时候上下键/回车/Tab/Esc 都作用在补全上，其余键照常敲字。
    # 输入法组字期间一律收起：中文输入法自己会弹候选窗，两个框并排打架。










    def eventFilter(self, 对象, 事件):
        if 对象 is getattr(self, "_补全列表", None):
            if 事件.type() == QEvent.KeyPress:
                if self._补全_处理按键(事件):
                    事件.accept()
                    return True
                # 其余按键（字符、退格、快捷键）转交给编辑器，绝不留在列表里吞掉
                事件.ignore()
                self.keyPressEvent(事件)
                return True
            if 事件.type() == QEvent.KeyRelease:
                事件.ignore()
                self.keyReleaseEvent(事件)
                return True
        return super().eventFilter(对象, 事件)



    def mousePressEvent(self, 事件):
        # 鼠标点了别处，光标会挪走 —— 候选列表跟着收起，免得住留旧词表
        self.隐藏补全()
        super().mousePressEvent(事件)

    def focusOutEvent(self, 事件):
        self.隐藏补全()
        super().focusOutEvent(事件)

    def hideEvent(self, 事件):
        # 切标签/隐藏编辑器时子控件不会自动收起，必须显式隐藏，
        # 否则切回来时旧的候选弹层会突然冒出来。
        self.隐藏补全()
        # 后台标签不继续跑分批高亮定时器：既省 CPU，也避免多个隐藏文档
        # 的定时器同时抢事件循环；切回来时由主窗调 刷新待刷高亮() 续上。
        定时 = getattr(self, "_高亮定时器", None)
        if 定时 is not None and 定时.isActive():
            self._取消高亮调度()
            self.高亮.挂起 = True
            self._高亮待刷新 = True
        super().hideEvent(事件)


    # —— 出错行高亮 ——





    # —— 代码折叠 ——
    #
    # 折叠两种：
    #
    # 一、冒号块：以冒号结尾、且**下一行缩进更深**的行。
    #   核若 x：            ← 可折叠
    #       核说(x)         ← 被折起来的部分
    #   核说(1)             ← 缩进回到同级，折叠到此为止
    #   核语言里块的开头必然是冒号（半角全角都认），所以判定很直接，
    #   不需要真的做语法分析。
    #
    # 二、跨行括号：一行里开了 ( [ { 却在本行没配平的，整段折起来。
    #   x = [               ← 可折叠
    #       1,              ← 被折起来的部分
    #       2,              ←
    #   ]                   ← 这个收尾行留在外面（见 _算括号区）
    #   以前只认冒号块，于是列表、字典、跨行函数调用这些「没有冒号
    #   但同样占一大片屏幕」的结构完全折不了 —— 而它们在真实代码里
    #   不比函数体少见。PyCharm 两种都折，这里跟上。
    #
    #   注意括号区域的**边界是随内容变的**：在区域内加一个 `[` 会把
    #   收尾行推后。所以它的折叠区每次都要现算，不能像冒号块那样
    #   复用缓存 —— 见 折叠区() 与 _算括号区()。
    #
    # 三、跨行三引号串：一行里开了 """ / ''' 却在本行没关上的，整段折起来。
    #   x = 核"""            ← 可折叠
    #       甲               ← 被折起来的部分
    #       乙               ←
    #   """                  ← 纯收尾行留在外面（见 _算三引号区）
    #
    #   **顺序必须是「冒号块 → 三引号串 → 括号块」**：三引号串里的
    #   括号和冒号都是普通字符。0.2.5 及以前没有这一层，于是
    #   `x = """` 下面单独一行 `(` 会被当成跨行括号块的开头，
    #   折起来之后把后面整段代码藏掉 —— 那是假的折叠区。

    #: 括号字符 → 进/出。全角括号也算 —— 内核用 NFKC 把它们统一成半角，
    #: 编辑器这边必须同一个口径，否则「全角括号能写」的代码却折不了。
    #: 用 规范化单字 做映射，别手写一张表：内核的归一规则是唯一来源。








    @staticmethod
    def 缩进是否不大于(文本, 界, 制表宽=4):
        """这一行的缩进（显示宽度）是否 ≤ 界；**扫到超过 界 就停**。

        与 `缩进数(文本, 制表宽) <= 界` 结果完全一致（同一套宽度口径：
        全角 2、制表符按 制表宽 算、对齐到制表位），但当缩进明显很深时
        不用把整行前导空白数完。

        加它的原因：_算折叠区 对每个候选行都要问一次「你的缩进比块头深吗」。
        缩进 1000 个空格的病态文件里，缩进数 每次都要扫 1000 个字符，
        全部折叠 就是 O(N²·行长) —— 实测 1500 行阶梯文件要 **14 秒**（界面假死）。
        这里只扫到「超过界」为止，深行通常一两个字符就判出来。
        """
        宽 = 0
        制宽 = max(1, int(制表宽 or 4))
        for 字 in 文本:
            if 字 == "\u3000":
                宽 += 2
            elif 字 == "\t":
                # 制表符对齐到下一个制表位（跟 Qt 显示一致）
                宽 += 制宽 - (宽 % 制宽)
            elif 字 == " ":
                宽 += 1
            else:
                return True     # 内容开始，缩进到此结束
            if 宽 > 界:
                return False
        return True

    @staticmethod
    def 缩进是否不大于_快(文本, 界, 制表宽=4):
        """缩进是否不大于 界 —— **按「界」的大小选路**（结果与逐字符版完全一致）。

        两条路各有各的强项，选错了反而更慢：

        | 情况 | 逐字符版 | C 层 lstrip 版 |
        | --- | --- | --- |
        | 界**小**（常见：块头缩进 4~8） | 扫几格就早停 → **极快** | 要扫完整个前缀 → 慢 |
        | 界**大**（接近整行长度） | 要扫完整行 → 慢 | C 层一次量完 → **快** |

        实测（2000 次调用，病态行 = 1000 个前导空格）：
            界=4    逐字符   0.5ms   lstrip 版   5.5ms  ← lstrip 慢 10 倍
            界=1000 逐字符  83.4ms   lstrip 版   7.6ms  ← lstrip 快 11 倍

        `_算折叠区` 传的界是**块头的缩进**（通常 4~8，很小）——
        正是逐字符版最快、lstrip 版最慢的场景。
        所以不能无脑用 lstrip 版，要**按界的大小选**。

        分界的取法：界小的时候，逐字符版最多扫「界+1」个字符就早停，
        远小于行长；界大的时候这个上界就没意义了。
        用「界 + 8」作分界（8 是全角空格折算的富余）——
        界 ≤ 8 走逐字符（最多扫 9 格），否则走 lstrip。
        """
        # 界小 → 逐字符（早停，最多扫 界+1 格）
        if 界 <= 8:
            return 编辑器.缩进是否不大于(文本, 界, 制表宽)
        # 界大 → C 层 lstrip（一次量完整个前缀）
        前长 = len(文本) - len(文本.lstrip(" \t\u3000"))
        if 前长 == 0:
            return True
        if 文本.find("\t", 0, 前长) < 0 and 文本.find("\u3000", 0, 前长) < 0:
            # 纯半角空格缩进：显示宽度 = 字符数
            return 前长 <= 界
        return 编辑器.缩进是否不大于(文本, 界, 制表宽)






















    # —— 行号 ——




    def resizeEvent(self, 事件):
        super().resizeEvent(事件)
        self.隐藏补全()      # 视口大小变了，候选弹层的位置/边界不再准
        self._摆占位层()      # 视口大小变了，占位层要重新摆
        区 = self.contentsRect()
        self.行号.setGeometry(QRect(区.left(), 区.top(), self.行号.宽度, 区.height()))


    # —— 当前行高亮 + 缩进参考线 ——





    def _文本变化(self):
        """文本变了。这里只做最轻的记账，重的 UI 更新一律延后。

        教训：以前在这里同步调 `更新状态栏()` 和 `_刷新标题()`，
        它们会改状态栏文字和窗口标题，引起重排重绘并重入事件循环；
        连续快速输入（尤其配合输入法）时会丢字，用户看到的就是「吞字」。
        现在改成去抖：无论触发多少次，只在一个事件循环之后做一次。
        """
        if getattr(self, "_载入中", False) or getattr(self, "_高亮刷新中", False):
            return
        # 内容版本递增：符号/大纲缓存按它失效；普通输入后符号缓存等到
        # 真正被请求时再重算，不会在每次按键同步扫全文。
        self._内容版本 = getattr(self, "_内容版本", 0) + 1
        # 如果大文档的分批高亮还在进行：后续批次继续，用户改过的块
        # 由 Qt 实时重染；若改动落在已扫描区之前，从改动前一块起重扫。
        if getattr(self, "_高亮定时器", None) is not None and self._高亮定时器.isActive():
            self.高亮.挂起 = False
            try:
                self._高亮总块 = self.document().blockCount()
            except RuntimeError:
                pass
            if getattr(self, "_高亮块", 0) > self.textCursor().blockNumber():
                self._高亮块 = max(0, self.textCursor().blockNumber() - 1)
        # 用户一改内容，之前标出的出错行位置就不可信了，先撤掉高亮
        if getattr(self, "_错误行", None) is not None:
            self.清除错误行()
        # 记下这次改动落在哪儿：折叠区缓存靠它判断「还管不管用」。
        # 拿不到就别用缓存（_缓存边界 会一律判失效），宁慢不错。
        游 = self.textCursor()
        self._编辑位置 = min(游.position(), 游.anchor())
        # 同时记住「改在哪一块」：_串态表 靠它做增量重算 ——
        # 这一块之前的行状态不会变，只需要从它所在块的前一块往后重扫。
        #
        # 仅仅记下 `_编辑块` 是不够的：`_串态表` 以前每被调用一次就无条件
        # 重扫一遍，而 全部折叠 会对每一块都调它一次（P1-3，O(n²)）。
        # 现在必须显式标脏，扫完一趟就把脏标记清掉，重复调用才真正命中缓存。
        self._编辑块 = 游.blockNumber()
        self._串态标脏(self._编辑块)
        # 有折叠时才重算可见性：折叠标记挂在块上，
        # 编辑之后块的相对关系会变（缩进改了、冒号删了），
        # 必须重新算一遍「哪些块该藏起来」。没有折叠就完全跳过 ——
        # 否则每敲一个字都要走一遍全文。
        #
        # 这里刻意**不做去抖**：折叠范围已经缓存在块上，落在改动之外
        # 的区域不会重算，实测 500/2000/8000 行分别是 0.4/2.4/7.1ms，
        # 直接同步算完全可以接受；去抖反而会让「删掉冒号后区域该展开」
        # 这类变化延迟一拍才生效。
        if getattr(self, "_折叠数", 0):
            self.应用折叠()
            self.行号.update()
        # **只有文档真的被改过才算「已改」**。
        #
        # 以前这里无条件 `self.已改 = True`。而 contentsChanged 并不只在
        # 用户打字时发：`高亮.rehighlight()`（切换「自动语法高亮」）、
        # 改制表宽、换主题都会让它发一次。于是「在设置里关掉语法高亮」
        # 会把**所有打开的文档**标成已修改：
        #   · 标题栏冒出一堆 ●；
        #   · 关窗口/关标签时挨个问「要保存吗」；
        #   · 自动保存流程还会把这些没动过的文件重新写一遍。
        # QTextDocument 自己分得清「内容变了」和「只是重新排版」——
        # 用它的 isModified() 当依据。
        #
        # **两边都要跟**（0.2.9 补）：以前只处理「变脏」，不管「变干净」。
        # 用户按 Ctrl+Z 撤销回保存时的样子，document 的 modified 位会被
        # Qt 复位成 False，可标签上的 ● 和关闭时的「要保存吗」还在 ——
        # 明明回到了存盘状态，程序却坚称有未保存改动。
        # 保存/打开都会 setModified(False)，所以这里的双向同步不会打架。
        脏 = self.document().isModified()
        if 脏 and not self.已改:
            self.已改 = True
            self.主窗.刷新标签(self)
        elif not 脏 and self.已改:
            self.已改 = False
            self.主窗.刷新标签(self)
            # 标题栏（● / 无 ●）**不在这里同步改**：setWindowTitle 会取消
            # Windows 输入法的组字，这里是 contentsChanged 的最内层回调。
            # 下面那句 任务.start(30) 会把 _补记已改 排到事件循环之后，
            # 由它统一刷标题与状态栏（见 _补记已改 的说明）。
        # 去抖调度（_排重界面刷新 由编辑器构造时创建）
        任务 = getattr(self, "_界面刷新任务", None)
        if 任务 is not None:
            任务.start(30)

    def _补记已改(self):
        """延后执行的界面刷新：标题栏 ● 与状态栏行列。

        关键：输入法正在组字时绝不刷窗口标题。
        Windows 上 `setWindowTitle` 会取消 IME 组字 —— 用户飞快打拼音、
        组字还没上屏时，定时器一改标题，正在输入的组字就被取消了，
        表现就是「每行都会吞字」。组字中就把这次刷新推迟再来。
        """
        if getattr(self, "_载入中", False):
            return
        if self._输入法组字中():
            任务 = getattr(self, "_界面刷新任务", None)
            if 任务 is not None:
                任务.start(120)
            return
        if self.主窗.当前 is self:
            self.主窗._刷新标题()
        self.主窗.更新状态栏()

    def paintEvent(self, 事件):
        super().paintEvent(事件)
        # 占位提示由覆盖层 QLabel 负责，这里不画
        # （在 paintEvent 里画会被 Qt 后续重绘盖掉，见 _画占位提示）
        self._补当前行边()
        # 用本地缓存，不直接读主窗：设置对话框里切线时主窗可能还没同步，
        # 而且每次重绘都读一次属性、勾选框关掉后要等下一帧才生效。
        if getattr(self, "_缩进线开", getattr(self.主窗, "显示缩进线", True)):
            self._画缩进线()






    def _画缩进线(self):
        """按行画缩进参考线。

        PyCharm 的做法：只在这一行**有缩进**时，于对应缩进层级画一小段竖线；
        空行、无缩进的行都不画。

        只画「外层」层级，不画这一行自己那一级：第 8 行缩进 4 个空格
        （1 级），线画在 x=16，而正文从 x=19 开始 —— 两者只差 3px，
        看起来就像「数字们」前面多了一个竖线字符（用户报过像多出个符号）。
        改成 range(1, 级) 之后，1 级缩进的行不再画线，2 级才在 1 级处画一条，
        和 PyCharm / VS Code 一致。
        """
        色 = self.主窗.主题
        绘 = QPainter(self.viewport())
        绘.setPen(QPen(QColor(色["缩进线"]), 1))
        字宽 = self.fontMetrics().horizontalAdvance(" ")
        宽 = 字宽 * self.制表宽
        if 宽 <= 0:
            return
        偏移 = int(self.contentOffset().x())
        可见底 = self.viewport().height()
        制表宽 = self.制表宽

        块 = self.firstVisibleBlock()
        while 块.isValid():
            矩形 = self.blockBoundingGeometry(块).translated(self.contentOffset())
            顶 = int(矩形.top())
            if 顶 > 可见底:
                break
            高 = int(矩形.height())
            # 折叠起来的块高度为 0，而且它不是「这一行有内容但被藏起来」，
            # 而是整块不占位。以前这里不判可见性，于是：
            #   · 折叠区内部的每一行都在它的顶边位置画一条 0 高的线
            #     （看不见，但白白走一遍循环）；
            #   · 更明显的是收尾行（折叠区外、高度正常的那一行）会继承
            #     前面几十行叠出来的位置偏移，竖线被画在错误的高度上 ——
            #     用户看到的是「折起来之后，下面一行莫名多出一道竖线」。
            # 判 isVisible() 直接跳过被藏起来的块，顺带省掉它们的绘制成本。
            if 块.isVisible() and 顶 + 高 >= 0:
                文 = 块.text()
                if 文.strip():
                    # 这行有几级缩进，就在它**外面**的层级画线。
                    # 缩进口径统一走 行首列数（见那里的说明）。
                    列 = self.行首列数(文, 制表宽)
                    级 = 列 // 制表宽
                    for i in range(1, 级):
                        x = 偏移 + 宽 * i
                        if x >= self.viewport().width():
                            break
                        绘.drawLine(x, 顶, x, 顶 + 高)
            块 = 块.next()


    # —— 键盘行为 ——

    def inputMethodEvent(self, 事件):
        """跟踪输入法组字状态。

        之前用 `QGuiApplication.inputMethod().isVisible()` 判断，但那个接口
        在 Windows 上并不可靠（实测始终 False），导致「输入法组字中要放行」
        的守卫从未生效：用户打拼音时按到 `'` `"` 被自动配对截走，
        输入法收不到按键，正在组的那段就没了 —— 就是「吞字」。
        这里自己记账：有 preedit 就是组字中，提交或清空就结束。
        """
        预编辑 = 事件.preeditString() if 事件 is not None else ""
        self._组字中 = bool(预编辑)
        super().inputMethodEvent(事件)
        # 组字中收起补全（别跟输入法自己的候选窗打架）；上屏后再按前缀弹
        if not self._组字中 and getattr(self, "_补全开", True):
            # 上屏后同样走排队：一次上屏可能带进多个字，
            # 立即算候选一样会在大文档上卡一下。
            self._补全_排队刷新()
        elif self._组字中:
            self.隐藏补全()

    def _输入法组字中(self):
        """是否正在用输入法组字（自己记账，不依赖平台接口）。"""
        return bool(getattr(self, "_组字中", False))

    # 自动配对要放行的修饰键。Shift 必须放行：
    # 真实键盘上 ( ) { } " 全都要按住 Shift 才打得出来，
    # 事件.modifiers() 必然带着 ShiftModifier，若一律不给配对
    # 这几个符号的配对就整个失效（0.0.8 使用 301a395 引入的回归）。
    # Ctrl / Alt / Meta 组合仍然要让路给快捷键。
    #
    # 这里特意**用整数做位运算**，不用 `事件.modifiers() & ~Qt.ShiftModifier`：
    # PySide6 的 Qt.KeyboardModifier 只声明了老的那几位
    # （位掩码 0x1FFFFFF），而 ControlModifier = 0x4000000 在掩码之外，
    # 于是 `~Qt.ShiftModifier` 取不到 Ctrl 那一位 —— 实测
    # Ctrl+( 仍然会被自动配对，正是要防的情况。转成 int 就没这问题。
    配对放行修饰 = int(Qt.ShiftModifier.value)

    def _无配对外修饰(self, 事件: QKeyEvent):
        """除了 Shift 之外没按别的修饰键 —— 才由本类处理这次按键。"""
        return not (int(事件.modifiers().value) & ~self.配对放行修饰)

    配对表 = {
        "(": ")", "[": "]", "{": "}", "'": "'", '"': '"',
        "（": "）", "【": "】", "｛": "｝",
        # 「」是核语言自己的字符串定界符（核.扫描行 认它），
        # 别的括号都配对了，唯独它不配 —— 打 「你好」 时右半边要自己敲。
        "「": "」",
    }

    #: 自动配对插入的「右半边」在字符格式上的标记键。
    #:
    #: 为什么用字符格式而不是记位置：位置会被后续编辑推移，
    #: 自己维护一套偏移表迟早对不上。字符格式跟着字符走，Qt 负责搬移。
    _配对标记 = QTextFormat.UserProperty + 0x5A17

    def _在串或注释里(self, 游=None):
        """光标是不是落在字符串或注释内部（P1-12）。

        在里面就不该做自动配对：`甲 = "abc"` 光标停在开头引号后面时
        再按一个双引号，以前会配出一对引号、把单个字符串变成**三引号串**
        —— 一个合法但完全不是用户想要的写法。注释里同理，插一对括号纯属捣乱。

        **一个例外**：光标正好夹在一对**空串**之间（刚由自动配对生成
        `''`／`""`，光标在中间）时仍然允许配对。那是「刚打开一个字符串」
        的状态，此时再按引号应当再来一对、而不是只塞一个字符 ——
        回归里的 `ab'"'` 用例就是这么断言的，也确实更合手。
        """
        游 = 游 or self.textCursor()
        块 = 游.block()
        块文 = 块.text()
        串区, 注释起, 未闭合 = 核.扫描行(块文, self._起始串(块))
        列 = self._码点列(块文, 游.positionInBlock())
        if 注释起 is not None and 注释起 >= 0 and 列 >= 注释起:
            return True
        for 起, 止 in 串区:
            if 起 <= 列 < 止:
                # 空串例外：起+1 == 列 == 止-1 表示这对引号之间什么都没有
                if 列 == 起 + 1 and 止 == 列 + 1:
                    return False
                return True
        # 三引号串的续行：整行区间是 [0, len)，但「行尾」列号 == len 时
        # 上面的左闭右开区间不含它；空行 [0,0) 也一样。这一列仍在换行符
        # 之前，属于字符串内容，不能自动配对（否则把串悄悄改成别的）。
        if (列 == len(块文) and 未闭合 is not None and 串区
                and 串区[-1][1] == len(块文) and 串区[-1][0] <= 列):
            return True
        return False

    def _右字符是自动配对的(self, 游):
        """判「光标右边那个字符是编辑器自己插的配对另一半」。

        退格时**只有**确认这一对是编辑器插的，才把两个字符一起删掉。
        以前无条件删：`甲 = "a""b"` 两个引号之间按退格会把两边都删掉，
        变成 `甲 = "ab"` —— 用户什么也没想改，两个字符串却被合并了。
        """
        探 = QTextCursor(self.document())
        探.setPosition(游.position())
        探.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor)
        if not 探.hasSelection():
            return False
        return 探.charFormat().property(self._配对标记) == 1

    def _插入行中缩进(self):
        """行中按 Tab：在光标处补到下一个制表位，**不整行缩进**（P1-12）。

        以前 Tab 一律走 _缩进选中行：光标停在 `甲 = 1` 的第 2 列按 Tab，
        整行被推到 `    甲 = 1`，缩进加在了行首、光标跳到 6 ——
        用户想要的是「在这里空一格」，得到的是整行位移。
        """
        游 = self.textCursor()
        宽 = max(1, int(getattr(self, "制表宽", 4) or 4))
        # 按**显示列**算，不是字符个数：
        #   · 行首有制表符时，一个 \t 占的是「到下一个制表位」那么多列；
        #   · 中文/全角字符在等宽字体里占两列。
        # 以前直接用 positionInBlock()（字符数），`甲 = 1` 后面按 Tab
        # 补出来的空格数对不齐，中文越多歪得越明显。
        列 = 0
        行文 = 游.block().text()
        for 字 in 行文[:self._码点列(行文, 游.positionInBlock())]:
            if 字 == "\t":
                列 += 宽 - (列 % 宽)
            else:
                列 += 2 if unicodedata.east_asian_width(字) in ("W", "F") else 1
        补 = 宽 - (列 % 宽)
        游.insertText(" " * 补)
        self.setTextCursor(游)

    def keyPressEvent(self, 事件: QKeyEvent):
        键 = 事件.key()
        文本 = 事件.text()

        # 补全列表开着时先让补全处理上下选/回车/Tab/Esc（列表是编辑器
        # 视口内的子控件，键盘事件本就走这里；事件过滤器只作兜底）
        if self._补全_处理按键(事件):
            事件.accept()
            return
        # Ctrl+Space 手动弹出补全：前缀为空也能列（词表前 40 个）
        if 键 == Qt.Key_Space and (
            int(事件.modifiers().value) & int(Qt.ControlModifier.value)
        ):
            self.显示补全(强制=True)
            事件.accept()
            return

        if 键 in (Qt.Key_Return, Qt.Key_Enter):
            self.隐藏补全()
            self._自动缩进(事件)
            return
        if 键 == Qt.Key_Tab:
            # 有选区 → 整块缩进（原来的行为）；行首 → 整行缩进；
            # 行中且无选区 → 只在光标处补空格。
            self.隐藏补全()
            游 = self.textCursor()
            if 游.hasSelection() or 游.positionInBlock() == 0:
                self._缩进选中行(1)
            else:
                self._插入行中缩进()
            return
        if 键 == Qt.Key_Backtab:
            self.隐藏补全()
            self._缩进选中行(-1)
            return
        # 自动配对括号与引号。
        # 中文输入法正在组字时一律让路：IME 用 ' 和 " 触发中文标点，
        # 若这里抢先生成一对英文引号并 return，输入法就收不到这次按键，
        # 用户会觉得「标点被吞了、打不出来」。
        组字中 = self._输入法组字中()
        # 在字符串 / 注释里不做**插入配对**：插进去的那一半只是多出来的字符，
        # 还会把本来正确的引号结构改成三引号串（P1-12）。
        #
        # 注意只禁「插入」，不禁「跳过已有的右半边」—— 后者只是移光标、
        # 不产生任何字符，禁掉的话正常打 `核说("你好")` 收尾时会多插一个引号。
        在串里 = (not 组字中) and self._在串或注释里()
        # 「右邻已经是配对的另一半」时直接跳过，不再插一对。
        #
        # 这一步必须排在自动配对**之前**，而且对引号同样适用。
        # 以前引号不在这里处理：引号既是配对表的键又是值，
        # 所以按 '"' 时先命中上面的自动配对分支、插出一对 ""，
        # 用户再按 '"' 收尾时又插一对 —— 打 核说("中文") 出来是
        # 核说("中文")"")，凭空多三个字符。
        if 文本 and 文本 in self.配对表 and not 组字中 and self._无配对外修饰(事件):
            游 = self.textCursor()
            if not 游.hasSelection():
                行文 = 游.block().text()
                位 = self._码点列(行文, 游.positionInBlock())
                if 行文[位:位 + 1] == self.配对表[文本]:
                    # 右边就是配对的那一半 —— 光标移过去即可
                    self.隐藏补全()
                    游.movePosition(QTextCursor.Right)
                    self.setTextCursor(游)
                    return
        # 输入右括号时，若紧邻的正是它，直接跳过（不重复插入）
        if 文本 and 文本 in self.配对表.values() and not 组字中 and self._无配对外修饰(事件):
            游 = self.textCursor()
            if not 游.hasSelection():
                行文 = 游.block().text()
                位 = self._码点列(行文, 游.positionInBlock())
                if 行文[位:位 + 1] == 文本:
                    self.隐藏补全()
                    游.movePosition(QTextCursor.Right)
                    self.setTextCursor(游)
                    return
        if 文本 in self.配对表 and self._无配对外修饰(事件) and not 组字中 and not 在串里:
            self.隐藏补全()
            self._自动配对(文本, self.配对表[文本])
            return
        if 组字中 and 文本 in self.配对表:
            # 组字期间这类按键交给输入法决定（它会把 ' 变成 ’ 之类），
            # 自己不能再插一个字符，否则上屏后多出个引号。
            事件.accept()
            return
        # 按退格删除成对符号时，把另一半也删掉 —— 但**只限编辑器自己插的**
        # 那一半（P1-12），否则会把用户自己写的两个相邻字符串吃掉一半。
        if 键 == Qt.Key_Backspace and not self._在串或注释里():
            游 = self.textCursor()
            if not 游.hasSelection():
                行 = 游.block().text()
                列 = self._码点列(行, 游.positionInBlock())
                if 列 > 0 and 列 < len(行):
                    左 = 行[列 - 1]
                    右 = 行[列]
                    if self.配对表.get(左) == 右 and self._右字符是自动配对的(游):
                        # 用文档游标删掉这两个字符，位置从「列-1」到「列+1」
                        self.隐藏补全()
                        起 = 游.position() - 1
                        止 = 游.position() + 1
                        删 = QTextCursor(self.document())
                        删.setPosition(起)
                        删.setPosition(止, QTextCursor.KeepAnchor)
                        删.removeSelectedText()
                        return
        super().keyPressEvent(事件)
        # 普通字符/退格敲完，按新前缀刷新或收起候选列表
        self._补全_按键后刷新(事件)

    def wheelEvent(self, 事件):
        """Ctrl+滚轮 缩放字号（编辑器通用操作）。"""
        # 滚动或缩放后光标矩形位置会变，候选弹层的屏幕位置就不准了，先收起
        self.隐藏补全()
        # 只认**纵向**滚动：横向滚轮 / 触控板的纯横向手势 angleDelta().y()
        # 为 0，若按「非正即负」处理会被当成放大缩小，一横划字号就变了。
        纵 = 事件.angleDelta().y() or 事件.pixelDelta().y()
        if 纵 and (事件.modifiers() & Qt.ControlModifier):
            差 = 1 if 纵 > 0 else -1
            self.主窗.改字号(差)
            事件.accept()
            return
        super().wheelEvent(事件)


    def _自动缩进(self, 事件):
        """回车时保持缩进；若上一行以冒号结尾再缩进一级。

        实测 QPlainTextEdit 的原生回车**不会**继承上一行缩进（第 2 行是空的），
        所以要自己补完整的缩进量，而不是只补差额。

        判定块开头用 是块开头 —— 与折叠用的是同一个方法。
        以前这里自己写 rstrip().endswith(":")，不剥行尾注释，
        于是「核若 对： 核核 说明」后回车不缩进，而同一行却能折叠：
        同一个「块开头」两处口径不一致，用户看到的是莫名其妙的行为。

        **缩进前缀要逐字符照抄，不能按长度重造**（0.2.7 修）：
        以前是算一个「缩进字符数」再拼等量半角空格，
        于是用全角空格（U+3000）缩进的行 —— 中文输入法下很容易打出来 ——
        回车后缩进会变成同等**个数的半角空格，视觉宽度直接减半**，
        看起来像缩进被吃掉了一截。现在直接复用上一行的原始前缀。
        """
        光标 = self.textCursor()
        整行 = 光标.block().text()
        行文 = 整行[: self._码点列(整行, 光标.positionInBlock())]
        # 前缀 = 这一行开头连续的空白字符（半角空格 / 制表符 / 全角空格），
        # 原样保留：半角还是半角、全角还是全角、制表符还是制表符。
        前缀 = 行文[: len(行文) - len(行文.lstrip(" \t\u3000"))]
        # 块开头判定要带上「这一块开头是不是已经在三引号串里」（P1-11）：
        # 字符串内部的行不是代码，不该在回车时多缩一级。
        额外 = (
            " " * self.制表宽
            if self.是块开头(行文, self._起始串(光标.block()))
            else ""
        )
        缩进 = 前缀 + 额外
        super().keyPressEvent(事件)
        if 缩进:
            游 = self.textCursor()
            游.insertText(缩进)
            self.setTextCursor(游)


    # —— 注释切换 ——

    #: 认得的注释前缀。核语言用「核核 」，英文「#」也照样能用（见 说明.md），
    #: 所以切换注释两种都要认 —— 以前只认「核核 」，
    #: 英文 # 注释行永远被当成「没注释」，在混排文件里行为不一致。
    注释前缀 = ("核核 ", "#", "# ")




    # —— 查找 ——






    # —— 文件 ——




# 需要 QTextDocument 用于查找旗标
# 拆分后的职责方法以显式类属性挂回编辑器：公开入口与测试打桩点保持不变。
from 编辑器补全 import 补全助手  # noqa: E402
from 编辑器折叠 import 折叠助手  # noqa: E402
from 编辑器绘制 import 绘制助手  # noqa: E402
from 编辑器编辑 import 编辑助手  # noqa: E402


def _挂载编辑方法(目标, 来源, 名列表):
    for _名 in 名列表:
        setattr(目标, _名, 来源.__dict__[_名])


_挂载编辑方法(编辑器, 补全助手, [
    "_码点列",
    "_UTF16宽",
    "_建补全层",
    "设自动补全",
    "隐藏补全",
    "_补全可见",
    "显示补全",
    "接受补全",
    "_补全_处理按键",
    "_补全_按键后刷新",
    "_补全_排队刷新",
])

_挂载编辑方法(编辑器, 折叠助手, [
    "_括号方向",
    "_本行括号净值",
    "_起始串",
    "_串态标脏",
    "_串态表",
    "缩进数",
    "是块开头",
    "折叠区",
    "_三引号区",
    "_算三引号区",
    "_冒号块区",
    "_算括号区",
    "_是纯收尾行",
    "_缓存边界",
    "_算折叠区",
    "可折叠",
    "_数据",
    "已折叠",
    "切换折叠",
    "移出折叠区",
    "全部展开",
    "全部折叠",
    "应用折叠",
    "_文档重排",
    "_块在y",
    "_更新行号宽",
    "重设行号边距",
    "_更新行号区",
    "当前行号",
    "_当前行变化",
    "_展开光标处的折叠",
    "_展开含此块的折叠",
    "_挪到可见块",
])

_挂载编辑方法(编辑器, 绘制助手, [
    "_排队刷新界面",
    "设置字体",
    "_取消高亮调度",
    "_安排全文高亮",
    "_高亮下一批",
    "刷新待刷高亮",
    "符号名们",
    "大纲条目",
    "换主题",
    "应用设置",
    "设行号",
    "设制表宽",
    "设缩进线",
    "设自动高亮",
    "标出错行",
    "_刷新额外选区",
    "清除错误行",
    "_应用错误选区",
    "_建占位层",
    "_摆占位层",
    "_刷新占位",
    "_画占位提示",
    "_补当前行边",
    "行首列数",
    "_标出字符串的块",
])

_挂载编辑方法(编辑器, 编辑助手, [
    "_取注释前缀",
    "切换注释",
    "查找下一个",
    "替换当前",
    "全部替换",
    "跳到行",
    "当前行列",
    "取文本",
    "置文本",
    "释放资源",
    "_缩进选中行",
    "_自动配对",
])

# -*- coding: utf-8 -*-
"""编辑器补全助手：补全候选层、显示/接受补全、按键处理与码点列换算。"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QListWidget

import 补全
from 异常边界 import 可恢复异常


class 补全助手:
    """编辑器补全助手：补全候选层、显示/接受补全、按键处理与码点列换算。"""

    @staticmethod
    def _码点列(文本, 列):
        """把 QTextCursor.positionInBlock() 的 UTF-16 列换成 Python 字符串下标。

        Qt 的块内列号按 UTF-16 代码单元计，emoji 和 CJK 扩展区汉字（如
        😀、𠀀）算 2；Python 字符串下标按码点算，算 1。直接拿
        positionInBlock() 去切 block().text()，光标前只要有一个这类字符，
        前缀、配对、缩进、注释/字符串判定都会整体错位。
        """
        try:
            目标 = max(0, int(列 or 0))
        except (TypeError, ValueError):
            return 0
        单元 = 0
        for 序, 字 in enumerate(文本):
            if 单元 >= 目标:
                return 序
            单元 += 2 if ord(字) > 0xFFFF else 1
        return len(文本)


    @staticmethod
    def _UTF16宽(文本):
        """字符串在 Qt 光标坐标系里占多少个 UTF-16 代码单元。"""
        return sum(2 if ord(字) > 0xFFFF else 1 for 字 in (文本 or ""))


    def _建补全层(self):
        if getattr(self, "_补全列表", None) is not None:
            return self._补全列表
        # 挂在 viewport 里的普通子控件，不用 Qt.Popup 顶层窗口：
        # Qt.Popup 会抢走整个键盘抓取（真实 Windows 平台实测），弹层打开后
        # 后续字符、退格、输入法组字全被列表吞掉，字打不进去；挂在子控件里
        # 焦点和输入法始终留在编辑器，点编辑器也会正常落光标并收起列表。
        表 = QListWidget(self.viewport())
        表.setObjectName("补全列表")
        表.setFocusPolicy(Qt.NoFocus)
        表.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        表.setUniformItemSizes(True)
        表.setCursor(Qt.PointingHandCursor)
        表.installEventFilter(self)
        表.itemClicked.connect(lambda 项: self.接受补全(项.text()))
        表.hide()
        self._补全列表 = 表
        return 表


    def 设自动补全(self, 开):
        self._补全开 = bool(开)
        if not self._补全开:
            self.隐藏补全()


    def 隐藏补全(self):
        # **停掉排队的刷新** —— 否则「打字 → 排队 → 按 Esc 收起 →
        # 180ms 后定时器照样触发 → 候选又弹出来」。
        定时 = getattr(self, "_补全定时器", None)
        if 定时 is not None:
            定时.stop()
        列表 = getattr(self, "_补全列表", None)
        if 列表 is not None:
            try:
                列表.hide()
            except RuntimeError:
                pass
        self._补全前缀 = ""
        self._补全起点 = None


    def _补全可见(self):
        列表 = getattr(self, "_补全列表", None)
        if 列表 is None:
            return False
        try:
            # 子控件的 isVisible() 还要求父窗口已显示；测试/构造期主窗未 show
            # 时列表逻辑上已经弹出，用 isHidden() 表示「没有主动收起」。
            return not 列表.isHidden()
        except RuntimeError:
            return False


    def 显示补全(self, 强制=False):
        """按光标前的前缀刷新候选列表；没有候选就收起。

        `强制=True`（Ctrl+Space）时前缀为空也列出词表前几十个，
        并且不受「在字符串/注释里不弹」的限制。自动弹出开关关闭时，
        手动强制呼出仍然可用（设置项文案就是「输入时弹出…Ctrl+Space 手动呼出」）。
        """
        # 手动呼出（或别的路径直接调进来）时，之前排队的自动刷新已经过时：
        # 不取消的话，它 180ms 后会在新光标位置重新判定，例如空前缀的手动
        # 弹层会被那次非强制刷新当成「无前缀」立刻收掉。
        定时 = getattr(self, "_补全定时器", None)
        if 定时 is not None:
            定时.stop()
        if self.isReadOnly() or (not 强制 and not getattr(self, "_补全开", True)):
            self.隐藏补全()
            return
        if self._输入法组字中():
            return
        游 = self.textCursor()
        if 游.hasSelection():
            self.隐藏补全()
            return
        if not 强制 and self._在串或注释里(游):
            self.隐藏补全()
            return
        行文 = 游.block().text()
        列 = self._码点列(行文, 游.positionInBlock())
        前缀, _ = 补全.取前缀(行文, 列)
        if not 前缀 and not 强制:
            self.隐藏补全()
            return
        定义 = getattr(self, "_符号缓存", None)
        版本 = getattr(self, "_内容版本", 0)
        if getattr(self, "_符号缓存版本", -1) != 版本 or 定义 is None:
            try:
                定义 = self.符号名们()
            except 可恢复异常 as e:  # noqa: BLE001 - 缓存计算出错时回退旧路径，不能拖垮补全
                try:
                    import 错误记录
                    错误记录.记录("编辑器符号补全", e)
                except 可恢复异常:  # noqa: BLE001
                    pass
                定义 = None
        if 定义 is not None:
            候选 = 补全.候选("", 前缀, getattr(self.主窗, "内核", None), 定义=定义)
        else:
            候选 = 补全.候选(self.toPlainText(), 前缀, getattr(self.主窗, "内核", None))
        if not 候选:
            self.隐藏补全()
            return
        列表 = self._建补全层()
        列表.clear()
        列表.addItems(候选)
        # 用列表自己的字体度量和显式行高：高分屏下列表默认项高会被样式撑到
        # 30+ px，按编辑器单行高度算出来的弹层只能露出 4–5 项并出现滚动条。
        列表.ensurePolished()
        度量 = 列表.fontMetrics()
        行高 = max(22, 度量.height() + 8)
        for 序 in range(列表.count()):
            列表.item(序).setSizeHint(QSize(0, 行高))
        列表.setCurrentRow(0)
        self._补全前缀 = 前缀
        self._补全起点 = 游.position() - self._UTF16宽(前缀)
        # 宽度按最长候选估算（中文按一个汉字 ≈ 2 个拉丁字符宽），夹在 140–360
        宽 = 0
        for 词 in 候选[:20]:
            宽 = max(宽, 度量.horizontalAdvance(词) + sum(
                1 for 字 in 词 if ord(字) > 127
            ) * 度量.horizontalAdvance(" "))
        视 = self.viewport().rect()
        # 超过 8 项还要给右侧滚动条留位置，不然最长的词会被滚动条压住
        滚动余量 = 14 if len(候选) > 8 else 0
        宽 = max(140, min(360, 宽 + 32 + 滚动余量))
        高 = min(8, len(候选)) * 行高 + 10
        if 视.width() > 0:
            宽 = min(宽, max(60, 视.width() - 2))
        if 视.height() > 0:
            高 = min(高, max(22, 视.height() - 2))
        列表.setFixedWidth(宽)
        列表.setFixedHeight(高)
        # 子控件坐标就是 viewport 坐标；下方放不下时翻到光标上方，
        # 再夹进视口范围，免得弹层被裁掉或盖出编辑区。
        基 = self.cursorRect()
        x = max(0, min(基.left(), max(0, 视.width() - 宽)))
        y = 基.bottom() + 2
        if y + 高 > 视.height():
            y = 基.top() - 高 - 2
        y = max(0, min(y, max(0, 视.height() - 高)))
        列表.move(x, y)
        列表.show()
        列表.raise_()


    def 接受补全(self, 词=None):
        """把当前前缀替换为选中的候选词（默认取列表当前项）。"""
        列表 = getattr(self, "_补全列表", None)
        if 词 is None:
            if 列表 is None:
                return False
            项 = 列表.currentItem()
            if 项 is None:
                return False
            词 = 项.text()
        if not 词:
            return False
        游 = self.textCursor()
        if 游.hasSelection():
            self.隐藏补全()
            return False
        前缀 = getattr(self, "_补全前缀", "")
        起点 = getattr(self, "_补全起点", None)
        if 起点 is None or 游.position() - self._UTF16宽(前缀) != 起点:
            # 列表弹出后光标又动过（极少见）：按当前位置重算，宁可不补也不错位
            行文 = 游.block().text()
            前缀, _ = 补全.取前缀(行文, self._码点列(行文, 游.positionInBlock()))
            起点 = 游.position() - self._UTF16宽(前缀)
        终点 = 游.position()
        游.beginEditBlock()
        游.setPosition(起点)
        游.setPosition(终点, QTextCursor.KeepAnchor)
        游.insertText(词)
        游.endEditBlock()
        self.setTextCursor(游)
        self.隐藏补全()
        return True


    def _补全_处理按键(self, 事件):
        """候选列表开着时的按键：上下选、回车/Tab 上屏、Esc 关。

        `QKeyEvent` 和列表上的事件过滤器共用这一份判断 ——
        列表已是编辑器视口里的子控件，正常按键直接进编辑器；事件过滤器
        作为兜底：列表若被程序化聚焦/直接收到按键，也先走这份判断，其余键转发回编辑器。
        """
        if not self._补全可见():
            return False
        键 = 事件.key()
        if 键 in (Qt.Key_Down, Qt.Key_Up):
            列表 = self._补全列表
            n = 列表.count()
            if n:
                当前 = 列表.currentRow()
                方向 = 1 if 键 == Qt.Key_Down else -1
                列表.setCurrentRow((当前 + 方向) % n)
            return True
        if 键 in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self.接受补全()
            return True
        if 键 == Qt.Key_Escape:
            self.隐藏补全()
            return True
        if 键 in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End,
                  Qt.Key_PageUp, Qt.Key_PageDown):
            # 光标离开当前词：收起，键本身交回编辑器照常移动光标
            self.隐藏补全()
            return False
        return False


    def _补全_按键后刷新(self, 事件):
        """普通按键走完默认处理后，按敲下的字符决定排队刷新还是收起候选。

        **不在这里立即算候选** —— 候选要遍历全文找定义，
        5000 行文档一次 34ms、20000 行 140ms，每次按键都算会明显卡手。
        改成 `_补全_排队刷新()`，停顿 180ms 后才真正计算。

        非词字符（空格、括号、标点）仍然**立即收起** —— 那是纯 UI 操作，
        不涉及遍历，收得越及时越好。
        """
        if not getattr(self, "_补全开", True):
            # 自动补全关着时也可以用 Ctrl+Space 手动呼出；之后再敲字或退格，
            # 选手动弹层里还是旧前缀的候选，必须收起。
            self.隐藏补全()
            return
        键 = 事件.key()
        文本 = 事件.text()
        if 键 == Qt.Key_Backspace or (文本 and all(补全.是词字符(字) for 字 in 文本)):
            # 先把旧候选收起再排队：新字符已经进了编辑区，但候选还没按新前缀
            # 重算；这段窗口里若留着旧弹层，按回车会把旧候选顶到新前缀上。
            self.隐藏补全()
            self._补全_排队刷新()
        else:
            self.隐藏补全()


    def _补全_排队刷新(self):
        """停顿 180ms 后再算候选；连续打字只算最后一次。"""
        定时 = getattr(self, "_补全定时器", None)
        if 定时 is not None:
            定时.start()

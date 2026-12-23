# -*- coding: utf-8 -*-
"""编辑器绘制助手：字体主题与设置、分批高亮调度、错误行与占位提示绘制、行首列数。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QTextCursor, QTextFormat
from PySide6.QtWidgets import QTextEdit

import 语法扫描
from 编辑器部件 import 挑等宽字体


class 绘制助手:
    """编辑器绘制助手：字体主题与设置、分批高亮调度、错误行与占位提示绘制、行首列数。"""

    def _排队刷新界面(self, *_):
        """光标动了也走同一个去抖器（不直接刷 UI）。"""
        任务 = getattr(self, "_界面刷新任务", None)
        if 任务 is not None:
            任务.start(30)


    def 设置字体(self, 字号=None):
        self.字号 = 字号 or getattr(self.主窗, "字号", 12)
        字体 = QFont(挑等宽字体(), self.字号)
        字体.setStyleHint(QFont.Monospace)
        self.setFont(字体)
        if hasattr(self, "行号"):
            self.行号.setFont(字体)
            # 注意：QSS 里 QPlainTextEdit/#gutter 也写了 font-size，
            # 其优先级高于 setFont()，所以 setFont 之后真正的字体
            # 由样式表决定。制表宽度必须按「实际生效的字体」算，
            # 否则字号一大，tab 位置就和显示对不上。
            实际 = self.fontMetrics()
            self.setTabStopDistance(
                实际.horizontalAdvance(" ") * self.制表宽
            )
            # 字号变了，行号栏需要的宽度也变了，必须重算
            self._更新行号宽()
            self.行号.update()
            # 空文档的占位层是独立 QLabel：它不会自动跟字体/行号宽度走。
            # 设置窗口拖动字号时如果只 setFont，占位文字会停在旧字号、
            # 旧行高，还会因为视口变窄被裁掉。这里主动重摆一次。
            if getattr(self, "_占位", None) is not None:
                self._画占位提示()
        else:
            self.setTabStopDistance(
                QFontMetrics(字体).horizontalAdvance(" ") * self.制表宽
            )


    def _取消高亮调度(self):
        定时 = getattr(self, "_高亮定时器", None)
        if 定时 is not None:
            定时.stop()
        self._高亮块 = 0
        self._高亮总块 = 0


    def _安排全文高亮(self):
        """装载/换主题/切高亮后安排全文重染：小文档同步，大文档分批。"""
        高 = getattr(self, "高亮", None)
        if 高 is None or not getattr(高, "开", True):
            self._取消高亮调度()
            self._高亮待刷新 = False
            return
        self._取消高亮调度()
        self._高亮待刷新 = False
        try:
            总 = self.document().blockCount()
        except RuntimeError:
            return
        if 总 <= self._高亮批大小:
            高.挂起 = False
            self._高亮刷新中 = True
            try:
                高.rehighlight()
            finally:
                self._高亮刷新中 = False
            return
        # 大文档：先挂起，避免 setPlainText 触发逐块全量高亮；
        # 定时器每 1ms 染一批，GUI 线程在批间可正常处理输入与重绘。
        高.挂起 = True
        self._高亮块 = 0
        self._高亮总块 = 总
        self._高亮定时器.start(1)


    def _高亮下一批(self):
        高 = getattr(self, "高亮", None)
        if 高 is None or not getattr(高, "开", True):
            self._取消高亮调度()
            return
        try:
            文档 = self.document()
            总 = 文档.blockCount()
        except RuntimeError:
            self._取消高亮调度()
            return
        起 = max(0, self._高亮块)
        止 = min(总, 起 + self._高亮批大小)
        高.挂起 = False
        self._高亮刷新中 = True
        try:
            for 号 in range(起, 止):
                块 = 文档.findBlockByNumber(号)
                if 块.isValid():
                    高.rehighlightBlock(块)
        finally:
            self._高亮刷新中 = False
        self._高亮块 = 止
        if self._高亮块 >= 总:
            self._取消高亮调度()
            高.挂起 = False


    def 刷新待刷高亮(self):
        """标签切回来时，补上换主题期间为后台标签延迟的高亮。"""
        if getattr(self, "_高亮待刷新", False):
            self._安排全文高亮()


    def 符号名们(self):
        """当前文档 definitions/imports 名字列表，按内容版本缓存。"""
        if self._符号缓存版本 == self._内容版本 and self._符号缓存 is not None:
            return self._符号缓存
        结果 = 语法扫描.文档定义名(self.取文本())
        self._符号缓存 = 结果
        self._符号缓存版本 = self._内容版本
        return 结果


    def 大纲条目(self, 制表宽=None):
        """当前文档大纲条目，按内容版本 + 制表宽缓存。"""
        宽 = self.制表宽 if 制表宽 is None else 制表宽
        try:
            宽 = max(1, int(宽 or 4))
        except (TypeError, ValueError):
            宽 = 4
        if (self._大纲缓存版本 == self._内容版本
                and self._大纲缓存宽 == 宽
                and self._大纲缓存 is not None):
            return self._大纲缓存
        结果 = 语法扫描.取大纲(self.取文本(), 宽)
        self._大纲缓存 = 结果
        self._大纲缓存版本 = self._内容版本
        self._大纲缓存宽 = 宽
        return 结果


    def 换主题(self, 立即=True):
        # 换主题只改配色，一个字符都没动 —— 不能因此把文档标成「已改」。
        # 高亮刷新统一走 _高亮刷新中 闸门：期间 rehighlight/rehighlightBlock
        # 触发的 textChanged 不算用户改动，也不会把已改标脏。
        原已改 = self.已改
        self._取消高亮调度()
        self.高亮.重建()
        if 立即:
            self._安排全文高亮()
        else:
            # 后台标签：先把旧格式留着（隐藏不可见），等切回来再刷。
            self.高亮.挂起 = True
            self._高亮待刷新 = True
        self.已改 = 原已改
        self.行号.update()
        # 应用样式表会重置 viewportMargins，必须重设，否则文字会贴到最左边
        self.重设行号边距()
        # 出错行的淡错误底是按旧主题算的颜色，换主题要按新色表重铺一遍
        if getattr(self, "_错误行", None):
            self._应用错误选区()
        # 占位层颜色是 _画占位提示 里按主题写进 QLabel 的；
        # 不重画的话，空文档切主题后占位文字还是上一套的灰。
        # 原生 placeholder 的透明度由 QSS 的 #editor 规则保证，
        # 不需要每次换主题再改调色板。
        if getattr(self, "_占位", None) is not None:
            self._画占位提示()
        self._当前行变化()


    def 应用设置(self):
        """把主窗上的所有界面设置一次性同步到这个编辑器。

        设置窗口每改一项就调它 —— 这样「行号/缩进线/缩进宽/字号/高亮」
        全都当场生效，不用关掉软件重开。
        """
        主窗 = self.主窗
        self.设置字体(getattr(主窗, "字号", None))
        try:
            self.制表宽 = min(16, max(1, int(getattr(主窗, "制表宽", self.制表宽))))
        except (TypeError, ValueError):
            pass
        self.setTabStopDistance(
            # 必须和 设置字体() 用同一份「实际生效的字体度量」：
            # QSS 里的 font-size 优先级高于 setFont()，QFontMetrics(self.font())
            # 算出来的是 setFont 的旧字号，字号一大 tab 位置又会错开。
            self.fontMetrics().horizontalAdvance(" ") * self.制表宽
        )
        self.设行号(getattr(主窗, "显示行号", True))
        self.设自动高亮(getattr(主窗, "自动高亮", True))
        self.设自动补全(getattr(主窗, "自动补全", True))
        # 缩进线要走 设缩进线()，它除了改属性还会调 viewport().update()。
        # 只改属性的话，勾选框切换后要等下一次重绘才看得出变化。
        self.设缩进线(getattr(主窗, "显示缩进线", True))
        self.update()


    def 设行号(self, 显示):
        """切换行号栏。设置窗口勾一下就调它，不用重开程序。"""
        self._行号隐藏 = not 显示
        self.行号.setVisible(bool(显示))
        self._更新行号宽()
        self.重设行号边距()
        # 行号栏占了/让出了左边距，占位层的 x 与可用宽度都变了；
        # 空文档切换「显示行号」时也要立刻重摆，不能等下次 resize。
        if getattr(self, "_占位", None) is not None:
            self._画占位提示()


    def 设制表宽(self, 宽):
        try:
            self.制表宽 = min(16, max(1, int(宽)))
        except (TypeError, ValueError):
            return
        self.设置字体(self.字号)
        self._当前行变化()


    def 设缩进线(self, 显示):
        """切换缩进参考线。重绘即可 —— 是否画线由 _缩进线开 决定。"""
        self._缩进线开 = bool(显示)
        self.viewport().update()


    def 设自动高亮(self, 开):
        """开关语法高亮。

        不能只是「以后不再重建规则」——QSyntaxHighlighter 一旦挂上就一直
        生效，用户勾掉「输入时自动语法高亮」后文字依然彩色，看起来像
        设置没生效。这里让高亮器自己在 highlightBlock 里直接返回，
        再 rehighlight 一次把已染上的颜色洗掉。
        """
        self._取消高亮调度()
        self.高亮.开 = bool(开)
        if not self.高亮.开:
            self._高亮待刷新 = False
            self.高亮.挂起 = False
            self._高亮刷新中 = True
            try:
                self.高亮.rehighlight()
            finally:
                self._高亮刷新中 = False
        else:
            self._安排全文高亮()


    def 标出错行(self, 行号):
        """把第 `行号` 行（1 起）整行铺一层淡错误色，返回是否成功。"""
        try:
            号 = int(行号)
        except (TypeError, ValueError):
            return False
        总 = self.document().blockCount()
        if 号 < 1 or 号 > 总:
            return False
        块 = self.document().findBlockByNumber(号 - 1)
        if not 块.isValid():
            return False
        self._错误行 = 号
        self._应用错误选区()
        return True


    def _刷新额外选区(self):
        """当前行高亮与出错行高亮合并后一次提交，互不覆盖。"""
        选们 = []
        当前 = getattr(self, "_当前行选区", None)
        if 当前 is not None:
            选们.append(当前)
        错 = getattr(self, "_错误选区", None)
        if 错:
            选们.extend(错)
        self.setExtraSelections(选们)


    def 清除错误行(self):
        if getattr(self, "_错误行", None) is not None or getattr(self, "_错误选区", None):
            self._错误行 = None
            self._错误选区 = []
            self._刷新额外选区()


    def _应用错误选区(self):
        行号 = getattr(self, "_错误行", None)
        if not 行号:
            self._错误选区 = []
            self._刷新额外选区()
            return
        总 = self.document().blockCount()
        if 行号 > 总:
            self.清除错误行()
            return
        块 = self.document().findBlockByNumber(行号 - 1)
        游 = QTextCursor(块)
        色 = QColor(self.主窗.主题.get("错误", "#C7221F"))
        # 半透明铺底：整行可辨，又不会盖住语法高亮和选区
        色.setAlpha(48)
        选 = QTextEdit.ExtraSelection()
        选.cursor = 游
        选.format.setBackground(色)
        选.format.setProperty(QTextFormat.FullWidthSelection, True)
        self._错误选区 = [选]
        self._刷新额外选区()


    def _建占位层(self):
        """初始化占位层（真正干活在 _画占位提示 里）。"""
        self._画占位提示()


    def _摆占位层(self):
        """视口大小变了，重新摆占位层。"""
        self._画占位提示()


    def _刷新占位(self):
        """文档内容变了，重新算占位层显隐。"""
        self._画占位提示()


    def _画占位提示(self):
        """占位提示 —— 用覆盖层 QLabel，不用 QPainter。

        **为什么不用 QPainter 在 paintEvent 里画**（试了十几次，教训）：
          · 画完会被 Qt 后续的重绘盖掉（`super().paintEvent()` 之后
            Qt 还有排队的绘制事件：滚动条同步、行号栏 update 等）
          · 用 `QTimer.singleShot` 补画 → 变成两处代码打架，
            坐标互相覆盖，扫描偏移量时实测位置**永远不变**
          · 在 14px 的 `cursorRect` 里居中 14px 的字 = 零留白

        **为什么 QLabel 可以**：它是独立的子控件，Qt 不会去盖它，
        位置由 `move()` 说了算。0.3.6 那版偏下，是因为当时用
        `contentOffset().y() + 1` 猜位置 —— 没减视口偏移、
        也没用块的真实高度。

        定位（照抄行号栏那套，它修过两次是对的）：
            行顶 = blockBoundingGeometry.translated(contentOffset).top()
                   - viewport().y() / 2      ← 视口平移
            行高 = blockBoundingRect(块).height()   ← 块的真实高度
        """
        占 = getattr(self, "_占位", None)
        if 占 is None:
            from PySide6.QtWidgets import QLabel
            占 = QLabel(self.viewport())
            占.setObjectName("editorPlaceholder")
            # 鼠标事件穿透：不设的话点编辑区点不到（点在标签上）
            占.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            占.setWordWrap(False)
            占.setMargin(0)
            self._占位 = 占

        if self.toPlainText():
            占.hide()
            return

        文字 = self.placeholderText()
        if not 文字:
            占.hide()
            return

        块 = self.document().firstBlock()
        if not 块.isValid():
            占.hide()
            return

        # —— 定位（照抄行号栏那套，它修过两次是对的）——
        #
        # 实测数据：
        #   blockBoundingGeometry.translated(contentOffset).top() = 4
        #   blockBoundingRect(块).height()                        = 18
        #   高亮带（逐行数像素）                                   = 21
        #   viewport().y()                                        = 6
        #
        # 高亮带 21 = 块高 18 + Qt 给每行额外分配的 3px 间距。
        # 要让 QLabel 里的字在高亮带里居中，得：
        #   ① QLabel 高度 = 字体高度（14）—— 让 QLabel 内部不再二次居中
        #   ② QLabel 顶 = 块顶 - 视口补偿 + (带高 - 字高) / 2
        #
        # 视口补偿取 viewport().y() // 2（=3）：块坐标是内容坐标，
        # 加 contentOffset 得到视口坐标，还要减掉 setViewportMargins
        # 造成的平移 —— 实测正好是一半。
        块顶 = int(self.blockBoundingGeometry(块)
                  .translated(self.contentOffset()).top())
        带高 = int(self.blockBoundingRect(块).height()) + 3
        字高 = self.fontMetrics().height()
        if 带高 <= 0 or 字高 <= 0:
            占.hide()
            return
        行顶 = 块顶 - self.viewport().y() // 2 + (带高 - 字高) // 2
        行高 = 字高

        边距 = int(self.document().documentMargin())
        宽 = max(0, self.viewport().width() - 边距 * 2)

        # 占位提示是界面提示，不是正文：字号钉在 8~13px（小字号时跟着
        # 正文缩小，否则 8px 行高里塞 13px 字会上下裁掉；20/40 号正文下
        # 不再跟着变成巨字）。styleSheet 里的 font-size 会盖过 setFont，
        # 所以必须在这里显式写进去，量宽度也才会用对字体。
        色 = getattr(self.主窗, "主题", None) or {}
        占字号 = min(13, max(8, int(getattr(self, "字号", 13))))
        占.setFont(self.font())
        占.setStyleSheet(
            "color: %s; background: transparent; padding: 0px; font-size: %dpx;"
            % (色.get("次要文本", "#888888"), 占字号))

        # 占位提示只有一行高（下面 setGeometry 用的是字高），不能换行。
        # 字号调到 40、窗口又窄时，原文案会被视口硬裁成半句话。
        # **量宽度必须用占位 QLabel 自己的字体度量**：它和正文的 40px
        # 不是一回事；拿正文字号去量会过度缩短成“代码”。
        字宽 = 占.fontMetrics().horizontalAdvance(文字)
        if 宽 > 0 and 字宽 > 宽:
            短文案 = (
                "在这里写核语言代码，F5 运行",
                "写核语言代码，F5 运行",
                "写核语言代码",
                "写代码",
                "代码",
            )
            for _短 in 短文案:
                if 占.fontMetrics().horizontalAdvance(_短) <= 宽:
                    文字 = _短
                    break
            else:
                # 连两个字都放不下（大字号 + 行号栏吃掉大半视口）：
                # 宁可不显示，也不要把半句话硬裁在编辑区里。
                占.hide()
                return

        占.setText(文字)
        # QLabel 默认是左对齐 + 顶部偏一点；显式设成垂直居中，
        # 去掉所有内边距，字才会在 21px 的行高里严格居中。
        占.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        占.setMargin(0)
        占.setIndent(0)
        # 标签高度 = 行高，QLabel 内部按 fontMetrics 垂直居中
        占.setGeometry(边距, 行顶, 宽, 行高)
        占.show()


    def _视觉行高(self, 块):
        """该块里文字的**视觉行高**，与正文当前行高亮带同高。

        为什么不能直接用 `blockBoundingGeometry(块).height()`：
        那个高度含块间距（实测 18px），而 Qt 画 ExtraSelection 的
        FullWidthSelection 带子时用的是文字行高（实测 14px）。
        两者混用就会出现「行号栏高亮块比正文高一截」（用户截图指出）。

        取行首 cursorRect 的高度最稳：它跟字体、字号、QSS 行距都一致，
        换字体/调字号自动跟随，不用自己算。
        """
        if not 块.isValid():
            return 0
        from PySide6.QtGui import QTextCursor as _游标
        return int(self.cursorRect(_游标(块)).height())


    def _补当前行边(self):
        """把当前行高亮带补到视口左右两端，让它和行号栏那条接上。

        ExtraSelection 的 FullWidthSelection 只铺到**文档边距内侧**，
        左右各留 documentMargin（4px）的底色。行号栏那边现在整条铺满了，
        中间就多出两道 4px 的断口，看着像高亮带被切了一刀。
        这两条边距里没有字形，补色不会盖住正文。
        横向滚动过之后左边距里可能有字，那时只补右边。
        """
        边 = int(self.document().documentMargin())
        if 边 <= 0:
            return
        块 = self.document().findBlockByNumber(self.当前行号())
        if not 块.isValid() or not 块.isVisible():
            return
        矩 = self.blockBoundingGeometry(块).translated(self.contentOffset())
        顶 = int(矩.top())
        # **高要用「文字视觉行高」，不能用块的几何高度。**
        # blockBoundingGeometry 的高度含块间距（实测 18px），而正文里
        # Qt 按 ExtraSelection 画的高亮带是文字行高（实测 14px）。
        # 用 18 补两侧边，就会比正文那条带子高 4px，看起来像高亮没对齐、
        # 下面多出一截（用户 2026-12-23 截图指出）。
        高 = self._视觉行高(块)
        if 高 <= 0:
            return
        色 = QColor(self.主窗.主题["当前行"])
        宽 = self.viewport().width()
        绘 = QPainter(self.viewport())
        if self.horizontalScrollBar().value() == 0:
            绘.fillRect(0, 顶, 边, 高, 色)
        绘.fillRect(max(0, 宽 - 边), 顶, 边, 高, 色)


    @staticmethod
    def 行首列数(文本, 制表宽=4):
        """这一行开头连续空白占多少**显示列**。

        一个口径只写一处：缩进参考线（_画缩进线）与行首空白的其它处理
        都用它，别再各写一份 for 循环。规则：
          · 半角空格 = 1 列；
          · 制表符 = 补到下一个制表位（`宽 - 列 % 宽`），和编辑器实际显示一致；
          · 全角空格（U+3000）= 2 列，与 缩进数 / 作用域.缩进层级 同一口径。

        以前 _画缩进线 里只认 " " 和 "\\t"，全角缩进的行直接 break ——
        中文输入法敲出来的缩进整段没有参考线，而同一份文件的半角缩进却有。
        """
        宽 = max(1, int(制表宽 or 4))
        列 = 0
        for 字 in 文本:
            if 字 == " ":
                列 += 1
            elif 字 == "\t":
                列 += 宽 - (列 % 宽)
            elif 字 == "\u3000":
                列 += 2
            else:
                break
        return 列


    def _标出字符串的块(self, 块们):
        """返回 {块号: 该块一整行都不能加/去注释}。

        整行注释是在缩进后、行首前插「核核 」，所以只要这一行不是从
        上一行留下的三引号串里面开始、也不在本行留下未闭合的三引号，
        就不会改动任何字符串内容 —— 单行字符串（如 核说("hi")）也可以
        照常整行注释。跨行三引号串的开头行、中间行、结尾行都要保护：
        只给开头行加注释会把后面的串内容露成代码；给中间行插注释则
        直接把字符串内容改了。

        用内核自己的扫描器（核.扫描行），跨块状态接着上一块往下传 ——
        与语法高亮、转译器用的是同一套判定。
        """
        结果 = {}
        # **起点不能假设是 None**：用户可能只选中三引号串中间的一行，
        # 那一块的「开头」其实已经在字符串里了。以前从 None 起扫，
        # 这一行就被当成普通代码 —— 切一次注释会往字符串里插
        # 「核核 」，直接把程序输出改掉（实测）。
        # `_串态表()` 本来就是「每块开头所处的三引号」，按它取起点。
        表 = self._串态表()
        起始 = None
        if 块们:
            号 = 块们[0].blockNumber()
            if 0 <= 号 < len(表):
                起始 = 表[号]
        核 = self.主窗.内核
        for 块 in 块们:
            文本 = 块.text()
            开头在串里 = 起始 is not None
            _, _, 未闭合 = 核.扫描行(文本, 起始)
            if 开头在串里 or 未闭合:
                结果[块.blockNumber()] = True
            起始 = 未闭合
        return 结果

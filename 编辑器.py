# -*- coding: utf-8 -*-
"""核工坊的代码编辑器控件（PySide6 版）。

包含：行号栏、当前行高亮、缩进参考线、语法高亮、自动缩进、
      注释切换、查找定位。

与 tkinter 版行为一致，但代码量少很多 —— 高亮、选区、撤销栈都由 Qt 提供。
"""

import re
import unicodedata

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QFontMetrics, QPainter, QPen,
    QTextBlockUserData, QTextCharFormat, QTextCursor, QTextFormat, QSyntaxHighlighter,
    QKeyEvent,
)
from PySide6.QtWidgets import QListWidget, QPlainTextEdit, QTextEdit, QWidget

import 核
import 主题
import 补全


def 挑等宽字体():
    """挑一个系统里有的等宽字体。"""
    已有 = set(QFontDatabase.families())
    for 名 in 主题.等宽候选:
        if 名 in 已有:
            return 名
    return "Courier New"


# ---------------------------------------------------------------------------
# 语法高亮
# ---------------------------------------------------------------------------


class 高亮器(QSyntaxHighlighter):
    """核语言语法高亮。

    词表从 核.py 的对照表动态取，内核扩了对照表这里自动跟着变。
    规则顺序即优先级：注释、字符串要压过其他规则。
    """

    def __init__(self, 文档, 主窗):
        super().__init__(文档)
        self.主窗 = 主窗
        # 总开关：设置里勾掉「输入时自动语法高亮」就置 False。
        # 只断开重建不够 —— 规则已挂上就会一直染色，必须让 highlightBlock
        # 直接返回，再 rehighlight 一次把颜色洗掉。
        self.开 = bool(getattr(主窗, "自动高亮", True))
        self.规则 = []
        self.重建()

    def 重建(self):
        内核 = self.主窗.内核
        主题色 = self.主窗.主题

        def 格式(色, 粗体=False, 斜体=False):
            f = QTextCharFormat()
            f.setForeground(QColor(色))
            if 粗体:
                f.setFontWeight(QFont.Bold)
            if 斜体:
                f.setFontItalic(True)
            return f

        # 注意：这里不把「核核」算进关键字 —— 它是注释引导词，
        # 由 _标注释 单独染色。混进关键字表会被关键字规则先染一遍，
        # 与注释色打架（而且判定口径还不一样）。
        关键字 = sorted(
            set(内核.关键词表) | set(getattr(内核, "英文关键词", ())),
            key=len, reverse=True,
        )
        内置 = sorted(
            set(内核.函数表) | set(内核.方法表)
            | set(getattr(内核, "英文内置", ())),
            key=len, reverse=True,
        )
        # 标准库词汇：模块表（核数学库 / 核随机库 …）与库成员表（核正弦 …）。
        # 0.1.9 加进来之后再没进过任何词集，于是 `核导入 核数学库`、
        # `核数学库.核正弦(1)` 里那些名字全是**无色**，而同一行的 `核说`
        # 有内置色 —— 用户看着像是自己写错了。中英文名都收进来。
        库名 = sorted(
            set(内核.模块表) | set(内核.库成员表)
            | set(内核.模块表.values()) | set(内核.库成员表.values()),
            key=len, reverse=True,
        )
        # 定义名（`核定义 名` / `def 名` / `核类 名` / `class 名`）单独扫，
        # 因为 `(?<=def\s)` 这种定长后行断言只认一个空白字符，写两个空格、
        # Tab 或全角空格时名字就不上色了。
        self.函数名格式 = 格式(主题色["函数名"], 粗体=True)
        self._定义名模式 = re.compile(
            r"(?<![\w\u4e00-\u9fff])(?:核定义|核类|def|class)"
            r"[ \t\u3000]+([^\s(（:：,，]+)"
        )
        # 异常类型名用独立的「异常名」色，但**不进正则规则** ——
        # 它的口径必须与翻译器（翻译标识符 + _在异常位置）一致：
        # 只认紧跟「核异常 / 核抛出」之后的那一个（或括号里并列的那几个）
        # 名字，别处出现的同名词一律不染。判定见 _标异常名。
        #
        # 以前它在规则里是一条普通正则（带边界(异常)），词出现在哪儿都染：
        # 实测 `核异常 值错误 核作为 错误：` 里的变量「错误」也染成紫色，
        # `错误 = 1` 这种普通赋值同样染 —— 而「错误」是高频中文变量名，
        # 一篇代码看着像全是异常类。
        #
        # 用独立主题键而不是并进「内置」：异常类型在语义上不是函数，
        # 混进去会让 `核异常 值错误：` 与 `核说(值错误)` 同色，反而不好读。
        self.异常名格式 = 格式(主题色["异常名"])

        def 带边界(词):
            return r"(?<![\w\u4e00-\u9fff])(?:%s)(?![\w\u4e00-\u9fff])" % "|".join(
                词
            )

        # 注释格式单独存：注释不走正则（见下面 _标注释 的说明），
        # 但仍要用同一套配色，所以在这里建好放进 self.注释格式。
        self.注释格式 = 格式(主题色["注释"], 斜体=True)
        self.字符串格式 = 格式(主题色["字符串"])

        # 数字：**直接用内核那份数字正则**（本轮对齐）。
        #
        # 以前这里是手写的 `\b0[xX]…|\b\d[\d_]*(?:\.\d+)?\b`，只认十进制和
        # 十六进制，于是 `0b1010`、`0o17`、`1e-3`、`1.5E+10`、`1_000`、`3j`
        # 这些**翻译器完全认**的字面量在编辑器里是无色的 —— 同一份代码，
        # 转译照跑、高亮却当它不是数字，看着像写错了。
        # 现在借 核._数字 的图案（它是 转译 判字面量的那一条），再补一个
        # 虚数后缀 j；前后仍加词边界，免得把 `甲1` 里的 1 也染色。
        数字模式 = r"(?<![\w\u4e00-\u9fff])(?x:%s)[jJ]?(?![\w\u4e00-\u9fff])" % (
            内核._数字.pattern,
        )
        self.规则 = [
            # 注释和字符串都不在这里 —— 「核核」的判定必须与 核.py 翻译器
            # **完全一致**，一条正则只能表达「任意位置匹配」，两者在
            # 「核核abc 核核 def」这种行上必然打架；字符串还会跨行。
            # 两者都交给 核.扫描行 一次扫出来（见 highlightBlock）。
            #
            # 更要紧的是「后染的覆盖先染的」：以前规则按列表顺序
            # finditer + setFormat，字符串规则排第一，关键字/内置/数字
            # 排在后面，于是 核说("核若 核长度") 里字符串**内部**的
            # 「核若」「核长度」被关键字色、内置色盖掉 —— 字符串看着像代码。
            # 现在字符串、注释由 扫描行 定出区间，其余规则跳过区间内的命中，
            # 最后再统一染一遍字符串，优先级不再依赖列表顺序。
            (数字模式, 格式(主题色["数字"])),
            (带边界(关键字), 格式(主题色["关键字"], 粗体=True)),
            (带边界(内置), 格式(主题色["内置"])),
            (带边界(库名), 格式(主题色["库名"])),
        ]

    def _标定义名(self, 文本, 在串里, 在注释里):
        for m in self._定义名模式.finditer(文本):
            起, 止 = m.start(1), m.end(1)
            if 在串里(起) or 在注释里(起):
                continue
            self.setFormat(起, 止 - 起, self.函数名格式)

    #: 异常类型的引导词。与 核.py 的 _在异常位置 用同一组词，改一边要改两边。
    引导词集 = ("核异常", "核抛出", "except", "raise")

    def _标异常名(self, 文本, 在串里, 在注释里):
        """只给「核异常 / 核抛出」后面那一个（或括号里那几个）名字染异常色。

        为什么不用正则：一条 `带边界(异常)` 是「词出现在哪儿都染」，
        而翻译器（翻译标识符 + _在异常位置）只认紧跟引导词之后的名字。
        两边口径不一致时，`核异常 值错误 核作为 错误：` 里的变量「错误」、
        以及 `错误 = 1` 这种普通赋值都会被染成异常色，
        而「错误」是高频中文变量名 —— 看着满屏都是异常类。
        """
        核 = self.主窗.内核
        for 引导 in self.引导词集:
            起点 = 0
            while True:
                处 = 文本.find(引导, 起点)
                if 处 < 0:
                    break
                起点 = 处 + len(引导)
                # 边界要和翻译器一致：`x核异常` / `核异常x` 都不算引导词
                if not (核.词左界(文本, 处) and 核.词右界(文本, 起点)):
                    continue
                if 在串里(处) or 在注释里(处):
                    continue
                for 起, 止 in self._异常名区间(文本, 起点, 在串里, 在注释里):
                    self.setFormat(起, 止 - 起, self.异常名格式)

    @staticmethod
    def _异常名区间(文本, 位置, 在串里, 在注释里):
        """从引导词之后取出该染色的名字区间。

            `核异常 值错误：`             -> [值错误]
            `核异常 值错误 核作为 错误：`  -> [值错误]（核作为之后是变量名）
            `核异常 (值错误, 类型错误)：`  -> [值错误, 类型错误]
            `核抛出 权限错误()`            -> [权限错误]
            `核异常 值错误, 类型错误：`    -> [值错误, 类型错误]（无括号并列也染）
        """
        区间 = []
        i = 位置
        # 「核作为」之后一律是变量名，扫到它就停
        停 = 文本.find("核作为", i)
        if 停 < 0:
            停 = len(文本)
        while i < 停 and len(区间) < 8:
            c = 文本[i]
            if c in " \t":
                i += 1
            # 括号用 规范化单字 归一后判断，半角 `(` 与全角 `（` 都认 ——
            # 与 _括号方向 同一套口径。以前只认 ASCII，于是合法代码
            # `核异常（值错误）：` 染不上异常名色，而全角逗号却已认，
            # 半全角口径不对称。
            elif 核.规范化单字(c) == "(":
                i += 1
            elif c in ",，":
                # 逗号后面还有名字：有括号时是并列，无括号时也是并列
                # （`核异常 A, B：` 翻译器会自动补括号，高亮跟着染，两边口径一致）
                i += 1
            elif 核.规范化单字(c) == ")":
                i += 1
                break
            elif c == "_" or c.isalnum() or c.isidentifier():
                j = i
                while j < len(文本) and (
                    文本[j] == "_" or 文本[j].isalnum() or 文本[j].isidentifier()
                ):
                    j += 1
                if not (在串里(i) or 在注释里(i)):
                    区间.append((i, j))
                i = j
                # 后面不是逗号就收工（是逗号说明还有并列的名字）
                后面 = 文本[i:停].lstrip(" \t")
                if not (后面.startswith(",") or 后面.startswith("，")):
                    break
            else:
                break
        return 区间

    def _异常括号后续状态(self, 文本, 在串里, 在注释里, 续):
        """返回行末异常元组括号深度：>0 表示下一行仍在 `except (` 里。"""
        深 = 1 if 续 else 0
        已寻 = 续
        i = 0
        n = len(文本)
        while i < n:
            if 在串里(i):
                i += 1
                continue
            if not 已寻:
                if 在注释里(i):
                    break
                命中 = None
                for 引导 in ("核异常", "except"):
                    if (文本.startswith(引导, i)
                            and 核.词左界(文本, i)
                            and 核.词右界(文本, i + len(引导))):
                        命中 = i + len(引导)
                        break
                if 命中 is not None:
                    k = 命中
                    while k < n and 文本[k] in " \t":
                        k += 1
                    if k < n and 核.规范化单字(文本[k]) == "(":
                        已寻 = True
                        深 = 1
                        i = k + 1
                        continue
                i += 1
                continue
            if 在注释里(i):
                break
            c = 核.规范化单字(文本[i])
            if c == "(":
                深 += 1
            elif c == ")":
                深 -= 1
                if 深 <= 0:
                    return 0
            i += 1
        return 深 if 已寻 else 0

    def _标异常续行(self, 文本, 在串里, 在注释里):
        """给跨行 `except (` 续行里的异常类型名染色（到右括号为止）。"""
        深 = 1
        i = 0
        n = len(文本)
        while i < n and 深 > 0:
            if 在串里(i):
                i += 1
                continue
            if 在注释里(i):
                break
            c = 核.规范化单字(文本[i])
            if c == "(":
                深 += 1
                i += 1
                continue
            if c == ")":
                深 -= 1
                i += 1
                continue
            if 文本[i] == "_" or 文本[i].isalnum() or 文本[i].isidentifier():
                j = i
                while j < n and (
                    文本[j] == "_" or 文本[j].isalnum() or 文本[j].isidentifier()
                ):
                    j += 1
                if 深 > 0:
                    self.setFormat(i, j - i, self.异常名格式)
                i = j
                continue
            i += 1

    def _标注释(self, 文本, 格式, 注释起):
        """把注释放到行尾染成注释色。

        注释起 由 核.扫描行 给出（-1 表示本行没有注释）—— 判定直接用
        核.py 自己的扫描器，和翻译器同一套规则，不会再出现
        「高亮说是注释、翻译说是代码」；字符串里的「核核」也不会被误认
        （扫描器碰到字符串会整段跳过）。
        """
        if 注释起 is not None and 注释起 >= 0:
            self.setFormat(注释起, len(文本) - 注释起, 格式)

    def highlightBlock(self, 文本):
        if not self.开:
            # 关闭高亮时也要把块状态归零，否则下次打开会读到陈旧状态，
            # 把一整块凭空当成三引号串的续行。
            self.setCurrentBlockState(0)
            return
        核 = self.主窗.内核
        # 块状态：0 = 正常，1 = 在 ''' 里，2 = 在 """ 里，
        # 3 = 在中文单引号三引号（‘‘‘）里，4 = 在中文双引号三引号（“““）里。
        # 中文三引号不能和 ASCII 合并成同一状态：续行要让扫描器知道
        # 开引号是中文（反斜杠按字面处理、收尾三连按连续引号尾部对齐）。
        上态 = self.previousBlockState()
        起始引号 = None
        异常续 = (上态 == 5)
        if 上态 == 1:
            起始引号 = "'''"
        elif 上态 == 2:
            起始引号 = '"""'
        elif 上态 == 3:
            起始引号 = "‘‘‘"
        elif 上态 == 4:
            起始引号 = "“““"

        串区, 注释起, 未闭合 = 核.扫描行(文本, 起始引号)
        串状态 = 0
        if 未闭合 and len(未闭合) == 3:
            基 = 核.规范化单字(未闭合[0])
            中文 = 未闭合[0] in 核.引号别名
            if 基 == "'":
                串状态 = 3 if 中文 else 1
            else:
                串状态 = 4 if 中文 else 2
        if 注释起 is not None and 注释起 < 0:
            注释起 = None

        def 在串里(位置):
            return any(起 <= 位置 < 止 for 起, 止 in 串区)

        def 在注释里(位置):
            return 注释起 is not None and 位置 >= 注释起

        for 模式, 格式 in self.规则:
            for m in re.finditer(模式, 文本):
                起 = m.start()
                # 字符串和注释里的内容不属于代码，任何规则都不该染上去。
                # 注释这一条以前漏了：核核 核说(1) 核若 123 里的
                # 「核说」「核若」「123」会被染成内置色/关键字色/数字色，
                # 一条注释看起来花花绿绿像代码 —— 和字符串那条是同一个毛病。
                if 在串里(起) or 在注释里(起):
                    continue
                self.setFormat(起, m.end() - 起, 格式)
        self._标定义名(文本, 在串里, 在注释里)
        # 异常名单独扫一遍（不走正则）—— 口径必须与翻译器对齐，见 _标异常名。
        self._标异常名(文本, 在串里, 在注释里)
        if 异常续:
            self._标异常续行(文本, 在串里, 在注释里)
        # 注释与字符串最后染：它们是最高优先级，任何规则都不该盖到头上。
        self._标注释(文本, self.注释格式, 注释起 if 注释起 is not None else -1)
        for 起, 止 in 串区:
            self.setFormat(起, 止 - 起, self.字符串格式)

        # 块状态：字符串状态优先；否则记住是否还在跨行异常元组括号里。
        异常深 = self._异常括号后续状态(文本, 在串里, 在注释里, 异常续)
        if 串状态:
            self.setCurrentBlockState(串状态)
        elif 异常深 > 0:
            self.setCurrentBlockState(5)
        else:
            self.setCurrentBlockState(0)


# ---------------------------------------------------------------------------
# 行号栏
# ---------------------------------------------------------------------------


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
                # 当前行的高亮带要**贯穿行号栏**。正文里那条带子画到
                # 视口左边就断了，行号栏还是底色，看着像高亮少了半截；
                # PyCharm / VS Code 都是整行连起来的。
                if 是当前:
                    绘.fillRect(0, 顶, self.宽度, 高, QColor(色["当前行"]))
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
        self.文件路径 = None
        self.已改 = False
        # 文件的原始编码（由 核.读源码(路径, 返回编码=True) 给出）。
        # 保存时按它写回 —— 以前一律 UTF-8，打开 GBK 文件改一个字再存
        # 就把编码**静默**改掉了，别的老工具打开全是乱码。
        # 新建文档默认 UTF-8。
        self.编码 = "utf-8"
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

        self.高亮 = 高亮器(self.document(), 主窗)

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

    def _排队刷新界面(self, *_):
        """光标动了也走同一个去抖器（不直接刷 UI）。"""
        任务 = getattr(self, "_界面刷新任务", None)
        if 任务 is not None:
            任务.start(30)

    # —— 字体与主题 ——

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

    def 换主题(self):
        # 换主题只改配色，一个字符都没动 —— 不能因此把文档标成「已改」。
        #
        # 为什么会被标脏：rehighlight() 会重跑整个文档的高亮，而它内部
        # 给每个块重设格式会触发 QSyntaxHighlighter 的 contentsChange，
        # 再经 Qt 转成 textChanged → _文本变化() → 已改 = True。
        # 实测：打开文件（已改 False）→ 换浅色主题 → 已改 True，
        # 每个标签都挂上 ●、退出时被挨个问要不要保存。
        # 用 _载入中 兜住：_文本变化 与 _补记已改 都靠它早退（它们本来是
        # 给「从磁盘装载/置文本」用的同一套闸门，语义正好吻合 ——
        # 「这期间文档内容的变化不算用户改动」）。
        原已改 = self.已改
        self._载入中 = True
        try:
            self.高亮.重建()
            self.高亮.rehighlight()
        finally:
            self._载入中 = False
            # 兜底还原：即使将来有人把 _文本变化 里的 _载入中 判断去掉，
            # 换主题也不该改带走已改状态。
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

    # —— 设置项（改完立刻生效，不用重启）——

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
        self.高亮.开 = bool(开)
        self.高亮.rehighlight()

    # —— 代码补全 ——
    #
    # 不依赖语言服务器：候选来自 补全.py 拼的对照表词表 + 当前文档的
    # 核定义/核类/核导入 名字，输入前缀就弹一个 QListWidget。
    # 列表挂在编辑器 viewport 里、设焦点策略 NoFocus —— 按键由
    # _补全_处理按键 统一接管（keyPressEvent 与 eventFilter 两条路都走它），
    # 这样列表弹着的时候上下键/回车/Tab/Esc 都作用在补全上，其余键照常敲字。
    # 输入法组字期间一律收起：中文输入法自己会弹候选窗，两个框并排打架。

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
        super().hideEvent(事件)

    # —— 出错行高亮 ——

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
    def _括号方向(字符):
        """这个字符是开括号还是闭括号？返回 1 / -1 / 0。"""
        归 = 核.规范化单字(字符)
        if 归 in "([{":
            return 1
        if 归 in ")]}":
            return -1
        return 0

    def _本行括号净值(self, 文本, 块=None):
        """这一行的括号净值与「是否在本行内就配平了」。

        返回 (净值, 首个开括号位置或 -1)。
        字符串与注释里的括号**不算** —— 用 核.扫描行 给出的区间跳过，
        不然 核说("[") 会被当成开了一个方括号。
        本行若从三引号串内部起步（上一行开了没关），整行都是串内容，
        直接返回「不是开头」。
        """
        if 块 is not None and self._起始串(块):
            return -1, -1
        串区, 注释起, _ = 核.扫描行(文本)

        def 在串里(位):
            return any(起 <= 位 < 止 for 起, 止 in 串区)

        净 = 0
        首开 = -1
        到 = 注释起 if 注释起 >= 0 else len(文本)
        for 位 in range(到):
            if 在串里(位):
                continue
            向 = self._括号方向(文本[位])
            if 向:
                if 向 > 0 and 首开 < 0:
                    首开 = 位
                净 += 向
                if 净 < 0:
                    # 先闭后开（跨行结构的收尾行）：本行从括号外起步，
                    # 净值再往下没有意义，直接当作「这里不是开头」。
                    return -1, -1
        return 净, 首开

    def _起始串(self, 块):
        """该块**开头**是否已经处在某个三引号串内部（由上一块传下来）。

        折叠不能直接问高亮器要 —— `highlightBlock` 只对**可见**块跑，
        而折叠正是把块藏起来的那个动作：一旦依赖它，折起来之后再展开，
        状态就可能是陈旧的。所以这里自己顺着块往上扫。

        返回引号串（ASCII 三引号或中文三引号如 “““）或 None。
        """
        表 = self._串态表()
        号 = 块.blockNumber()
        return 表[号] if 0 <= 号 < len(表) else None

    def _串态标脏(self, 块号):
        """标记「从第 块号 块起，串态缓存可能已经不对了」。

        只记**最早**的那个脏点：一次改动可能连带标脏多次（内容变化、
        换行增删各走一遍），取最小值才不会漏掉更靠前的那一段。
        """
        脏 = getattr(self, "_串态脏起", None)
        self._串态脏起 = 块号 if 脏 is None else min(脏, 块号)

    def _串态表(self):
        """「每块开头所处的三引号」列表，按需重算并缓存。

        **缓存必须能在按键路径上真正命中**（0.2.7 修）。
        以前缓存键是 (块数, 字符数, 编辑位置)，而这三个在**每敲一个字符**
        时都会变 —— 等于每次按键都重算一遍全文。2000 行的文档跟着一次
        全文扫描，按键代价每下多出 4–10ms；再叠上「有折叠时每次按键都要
        走一遍 应用折叠()」，手感明显发滞。

        现在按块数分两种情况：
          · 块数没变（改动只是在某一行内部增删字符）→
            从改动所在块的**前一块**末态起算，只重算后面那一段；
          · 块数变了（增删了换行）→ 全量重算。

        **再加一道「有效水位」**（P1-3）：算完之后把 `_串态脏起` 清成 None，
        表示整张表都还有效；下一次调用只要没再标脏就直接返回，不再扫。
        没有这一条时，每调用一次都会从 `_编辑块` 重扫到文末 ——
        而 `全部折叠()` 要对**每一块**调 `可折叠()`（→ 折叠区 → _起始串
        → 本函数），n 块就是 n 次全文扫描，合起来 O(n²)。实测
        500/1000/2000/4000 行分别 1.79s / 7.21s / 29.50s / 121.31s，
        8000 行超过 10 分钟。加上水位后是一趟 O(n)。
        """
        文档 = self.document()
        块数 = 文档.blockCount()
        表 = getattr(self, "_串态缓存", None)

        全量 = 表 is None or len(表) != 块数
        if 全量:
            表 = [None] * 块数
            起号 = 0
        else:
            脏起 = getattr(self, "_串态脏起", None)
            if 脏起 is None:
                # 上次算完之后没有任何改动：整张表都还有效，直接返回。
                # 这是 全部折叠 从 O(n²) 降到 O(n) 的关键一步。
                return 表
            # 块数没变：改动点之前的状态不会变，从它所在块的前一块起算。
            起号 = max(0, min(脏起, 块数 - 1))
        self._串态缓存 = 表

        # 「起号 这一块开头所处的引号」= 前一块扫完时的未闭合引号。
        起始 = None
        if 起号 > 0:
            前块 = 文档.findBlockByNumber(起号 - 1)
            前入 = 表[起号 - 1] if 起号 - 1 < len(表) else None
            _, _, 起始 = 核.扫描行(前块.text(), 前入)

        块 = 文档.findBlockByNumber(起号)
        while 块.isValid():
            表[块.blockNumber()] = 起始
            # 复用内核扫描器：与翻译器、高亮器同一套口径。
            _, _, 起始 = 核.扫描行(块.text(), 起始)
            块 = 块.next()
        # 扫完了：整表有效。下一次调用（以及后面 n-1 次）直接命中缓存。
        self._串态脏起 = None
        return 表



    @staticmethod
    def 缩进数(文本, 制表宽=4):
        """这一行开头的空白**显示宽度**（全角空格算 2，制表符按 制表宽 算）。

        以前直接数字符：全角空格（U+3000，中文输入法下很容易打出来）
        的显示宽度是半角的两倍，所以「4 个半角空格父行 + 3 个全角空格子行」
        在屏幕上子行明显更深，字符数却是 3 < 4 —— 折叠判定认为子行没缩进，
        整块折不起来，或者折到一半提前截断（块尾被切在中间，剩下的行裸露）。
        改成按显示宽度比，和用户眼睛看到的一致。

        **制表符按 制表宽 算**（默认 4）。
        以前按 1 算，理由是「这是静态方法，拿不到用户的制表宽设置」。
        但这个理由不成立 —— 折叠判定本来就在实例方法里跑，
        而 `self.制表宽` 一直在（`设制表宽` 会同步改它）。

        而且不修会**越来越糟**：
        0.3.2 起核语言把「行首 Tab」折成 **4 个空格**
        （Python 解析行首 Tab 按 8 列，跟编辑器显示的 4 列对不上）。
        于是折成 4 空格之后，Python 认 4 列、编辑器仍按 1 列算
        → 折叠判定与实际缩进差得更多，整块折不起来。

        折成空格之后行首不再有 Tab，「制表符算几列」这件事
        在**核语言源文件**里基本不影响了；但用户可能写别的语言、
        或者直接用 Tab 缩进的 .xht，所以还是按制表宽算，与屏幕一致。
        """
        # 实现：先让 lstrip 在 C 层量出前导空白长度（比逐字符 Python
        # 循环快一两个数量级，病态长缩进行从 0.9 秒降到毫秒级），
        # 再只对这段前缀数全角空格与制表符。
        前长 = len(文本) - len(文本.lstrip(" \t\u3000"))
        if 前长 == 0:
            return 0
        缩进段 = 文本[:前长]
        制表数 = 缩进段.count("\t")
        if not 制表数:
            # 没有制表符：半角/全角各算 1，全角额外再加 1，合计 2
            return 前长 + 缩进段.count("\u3000")
        宽 = max(1, int(制表宽 or 4))
        # 有制表符：制表符占「到下一个制表位」的宽度 ——
        # Qt 的制表位是对齐到 制表宽 的整数倍，不是每个都占满 制表宽 列。
        列 = 0
        for 字 in 缩进段:
            if 字 == "\t":
                列 += 宽 - (列 % 宽)
            elif 字 == "\u3000":
                列 += 2
            else:
                列 += 1
        return 列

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

    @staticmethod
    def 是块开头(文本, 起始引号=None):
        """这一行是不是一个块的开头（以冒号结尾）。

        判定口径统一走 核.扫描行：先切掉行尾注释，再看最后一个有效字符
        是不是冒号。之前是 剥.find("核核") 直接切 —— 既不认「核核紧贴」
        的边界规则，也会把字符串里的「核核」当注释开头，和翻译器说法不同；
        而且字符串里的冒号（核说("a:")）会被误判成块开头。

        **`起始引号` 必须传进来**（P1-11）。一行若从一开始就处在某个
        三引号串内部（上一行开了没关），那么整行都是字符串内容：
        里面以冒号结尾的行（`注意：`、docstring 里的小标题）本来只是文字，
        以前会被判成折叠头 —— 折叠一把就把字符串内容藏了，
        回车也会在那行后面多插一级缩进（`_自动缩进` 用的是同一个判定）。
        扫描行 的 `起始引号` 参数本来就是干这个的，这里接上即可。
        """
        串区, 注释起, _ = 核.扫描行(文本, 起始引号)
        剥 = 文本[:注释起] if 注释起 >= 0 else 文本
        剥 = 剥.rstrip()
        if not 剥:
            return False
        位 = len(剥) - 1
        if any(起 <= 位 < 止 for 起, 止 in 串区):
            return False
        # 整行都在字符串里时，冒号只是字符串内容（扫描行 会把整行划进串区，
        # 上面那条 any 已经处理；这里再挡一次「行首已处于串内」的退化情形，
        # 比如行首是串内容、行尾恰好是收尾引号 + 冒号）。
        if 起始引号 is not None and not 串区:
            return False
        return 剥.endswith("：") or 剥.endswith(":")

    def 折叠区(self, 块):
        """返回该块能折起来的最后一行号（含），不能折则 None。

        三种结构按顺序判定：冒号块 → 三引号串 → 括号块。
        冒号块结果缓存在块上（见 折叠数据）；后两种的边界随内容变动
        （区域内多打一个 `[` 或多一句三引号，后面全部错位），缓存不可靠，直接现算。
        """
        if 块 is None or not 块.isValid():
            return None
        文本 = 块.text()

        # 冒号块优先：`核定义 f()：` 这种既不是跨行括号，也该走缩进规则。
        # 传 _起始串(块)：这一块若从三引号串内部开始，整行都是字符串内容，
        # 里面以冒号结尾的行不该变成折叠头（P1-11）。
        if self.是块开头(文本, self._起始串(块)):
            return self._冒号块区(块, 文本)

        # 三引号串其次：字符串里的括号/冒号都不是代码，必须排在括号块前面
        止 = self._三引号区(块, 文本)
        if 止 is not None:
            return 止

        # 括号块：本行开了括号却没在本行配平
        净, 首开 = self._本行括号净值(文本, 块)
        if 净 > 0 and 首开 >= 0:
            止 = self._算括号区(块, 净)
            # 区域只有一行时折起来省不到东西，不值得给个三角
            if 止 is None or 止 <= 块.blockNumber():
                return None
            数据 = self._数据(块)
            if 数据 is not None:
                # 括号区不缓存，但要把冒号块留下的旧缓存清掉，
                # 否则这一块万一以前是冒号块，_缓存边界 会拿旧值骗人
                数据.区头文本 = None
                数据.区止块 = None
                数据.区界块 = None
            return 止
        return None

    def _三引号区(self, 块, 文本):
        """本行开了三引号却没关 → 返回折叠区最后一行号；否则 None。

        形如「x = 核 后接三个双引号」的头行可折叠，中间每一行收进折叠区，
        纯收尾行（单独一行只有三个双引号）留在外面，跟括号块一个规矩：

            头行     x = 核 加三个双引号      ← 可折
            中间1        甲                  ← 折起来的
            中间2        乙                  ←
            收尾     三个双引号              ← 纯收尾行露在外面

        收尾规则与括号块一致（`_是纯收尾行`）：单独一行的收尾引号留在外面，
        折起来还能看出这段是什么结束的；收尾引号与内容同行（`乙` 后紧跟
        三个双引号）时，那一行整个纳入折叠区。

        本行若从上一行的串内部起步，则它不是「开头」，不产生折叠区。
        """
        if self._起始串(块):
            return None
        串区, 注释起, 未闭合 = 核.扫描行(文本)
        # 本行末尾仍未闭合的三引号，就是这一块的开头
        if not 未闭合 or len(未闭合) != 3:
            return None
        # 同一行里后面又被注释截了？`扫描行` 遇注释就不再报未闭合，无需处理
        _ = 串区, 注释起
        止 = self._算三引号区(块, 未闭合)
        if 止 is None or 止 <= 块.blockNumber():
            return None
        return 止

    def _算三引号区(self, 块, 引号):
        """向下找到闭合这个三引号串的那一行，返回折叠区最后一行号（含）。"""
        止 = 块.blockNumber()
        当前 = 块.next()
        while 当前.isValid():
            文本 = 当前.text()
            _, _, 未闭合 = 核.扫描行(文本, 引号)
            if not 未闭合:
                # 就在这一行闭合了：纯收尾行让出去，否则整行算进区域
                if self._是纯收尾行(文本):
                    return 止 if 止 > 块.blockNumber() else None
                return 当前.blockNumber()
            if 文本.strip():
                止 = 当前.blockNumber()
            当前 = 当前.next()
        # 一直没闭合（写了一半）：折到文末
        return 止 if 止 > 块.blockNumber() else None


    def _冒号块区(self, 块, 文本):
        """冒号块（缩进行为块体）的折叠区，带缓存。"""
        # **必须 需要时新建**：以前是 `_数据(块)`（默认不新建），而普通块本来
        # 就没有 userData —— 于是算出来的区域根本没地方存，每一次 折叠区()
        # 都从头往下扫一遍。全部折叠 / 应用折叠 会对每一块各调一次，
        # 一篇 N 行的文件就是 O(N²)：实测 2000 行要 0.4s、8000 行要 7s。
        # 建一份 折叠数据（几十字节）就能命中缓存，代价可以忽略。
        数据 = self._数据(块, 需要时新建=True)
        命中 = self._缓存边界(块, 数据, 文本)
        if 命中 is not None:
            return 命中
        止, 界块 = self._算折叠区(块, 文本)
        if 数据 is not None:
            文档 = self.document()
            数据.区头文本 = 文本
            数据.区止块 = 文档.findBlockByNumber(止) if 止 is not None else None
            数据.区界块 = 界块
        return 止

    def _算括号区(self, 块, 首行净):
        """向下扫到括号配平，返回区域最后一行号（含）；配不平则算到文末。

        收尾边界停在**纯收尾行的前一行**，让 `]` 留在外面：
            x = [           ← 头，可折
                1,          ← 折起来的
                2,          ←
            ]               ← 露在外面
        和 PyCharm 一致：折起来还能看出「这段是什么结束的」。
        收尾括号与最后一项同行（`2]`）时，那一行整个留在外面。

        跨行三引号串里的括号不算数 —— 逐行带上 起始引号 续扫，
        和 核.扫描行 的口径保持一致。
        """
        净 = 首行净
        止 = 块.blockNumber()
        起始引号 = None
        当前 = 块.next()
        while 当前.isValid():
            文本 = 当前.text()
            串区, 注释起, 未闭合 = 核.扫描行(文本, 起始引号)
            起始引号 = 未闭合

            def 在串里(位, _区=串区):
                return any(起 <= 位 < 止 for 起, 止 in _区)

            行净 = 0
            到 = 注释起 if 注释起 >= 0 else len(文本)
            for 位 in range(到):
                if 在串里(位):
                    continue
                行净 += self._括号方向(文本[位])
            净 += 行净
            if 净 <= 0:
                # 配平落在这一行：纯收尾行就让出去，否则这一行也算进区域
                if self._是纯收尾行(文本):
                    return 止 if 止 >= 块.blockNumber() else None
                return 当前.blockNumber()
            if 文本.strip():
                止 = 当前.blockNumber()
            当前 = 当前.next()
        return 止 if 止 >= 块.blockNumber() else None

    def _是纯收尾行(self, 文本):
        """这一行除了闭括号（和可能的尾逗号、注释）没有别的内容？

            ]           ← 是
            ],          ← 是
            ] 核核 注    ← 是
        2]              ← 否（有内容，整行留下才有意义）

        只有「是」的那些才让出折叠区，露在折起来的外面。
        """
        串区, 注释起, _ = 核.扫描行(文本)

        def 在串里(位):
            return any(起 <= 位 < 止 for 起, 止 in 串区)

        到 = 注释起 if 注释起 >= 0 else len(文本)
        有内容 = False
        for 位 in range(到):
            c = 文本[位]
            if c.isspace() or 在串里(位):
                continue
            if self._括号方向(c) < 0 or c == ",":
                continue
            有内容 = True
            break
        return not 有内容


    def _缓存边界(self, 块, 数据, 文本):
        """缓存仍成立时返回缓存的止行号；不成立返回 None。"""
        if 数据 is None or 数据.区头文本 != 文本 or 数据.区止块 is None:
            return None
        if not 数据.区止块.isValid():
            return None
        编辑 = getattr(self, "_编辑位置", -1)
        if 编辑 < 0:
            # 没记到改动位置（_文本变化 从没跑过、或改走置文本）——
            # 按 _文本变化 里写的口径「拿不到就别用缓存」一律判失效。
            # 不能只写 `编辑 < 块.position()`：-1 也满足它，
            # 于是第一块（position 0）会拿旧缓存去骗人。
            return None
        if 编辑 < 块.position():
            # 改动在本行之前：本行自己的区域没有任何理由改变
            return 数据.区止块.blockNumber()
        界块 = 数据.区界块
        if 界块 is None:
            # 区域一直延伸到文末，只要本行之后被改过就不敢复用
            return None
        if not 界块.isValid():
            return None
        # 边界那一行**自己**被改过也要重算（本轮补）。
        #
        # 以前只判 `编辑 < 界块.position()`，于是「在边界行行首敲一个空格」
        # （编辑位置 = 界起+1）会被当成「改动在区域之外」直接复用旧值：
        # 边界行缩进变深、本该并进折叠区，却要等下一次别的改动才更新。
        # 现在把「边界行整行的字符区间」都算作失效区，代价只是
        # 编辑边界行时多扫一次（本来就少见），换来折叠区永远跟手。
        界起 = 界块.position()
        界末 = 界起 + max(0, 界块.length() - 1)
        if 编辑 <= 界末:
            # 改动落在区域内、尾随空行里，或边界这一行上 —— 结论可能变
            return None
        return 数据.区止块.blockNumber()

    def _算折叠区(self, 块, 文本):
        """真正向下扫一遍，返回 (止行号或 None, 界块或 None)。"""
        # 制表宽跟着实例走（用户可在设置里改）—— 折叠判定、屏幕显示、
        # Python 解析（行首 Tab 折成 4 空格）三处用同一个宽度。
        制表宽 = max(1, int(getattr(self, "制表宽", 4) or 4))
        缩进 = self.缩进数(文本, 制表宽)
        起 = 块.blockNumber() + 1
        止 = -1
        当前 = self.document().findBlockByNumber(起)
        while 当前.isValid():
            行 = 当前.text()
            if not 行.strip():
                # 空行先跳过，但只有它后面还有更深缩进的行时才纳入范围
                下一 = 当前.next()
                while 下一.isValid() and not 下一.text().strip():
                    下一 = 下一.next()
                # 用「是否不大于」而不是「缩进数 >」：语义等价，但深缩进时
                # 不必把一个 1000 空格的行首数完（见 缩进是否不大于 的说明）。
                if 下一.isValid() and not self.缩进是否不大于_快(
                        下一.text(), 缩进, 制表宽):
                    止 = 当前.blockNumber()
                    当前 = 当前.next()
                    continue
                return (止 if 止 >= 起 else None), (下一 if 下一.isValid() else None)
            if self.缩进是否不大于_快(行, 缩进, 制表宽):
                return (止 if 止 >= 起 else None), 当前
            止 = 当前.blockNumber()
            当前 = 当前.next()
        return (止 if 止 >= 起 else None), None

    def 可折叠(self, 块):
        return self.折叠区(块) is not None

    def _数据(self, 块, 需要时新建=False):
        """取块上的折叠数据（可选地在没有时创建）。"""
        if 块 is None or not 块.isValid():
            return None
        数据 = 块.userData()
        if 数据 is None and 需要时新建:
            数据 = 折叠数据()
            块.setUserData(数据)
        return 数据

    def 已折叠(self, 块):
        数据 = self._数据(块)
        return bool(数据 is not None and 数据.折叠)

    def 切换折叠(self, 块):
        """展开/折起这一块。"""
        if not self.可折叠(块):
            return
        if self.已折叠(块):
            self._数据(块).折叠 = False
        else:
            self._数据(块, 需要时新建=True).折叠 = True
            # 折叠前先把光标移出这一块，否则光标会停在看不见的行上
            self.移出折叠区(块)
        self.应用折叠()
        self.行号.update()
        self.viewport().update()

    def 移出折叠区(self, 开头块):
        """若光标正落在即将折起的范围内，把它挪到块开头那一行。"""
        止 = self.折叠区(开头块)
        if 止 is None:
            return
        游 = self.textCursor()
        行 = 游.blockNumber()
        if 开头块.blockNumber() < 行 <= 止:
            新 = QTextCursor(开头块)
            新.movePosition(QTextCursor.EndOfBlock)
            self.setTextCursor(新)

    def 全部展开(self):
        """把所有折叠都展开。"""
        块 = self.document().firstBlock()
        改了 = False
        while 块.isValid():
            数据 = 块.userData()
            if 数据 is not None and getattr(数据, "折叠", False):
                数据.折叠 = False
                改了 = True
            块 = 块.next()
        if 改了:
            self.应用折叠()
            self.行号.update()
            self.viewport().update()
        else:
            self._折叠数 = 0

    def 全部折叠(self):
        """把所有可折叠的块都折起来。"""
        块 = self.document().firstBlock()
        有 = False
        while 块.isValid():
            if self.可折叠(块):
                self._数据(块, 需要时新建=True).折叠 = True
                有 = True
            块 = 块.next()
        if 有:
            # 光标可能落在被折起的行上，先挪到文末（可见）
            游 = self.textCursor()
            游.movePosition(QTextCursor.End)
            self.setTextCursor(游)
            self.应用折叠()
            # 文末那一块本身也可能被折起来（文件末尾没有换行时尤其常见），
            # 那样光标就停在隐藏块上了（P1-16）——再挪到最近的可见块。
            self._挪到可见块()
            self.行号.update()
            self.viewport().update()

    def 应用折叠(self):
        """按每块的折叠标记重新设置可见性。

        先假定全部可见再逐块隐藏：折叠区域在编辑后会变（缩进改了、
        冒号删了），只往里加不往外放的话，展开之后那些行仍然是隐藏的。

        **性能**：折叠范围缓存在块上（见 折叠区），所以本函数的成本就剩
        一次遍历。遍历本身没法省（每一块的可见性都要确认），但
        `_文档重排`（markContentsDirty 全文 + 重排）只在可见性**真的变了**
        时才做 —— 以前每敲一键都无条件要求整篇重排，这是最贵的一环。
        注意不能用 QTextBlock.isVisible() 判断「当前是什么状态」：
        控件自身隐藏时它会一律返回 False，拿它比对会把每次都判成「变了」，
        反而让所有块被重新设一遍；所以自己留一份上次的结果（_可见表）。
        """
        文档 = self.document()
        块 = 文档.firstBlock()
        折叠中 = 0          # 还需要隐藏到第几块
        个数 = 0
        新表 = []
        while 块.isValid():
            号 = 块.blockNumber()
            if 折叠中 and 号 > 折叠中:
                折叠中 = 0
            要藏 = bool(折叠中)
            if not 要藏:
                数据 = 块.userData()
                if 数据 is not None and getattr(数据, "折叠", False):
                    止 = self.折叠区(块)
                    if 止 is not None:
                        折叠中 = 止
                        个数 += 1
                    else:
                        # 已经不是一个块开头了（比如冒号被删了），清掉标记
                        数据.折叠 = False
            可见 = not 要藏
            新表.append(可见)
            块.setVisible(可见)
            块 = 块.next()
        self._折叠数 = 个数
        if 新表 != getattr(self, "_可见表", None):
            self._可见表 = 新表
            self._文档重排()

    def _文档重排(self):
        """让 Qt 按新的可见性重新排版。

        setVisible 只改标记，不会自动重算文档高度 —— 不通知的话
        被折起来的行仍然占着位置（或者反过来，展开后不占位）。
        """
        文档 = self.document()
        try:
            文档.markContentsDirty(0, 文档.characterCount())
        except (AttributeError, TypeError):
            pass
        框 = self.viewport()
        框.update()
        self._更新行号宽()

    def _块在y(self, y):
        """行号栏里这个 y 坐标对应哪个块（用于命中测试）。"""
        编辑器 = self
        块 = 编辑器.firstVisibleBlock()
        偏移 = 编辑器.viewport().y() - self.y()
        # 文末以下的空白先 O(1) 判掉（本轮补）。
        #
        # 以前这里只靠循环里跳块，坐标落在文末下方时（行号栏底部那片空）
        # 会从当前可见块一路扫到文末才能确认「没有块」——2 万行的文件
        # 一次 35ms，mouseMove 每动一下都卡一下。现在先拿**末块**的
        # 位置比一下：越过它就直接判空，循环只剩正常命中路径。
        末块 = 编辑器.document().lastBlock()
        if 末块.isValid():
            末顶 = (
                int(
                    编辑器.blockBoundingGeometry(末块)
                    .translated(编辑器.contentOffset())
                    .top()
                )
                + 偏移
            )
            if y >= 末顶 + max(0, int(编辑器.blockBoundingRect(末块).height())):
                return None
        顶 = (
            int(
                编辑器.blockBoundingGeometry(块)
                .translated(编辑器.contentOffset())
                .top()
            )
            + 偏移
        )
        安全 = 0
        while 块.isValid() and 安全 < 20000:
            高 = int(编辑器.blockBoundingRect(块).height())
            下 = 顶 + max(高, 0)
            if 顶 <= y < 下:
                return 块
            # 已经越过 y 就收工（本轮补）。块顶坐标只增不减，
            # 一行行往下扫到文末毫无意义 —— 鼠标停在行号栏下方那片
            # **空白区**时，以前会把从首行到文末的所有块全扫一遍
            # （大文件里每次 mouseMove 都扫几万个块，移到空白处就卡）。
            if 顶 > y:
                break
            # 被折起来的块高度为 0，跳过时不算命中也别死循环
            顶 = 下
            块 = 块.next()
            安全 += 1
        return None

    # —— 行号 ——

    def _更新行号宽(self, _=None):
        # 行数变多时把行号栏加宽，避免正文被挤在行号下面
        try:
            self.行号.按行号调整宽度(self.blockCount())
        except (AttributeError, RuntimeError):
            pass
        # 用「是否被隐藏」判断，不能用 isVisible()：
        # 编辑器还没显示到屏幕上时 isVisible() 是 False，会算出左边距 0，
        # 结果正文贴着最左边画、和行号栏重叠（看起来就是「行首被吞」）。
        左边距 = 0 if getattr(self, "_行号隐藏", False) else self.行号.宽度
        self.setViewportMargins(左边距, 0, 0, 0)

    def 重设行号边距(self):
        """样式表一改，Qt 会把 viewportMargins 重置掉，必须重新设一次。

        现象：换主题后文字突然贴到最左边、和行号栏叠在一起，
        看起来像每行开头被切掉了几个字（用户报的「每行吞字」）。
        """
        self._更新行号宽()
        try:
            区 = self.contentsRect()
            self.行号.setGeometry(
                QRect(区.left(), 区.top(), self.行号.宽度, 区.height())
            )
        except (AttributeError, RuntimeError):
            pass

    def _更新行号区(self, 矩形, 滚动):
        if 滚动:
            self.行号.scroll(0, 滚动)
        else:
            self.行号.update(0, 矩形.y(), self.行号.width(), 矩形.height())

    def resizeEvent(self, 事件):
        super().resizeEvent(事件)
        self.隐藏补全()      # 视口大小变了，候选弹层的位置/边界不再准
        self._摆占位层()      # 视口大小变了，占位层要重新摆
        区 = self.contentsRect()
        self.行号.setGeometry(QRect(区.left(), 区.top(), self.行号.宽度, 区.height()))

    def 当前行号(self):
        """光标所在块的**块号（0 起）**，不是给人看的行号。

        名字有坑：`当前行列()` 返回的是 1 起的行/列（给状态栏用），
        这个返回的是 QTextCursor.blockNumber()，直接喂 findBlockByNumber
        才对。给它减 1 会整行错位（补当前行高亮边时踩过）。
        """
        return self.textCursor().blockNumber()

    # —— 当前行高亮 + 缩进参考线 ——

    def _当前行变化(self):
        色 = self.主窗.主题
        选区 = QTextEdit.ExtraSelection()
        选区.format.setBackground(QColor(色["当前行"]))
        # 整行填充（而不是只给字上底色）。
        # ⚠️ 这里以前写的是魔数 0x100000（=1048576），那是**错的**：
        # QTextFormat.FullWidthSelection 的真实值是 24576（0x6000）。
        # 查不到的属性 Qt 直接忽略，于是当前行高亮只剩「文字背景色」——
        # 采样实测整行像素全是编辑器底色，等于完全没有这个功能。
        # 用枚举本身，别再抄魔数。
        选区.format.setProperty(QTextFormat.FullWidthSelection, True)
        选区.cursor = self.textCursor()
        选区.cursor.clearSelection()
        self._当前行选区 = 选区
        self._刷新额外选区()
        # 安全网：光标万一落到被折起来的行上（Ctrl+End、查找定位、
        # 撤销都可能），就把那一块展开 —— 绝不能让人在看不见的行上打字。
        self._展开光标处的折叠()
        self.光标移动.emit()

    def _展开光标处的折叠(self):
        if not getattr(self, "_折叠数", 0):
            return
        块 = self.textCursor().block()
        if 块.isValid() and not 块.isVisible():
            self._展开含此块的折叠(块.blockNumber())

    def _展开含此块的折叠(self, 行号):
        """把**所有**覆盖了这一行的折叠都展开（P1-16）。

        折叠可以嵌套：先折内层、再折外层，光标落到内层那些行上时，
        只展开第一个覆盖它的折叠是不够的 —— 外层展开之后内层仍然折着，
        目标行还是看不见，光标停在不可见行上。

        以前这里 `return` 在第一个命中的折叠上。现在一直展开到
        「这一行在所有折叠之外」为止；展开会互相影响（外层展开后
        内层的 折叠区 才会被重新计算），所以每展开一个就重新扫一遍。
        """
        安全 = 0
        while 安全 < 64:
            安全 += 1
            展开了一个 = False
            块 = self.document().firstBlock()
            while 块.isValid():
                数据 = 块.userData()
                if (
                    数据 is not None
                    and getattr(数据, "折叠", False)
                    and 块.blockNumber() < 行号
                ):
                    止 = self.折叠区(块)
                    if 止 is not None and 行号 <= 止:
                        数据.折叠 = False
                        self.应用折叠()
                        self.行号.update()
                        展开了一个 = True
                        break
                块 = 块.next()
            if not 展开了一个:
                return

    def _挪到可见块(self):
        """把光标挪到最近的可见块上（P1-16）。

        全部折叠 之后，文末的最后一块可能正好被折起来 —— 以前是把光标
        移到 `End`，于是停在一个**看不见的行**上：用户接着打字，
        字打进了被折叠的区域，屏幕上什么也看不到。
        """
        可见表 = getattr(self, "_可见表", None)
        文档 = self.document()
        if not 可见表 or len(可见表) != 文档.blockCount():
            return
        游 = self.textCursor()
        号 = 游.blockNumber()
        if 0 <= 号 < len(可见表) and 可见表[号]:
            return
        # 往上找最近的可见块；找不到就往下找；都没有就回文首
        目标 = None
        for i in range(号, -1, -1):
            if 可见表[i]:
                目标 = i
                break
        if 目标 is None:
            for i in range(号, len(可见表)):
                if 可见表[i]:
                    目标 = i
                    break
        if 目标 is None:
            目标 = 0
        新 = QTextCursor(文档.findBlockByNumber(目标))
        self.setTextCursor(新)

    def _文本变化(self):
        """文本变了。这里只做最轻的记账，重的 UI 更新一律延后。

        教训：以前在这里同步调 `更新状态栏()` 和 `_刷新标题()`，
        它们会改状态栏文字和窗口标题，引起重排重绘并重入事件循环；
        连续快速输入（尤其配合输入法）时会丢字，用户看到的就是「吞字」。
        现在改成去抖：无论触发多少次，只在一个事件循环之后做一次。
        """
        if getattr(self, "_载入中", False):
            return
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
        顶, 高 = int(矩.top()), int(矩.height())
        if 高 <= 0:
            return
        色 = QColor(self.主窗.主题["当前行"])
        宽 = self.viewport().width()
        绘 = QPainter(self.viewport())
        if self.horizontalScrollBar().value() == 0:
            绘.fillRect(0, 顶, 边, 高, 色)
        绘.fillRect(max(0, 宽 - 边), 顶, 边, 高, 色)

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
        字宽 = QFontMetrics(self.font()).horizontalAdvance(" ")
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

    def _自动配对(self, 左, 右):
        """插入一对括号；若选中了文字，则把选区包起来。

        包住选区的做法：先在选区起止各插一个符号（从后往前插，
        这样前面的偏移不受影响），再恢复原来的选区。
        """
        游 = self.textCursor()
        if 游.hasSelection():
            起 = 游.selectionStart()
            止 = 游.selectionEnd()
            文档 = self.document()
            # 两个符号算**一次**编辑：不加 edit block 的话，Ctrl+Z 只撤掉
            # 后插的那一个，用户按一次撤销得到的是半个括号。
            游.beginEditBlock()
            # 先插右边，再插左边，位置才不会互相影响
            尾 = QTextCursor(文档)
            尾.setPosition(止)
            尾.insertText(右)
            头 = QTextCursor(文档)
            头.setPosition(起)
            头.insertText(左)
            游.endEditBlock()
            # 恢复选中中间那段
            新 = QTextCursor(文档)
            新.setPosition(起 + 1)
            新.setPosition(止 + 1, QTextCursor.KeepAnchor)
            self.setTextCursor(新)
            return
        # 右半边带上「这是编辑器插的」标记，退格时靠它判断能不能连左半边一起删。
        # 标记只打在**右边**：打左边的话，用户在括号里继续输入时
        # 新字符会从左边继承格式，标记就污染到正常文字上了。
        标记 = QTextCharFormat()
        标记.setProperty(self._配对标记, 1)
        # 一对括号 = 一次撤销。以前两次 insertText 是两个撤销步，
        # 实测 `甲 = ` 按 ( 得到 `甲 = ()`，Ctrl+Z 之后剩 `甲 = (` ——
        # 孤零零半个括号，还得再按一次才干净。
        游.beginEditBlock()
        游.insertText(左)
        游.insertText(右, 标记)
        游.endEditBlock()
        游.movePosition(QTextCursor.Left)
        self.setTextCursor(游)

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

    def _缩进选中行(self, 方向):
        光标 = self.textCursor()
        起 = self.document().findBlock(光标.selectionStart()).blockNumber()
        止位 = 光标.selectionEnd()
        止块 = self.document().findBlock(止位)
        止 = 止块.blockNumber()
        # 选区正好停在某一行**行首**时，那一行其实一个字都没被选中。
        # 而「Shift+↓ 选中一整行」得到的选区恰恰就是这种形状 ——
        # 以前把它也算进去，用户想缩进第 1 行，结果第 1、2 行一起缩了。
        # 只有选区确实跨了行才退让，光标停在行首的单击不算。
        if 光标.hasSelection() and 止 > 起 and 止位 == 止块.position():
            止 -= 1
        游标 = self.textCursor()
        游标.beginEditBlock()
        空格 = " " * self.制表宽
        for 行 in range(起, 止 + 1):
            块 = self.document().findBlockByNumber(行)
            游 = QTextCursor(块)
            if 方向 > 0:
                游.insertText(空格)
                continue
            # 退缩进：按**显示列**退掉最多一级，而不是只认「正好 4 个空格」
            # 或「正好一个制表符」。以前不足一级的缩进（粘来的 2 空格代码、
            # 手打不齐的 1/3 个空格）、全角空格、空格+制表符混排，
            # Shift+Tab 一律没反应，用户只能手工删。
            文 = 块.text()
            删 = 0
            列 = 0
            for 字 in 文:
                if 字 == "\t":
                    宽 = self.制表宽 - (列 % self.制表宽)
                elif 字 == " ":
                    宽 = 1
                elif 字 == "\u3000":
                    宽 = 2
                else:
                    break
                # 已经退掉一些、再退就超过一级了 → 到此为止。
                # 制表符不能只删半个，所以整颗要么退要么留。
                if 删 and 列 + 宽 > self.制表宽:
                    break
                列 += 宽
                删 += 1
                if 列 >= self.制表宽:
                    break
            if 删:
                游.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, 删)
                游.removeSelectedText()
        游标.endEditBlock()

    # —— 注释切换 ——

    #: 认得的注释前缀。核语言用「核核 」，英文「#」也照样能用（见 说明.md），
    #: 所以切换注释两种都要认 —— 以前只认「核核 」，
    #: 英文 # 注释行永远被当成「没注释」，在混排文件里行为不一致。
    注释前缀 = ("核核 ", "#", "# ")

    @classmethod
    def _取注释前缀(cls, 文):
        """这一行的注释前缀（去掉缩进后看）；不是注释行则返回 None。

        「核核」到底算不算注释，**直接问内核**（核.是核核注释），不再
        自己写一套「后面必须不是标识符字符」的近似判据：
        两套判据必然漂移 —— `核核这是一条注释`（中文注释常不带空格）
        内核按注释处理，编辑器却认不出来，于是切换注释时给它**再套一层**
        `核核 核核这是…`；反过来 `核核甲 = 1` 内核当变量，编辑器早就不该
        当注释。同一个文件两种说法，用户来回切注释就看到越套越深。
        """
        剥 = 文.lstrip()
        if 剥.startswith("核核"):
            if 核.是核核注释(剥, 0):
                return "核核"
        if 剥.startswith("#"):
            return "#"
        return None

    def 切换注释(self):
        """给选中的行加/去注释。

        两条硬规矩 —— 破坏代码的两条路：

        1. **跨行字符串里的内容不能动**。多行三引号串的中间几行在语法上
           是字符串的一部分，在那里插一个「核核 」会直接改掉程序的输出。
           实测：
               核说(\"\"\"第一行
               # 井号行
               第三行\"\"\")
           切一次就变成「核核 第三行\"\"\"」—— 程序输出当场变了。
           所以整行注释只对「不落在跨行串里、也不在行尾留下未闭合引号」
           的行做（见 _标出字符串的块）；单行字符串整行加/去注释不会改动
           字符串本身，照常可用。

        2. **已经是注释的行不要套第二层**。「核核 已有」再加一次会变成
           「核核 核核 已有」，之后再也去不掉。

        注释前缀统一用「核核 」（核语言自己的写法），不再按行混用 # ——
        同一个文件里有的行是 #、有的行是 核核，来回切注释就会漂移。
        """
        光标 = self.textCursor()
        起 = self.document().findBlock(光标.selectionStart()).blockNumber()
        止位 = 光标.selectionEnd()
        止块 = self.document().findBlock(止位)
        止 = 止块.blockNumber()
        # 和 _缩进选中行 同一条规矩：选区正好停在下一行行首时，那一行
        # 一个字都没被选中。Shift+↓ 选中一整行就是这个形状，以前会把
        # 下一行也一起注释掉 —— 用户只选了一行，却看到两行变了。
        if 光标.hasSelection() and 止 > 起 and 止位 == 止块.position():
            止 -= 1
        块们 = [self.document().findBlockByNumber(i) for i in range(起, 止 + 1)]
        有内容 = [b for b in 块们 if b.text().strip()]
        if not 有内容:
            return
        # 先算每一行「哪些字符在字符串里」。
        # 多行三引号串会跨块，所以要按块序号记住「上一块结束时字符串还没闭合」。
        串行 = self._标出字符串的块(块们)
        # 被字符串保护、一个字符都不许动的行，**不参与「是否全是注释」的判定**。
        #
        # 以前这里给它们记了个 None 并算进 all()：
        #   前缀们 = [None if 串行.get(号) else self._取注释前缀(文) ...]
        #   全注释 = all(p is not None for p in 前缀们)
        # 只要有**一行**被保护，全注释就恒为 False —— 永远走「加注释」分支，
        # 而「已经注释的行不再套第二层」那条规矩又把加过的行跳过。
        # 结果就是：能加上注释，却再也去不掉。
        # 实测选区含 `核说("hi")` 这类字符串行时，连切三次内容一动不动。
        受保护 = [b.blockNumber() in 串行 for b in 有内容]
        前缀 = [
            None if 保护 else self._取注释前缀(b.text())
            for b, 保护 in zip(有内容, 受保护)
        ]
        # 全注释 = 每一行**能动**的都已经是注释行。
        #   · 被保护的行不算（它们本来就动不了，算进来会锁死上面那种状态）；
        #   · 全部行都被保护时，可动集合是空的 —— all(空) 为 True，
        #     走「去注释」分支，而那里每一行都会被 continue 跳过，等于什么都没做。
        #     这正好是我们要的：整段都是字符串时，切换注释是个安全的空操作。
        # 另外「以前只判全是同一种前缀」的旧毛病也要保住：
        #   核说(1)          ← 代码
        #   核核 已有         ← 已经是注释
        # 这种混合块会被当成「要加注释」，给已经有注释的那行**再加一层** ——
        # 变成「核核 核核 已有」，第二次切换又只去掉一个，注释再也去不掉。
        可动前缀 = [p for p, 保护 in zip(前缀, 受保护) if not 保护]
        全注释 = all(p is not None for p in 可动前缀)
        游标 = self.textCursor()
        游标.beginEditBlock()
        for 块 in 块们:
            文 = 块.text()
            if not 文.strip():
                continue
            编号 = 块.blockNumber()
            if 编号 in 串行:
                # 这一行在字符串里：一个字符都不能动
                continue
            缩进 = len(文) - len(文.lstrip())
            体 = 文[缩进:]
            游 = QTextCursor(块)
            if 全注释:
                # 去掉注释前缀。原来是「核核 abc」就只去掉「核核 」，
                # 原来是「# abc」就只去掉「#」和它后面那个空格。
                去掉 = 体
                if 去掉.startswith("核核"):
                    去掉 = 去掉[2:]
                    if 去掉.startswith(" "):
                        去掉 = 去掉[1:]
                elif 去掉.startswith("#"):
                    去掉 = 去掉[1:]
                    if 去掉.startswith(" "):
                        去掉 = 去掉[1:]
                新文 = 文[:缩进] + 去掉
                游.movePosition(QTextCursor.StartOfBlock)
                游.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                游.insertText(新文)
            else:
                # 已经是注释的行不动 —— 再套一层就再也去不掉了。
                if self._取注释前缀(体) is not None:
                    continue
                游.movePosition(QTextCursor.StartOfBlock)
                游.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, 缩进)
                游.insertText("核核 ")
        游标.endEditBlock()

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

    # —— 查找 ——

    def 查找下一个(self, 词, 区分大小写=False):
        """从当前光标往下找；找不到就绕回文首再找一次。

        绕回时**不能**把光标留在文首 —— 以前是 movePosition(Start) 之后
        接着 find()，find 失败时光标就停在文件开头了。用户在第 500 行
        搜一个不存在的词，会看到文档「嗖」地滚回顶部、当前行高亮跳到第一行，
        像是搜索把编辑器重置了。真正找到才该移动光标。
        """
        if not 词:
            return False
        旗 = QTextDocument.FindFlag(0)
        if 区分大小写:
            旗 = QTextDocument.FindCaseSensitively
        if self.find(词, 旗):
            return True
        # 绕回文首再试：先记下原位置，找不到就还原。
        原位 = self.textCursor().position()
        游 = self.textCursor()
        游.movePosition(QTextCursor.Start)
        self.setTextCursor(游)
        if self.find(词, 旗):
            return True
        # 没找到：把光标挪回原处，别留下「跳到文首」的副作用。
        回 = self.textCursor()
        回.setPosition(原位)
        self.setTextCursor(回)
        return False

    def 替换当前(self, 查找词, 替换词, 区分大小写=False):
        """替换当前选中的匹配项（没有选中就先找一个）。

        区分大小写必须一路传下来：查找用精确旗标定位、替换却按
        不敏感口径认选中项，两边口径不一致，替换会换掉用户没看到的词。
        """
        游 = self.textCursor()
        选中 = 游.selectedText()
        符合 = (选中 == 查找词) if 区分大小写 else (选中.casefold() == 查找词.casefold())
        if not 游.hasSelection() or not 符合:
            if not self.查找下一个(查找词, 区分大小写):
                return False
            游 = self.textCursor()
        游.insertText(替换词)
        self.setTextCursor(游)
        return True

    def 全部替换(self, 查找词, 替换词, 区分大小写=False):
        """替换全部匹配项，返回替换次数。

        实现要点：**循环里不调 setTextCursor**。
        以前每找一个就把游标设给编辑器，于是 500 处替换会触发 500 次
        「当前行变化 → 整行高亮重算 → 光标移动信号 → 状态栏刷新」，
        界面还会一路跟着滚到底 —— 替换期间整个窗口都在抖。
        QPlainTextEdit.find() 是从**自己的 textCursor** 往后找的，
        所以只需要在开始前设一次游标，之后用 find 的返回值自己维护位置。
        """
        if not 查找词:
            return 0
        旗 = QTextDocument.FindFlag(0)
        if 区分大小写:
            旗 = QTextDocument.FindCaseSensitively
        次数 = 0
        # 原位置要存成**整数**。以前存的是 QTextCursor 对象 —— 它跟着
        # 文档一起动，替换完之后读它的 position() 拿到的已经是被推走的
        # 新位置，「放回原处」等于没放（实测光标 4 → 5）。
        原位置 = self.textCursor().position()
        # 整段替换合成一个撤销步骤：用户按一次 Ctrl+Z 就该全部还原，
        # 而不是撤销 N 次。
        编辑 = self.textCursor()
        编辑.beginEditBlock()
        try:
            起点 = QTextCursor(self.document())
            起点.movePosition(QTextCursor.Start)
            self.setTextCursor(起点)
            while self.find(查找词, 旗):
                游 = self.textCursor()
                游.insertText(替换词)
                次数 += 1
        finally:
            编辑.endEditBlock()
        # 替换完把光标放回原处（找不到就放文首，避免停在半个词中间）。
        回收 = self.textCursor()
        try:
            # 文档位置按 UTF-16 代码单元计，不能用 len(toPlainText())（Python
            # 码点数）：有 emoji/扩展区汉字时两者差 1，会把光标夹到前面去。
            最大位置 = max(0, self.document().characterCount() - 1)
            回收.setPosition(min(原位置, 最大位置))
        except (ValueError, TypeError):
            回收.movePosition(QTextCursor.Start)
        self.setTextCursor(回收)
        return 次数

    def 跳到行(self, 行号):
        """跳到指定行（1 起）。行号非法或超出范围返回 False。"""
        try:
            号 = int(行号)
        except (TypeError, ValueError):
            return False
        # 0 和负数不是合法行号。以前 max(0, 号-1) 把它们一律当成第 1 行，
        # 用户输 0 也「跳成功」了，等于悄悄改了用户的要求。
        if 号 < 1:
            return False
        # 先和总行数比：用户粘贴一个几十位的数字时，直接把 号-1 传给
        # QTextDocument.findBlockByNumber 会溢出 C++ 的 int（PySide 抛
        # OverflowError），而调用方只处理 False —— 「转到行」直接崩。
        # 超出末行的行号本来也返回 False，提前挡掉不影响语义。
        总 = self.document().blockCount()
        if 号 > 总:
            return False
        块 = self.document().findBlockByNumber(号 - 1)
        if not 块.isValid():
            return False
        # 跳转把光标搬到了别处，弹在旧位置的候选列表必须收起，
        # 否则回车会拿旧候选替换新行上的前缀。
        self.隐藏补全()
        游 = QTextCursor(块)
        self.setTextCursor(游)
        self.centerCursor()
        self.setFocus()
        return True

    def 当前行列(self):
        """返回 (行, 列)，都从 1 起。"""
        游 = self.textCursor()
        块文 = 游.block().text()
        return 游.blockNumber() + 1, self._码点列(块文, 游.positionInBlock()) + 1

    # —— 文件 ——

    def 取文本(self):
        return self.toPlainText()

    def 置文本(self, 文本, 标记已改=False):
        """替换全部文本。

        `标记已改` 默认为 False（用于刚从磁盘加载完文件）；
        程序内部改写内容时应传 True，否则会误以为文件没变，
        后续保存/运行就会用磁盘上的旧内容。
        """
        self.隐藏补全()
        self._载入中 = True
        try:
            self.setPlainText(文本)
        finally:
            # try/finally 而不是顺序执行：setPlainText 万一抛异常
            # （超大文本内存不足之类），_载入中 会永远停在 True ——
            # 之后 _文本变化 被这道闸挡住，用户打字不再被算作「已修改」，
            # 保存按钮一直是灰的、关标签也不提示保存。
            self._载入中 = False
        # 整份文本换了，旧的出错行高亮也不再有意义
        self.清除错误行()
        # 整份文本都换了，旧的折叠状态没有意义（userState 也随旧块一起没了）
        self._折叠数 = 0
        # 同理，**三引号状态缓存必须整份作废**（0.2.7 修）。
        # _串态表 的增量重算是靠 _编辑块 决定「从哪一块往后重扫」的，
        # 而 置文本 期间 _文本变化 被 _载入中 挡住、_编辑块 停在旧值上。
        # 若新文本块数**恰好与旧文本相同**（比如重新加载一份同样行数的
        # 文件、或把整篇换成行数一致的另一篇），增量会从错误的位置开始，
        # 前面那些块继续用旧内容的引号结论 —— 表现为折叠区错乱、
        # 或本该能折的三引号串折不了（反之亦然）。
        self._串态缓存 = None
        # 缓存整份作废：脏起也要一起复位，否则下一趟会拿旧的脏点当起点
        # （水位机制下「脏起=None」表示整表有效，必须先标成全脏）。
        self._串态脏起 = 0
        self._编辑块 = 0
        # 「整份文本从第 0 个字符起被换过」——折叠缓存的失效判定要用它。
        # 不设的话 _编辑位置 停在未定义（-1），_缓存边界 会把每一块都判成
        # 「改动位置不明、不敢复用」，整份文档的折叠区每次调用都重扫一遍。
        self._编辑位置 = 0
        self.应用折叠()
        self.已改 = bool(标记已改)
        # 文档的 modified 位要跟 已改 对齐：_文本变化 靠 isModified()
        # 区分「用户改了内容」和「只是重新高亮/重排」，
        # 如果整份文本换掉之后 modified 还停在 True，后面任何一次
        # 自动高亮都会把这份新载入的文档又标成已改。
        self.document().setModified(bool(标记已改))
        if hasattr(self, "主窗") and self.主窗 is not None:
            self.主窗.刷新标签(self)
            # 当前文档无论已改与否都要刷标题：重新加载把已改从 True
            # 置回 False 时，标题里的 ● 得跟着消失。
            if self.主窗.当前 is self:
                self.主窗._刷新标题()


# 需要 QTextDocument 用于查找旗标
from PySide6.QtGui import QTextDocument  # noqa: E402

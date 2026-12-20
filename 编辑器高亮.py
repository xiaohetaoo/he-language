# -*- coding: utf-8 -*-
"""编辑器语法高亮器（从 编辑器.py 拆出，独立模块便于单测与复用）。

只依赖 Qt 与共享语法扫描层；词表从主窗内核的对照表动态取。
"""

import re

from PySide6.QtGui import QColor, QFont, QTextCharFormat, QSyntaxHighlighter

import 核
import 语法扫描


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
        # 挂起：大文档整篇装载时先不逐块染，交给 编辑器 分批调度；
        # 高亮器直接 rehighlight() 时自动解除挂起，保持对外语义不变。
        self.挂起 = False
        self.规则 = []
        self.重建()

    def rehighlight(self):
        """显式全文重高亮：解除挂起再走 Qt 原生实现。"""
        self.挂起 = False
        super().rehighlight()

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
        # 定义名模式统一从 语法扫描.py 取，和 补全/静态检查/大纲 同口径。
        self._定义名模式 = 语法扫描.高亮定义名模式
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
    def _异常标识(c):
        return c == "_" or c.isalnum() or c.isidentifier()

    @staticmethod
    def _读异常词尾(文本, i):
        j = i
        n = len(文本)
        while j < n and 高亮器._异常标识(文本[j]):
            j += 1
        return j

    @staticmethod
    def _后面还有并列名(文本, i, 停):
        后面 = 文本[i:停].lstrip(" \t")
        return 后面.startswith(",") or 后面.startswith("，")

    @staticmethod
    def _异常名区间(文本, 位置, 在串里, 在注释里):
        """从引导词之后取出该染色的名字区间。"""
        区间 = []
        i = 位置
        停 = 文本.find("核作为", i)
        if 停 < 0:
            停 = len(文本)
        while i < 停 and len(区间) < 8:
            c = 文本[i]
            if c in " \t":
                i += 1
            elif 核.规范化单字(c) == "(":
                i += 1
            elif c in ",，":
                i += 1
            elif 核.规范化单字(c) == ")":
                i += 1
                break
            elif 高亮器._异常标识(c):
                j = 高亮器._读异常词尾(文本, i)
                if not (在串里(i) or 在注释里(i)):
                    区间.append((i, j))
                i = j
                if not 高亮器._后面还有并列名(文本, i, 停):
                    break
            else:
                break
        return 区间


    @staticmethod
    def _异常引导括号起点(文本, i, n):
        for 引导 in ("核异常", "except"):
            if (文本.startswith(引导, i)
                    and 核.词左界(文本, i)
                    and 核.词右界(文本, i + len(引导))):
                k = i + len(引导)
                while k < n and 文本[k] in " \t":
                    k += 1
                if k < n and 核.规范化单字(文本[k]) == "(":
                    return k + 1
                return None
        return None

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
                起点 = self._异常引导括号起点(文本, i, n)
                if 起点 is not None:
                    已寻 = True
                    深 = 1
                    i = 起点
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

    @staticmethod
    def _续引号(上态):
        if 上态 == 1:
            return "'''"
        if 上态 == 2:
            return '"""'
        if 上态 == 3:
            return "‘‘‘"
        if 上态 == 4:
            return "“““"
        return None

    @staticmethod
    def _引号串状态(未闭合):
        if not (未闭合 and len(未闭合) == 3):
            return 0
        基 = 核.规范化单字(未闭合[0])
        中文 = 未闭合[0] in 核.引号别名
        if 基 == "'":
            return 3 if 中文 else 1
        return 4 if 中文 else 2

    def _染规则(self, 文本, 在串里, 在注释里):
        for 模式, 格式 in self.规则:
            for m in re.finditer(模式, 文本):
                起 = m.start()
                if 在串里(起) or 在注释里(起):
                    continue
                self.setFormat(起, m.end() - 起, 格式)

    def _记块状态(self, 文本, 串状态, 在串里, 在注释里, 异常续):
        异常深 = self._异常括号后续状态(文本, 在串里, 在注释里, 异常续)
        if 串状态:
            状态 = 串状态
        elif 异常深 > 0:
            状态 = 5
        else:
            状态 = 0
        self.setCurrentBlockState(状态)

    def highlightBlock(self, 文本):
        if not self.开 or getattr(self, "挂起", False):
            self.setCurrentBlockState(0)
            return
        核 = self.主窗.内核
        上态 = self.previousBlockState()
        起始引号 = self._续引号(上态)
        异常续 = (上态 == 5)
        串区, 注释起, 未闭合 = 核.扫描行(文本, 起始引号)
        串状态 = self._引号串状态(未闭合)
        if 注释起 is not None and 注释起 < 0:
            注释起 = None

        def 在串里(位置):
            return any(起 <= 位置 < 止 for 起, 止 in 串区)

        def 在注释里(位置):
            return 注释起 is not None and 位置 >= 注释起

        self._染规则(文本, 在串里, 在注释里)
        self._标定义名(文本, 在串里, 在注释里)
        self._标异常名(文本, 在串里, 在注释里)
        if 异常续:
            self._标异常续行(文本, 在串里, 在注释里)
        self._标注释(文本, self.注释格式, 注释起 if 注释起 is not None else -1)
        for 起, 止 in 串区:
            self.setFormat(起, 止 - 起, self.字符串格式)
        self._记块状态(文本, 串状态, 在串里, 在注释里, 异常续)



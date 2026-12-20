# -*- coding: utf-8 -*-
"""编辑器折叠助手：缩进/括号/字符串状态扫描、折叠区计算、折叠应用与行号区联动。"""

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import QTextEdit

import 核
from 编辑器部件 import 折叠数据


class 折叠助手:
    """编辑器折叠助手：缩进/括号/字符串状态扫描、折叠区计算、折叠应用与行号区联动。"""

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


    def 当前行号(self):
        """光标所在块的**块号（0 起）**，不是给人看的行号。

        名字有坑：`当前行列()` 返回的是 1 起的行/列（给状态栏用），
        这个返回的是 QTextCursor.blockNumber()，直接喂 findBlockByNumber
        才对。给它减 1 会整行错位（补当前行高亮边时踩过）。
        """
        return self.textCursor().blockNumber()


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

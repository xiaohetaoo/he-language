# -*- coding: utf-8 -*-
"""核语言转译器：把规范化后的核语言源码逐词翻译为 Python。"""

from 核对照表 import (
    关键词表, 函数表, 方法表, 参数表, 英文参数,
    英文关键词, 英文内置, 英文方法, 已定义英文函数, 已定义英文方法,
    已定义英文参数, 异常表, 模块表, _模块英文名, _导入别名,
    库成员表,
)
from 核词法 import (
    规范化单字, 是标识符字符, 词左界, _pypi英文, _算作用域,
    _词界位置, 是核核注释, _字符串起点, _数字, _找引号结束,
    _找f串结束, _找字段结束, _切分字段, 赋值算符, _是函数定义引导,
    _掩码串与注释, _算异常元组区间, _算类基区间,
)
from 异常边界 import 可恢复异常


class 转译器:
    def __init__(self, 文件名="<源码>", 报告=None, 行=1, 列=1, 绑定名=None,
                 定义名=None, 作用域=None, 前置=None, 名字行号=None):
        self.文件名 = 文件名
        # 全文件扫出来的绑定名（见 扫绑定名）。用 frozenset 是为了
        # 逐字符翻译时每次 `in` 都是 O(1) —— 这个判断在每个标识符上都要走。
        self.绑定名 = 绑定名 if 绑定名 is not None else frozenset()
        # def/class 定义出来的名字，点号后面也要保住（见 扫定义名）。
        self.定义名 = 定义名 if 定义名 is not None else frozenset()
        # **作用域分析**（P1-2 补）：绑定名是全文件集合，没有作用域信息 ——
        # 函数参数叫 `核正弦`，模块级的 `核正弦` 就再也译不成 sin 了。
        # 这里存着「哪个绑定在哪个作用域」，查的时候从当前作用域链往外找。
        self.作用域 = 作用域
        #: **前置源码**（交互模式用）：只参与作用域分析，不参与转译。
        #: 交互模式里「上一句定义的变量，这一句要用」，但执行时
        #: 只能执行当前这句 —— 所以作用域分析要看全，转译只看当前。
        self.前置 = 前置
        #: 作用域分析的行号偏移（前置源码的行数）
        self.行偏移 = 0
        #: 每个名字在哪些行被绑定（作用域归类要用）
        self.名字行号 = 名字行号
        #: 作用域快照缓存：行号 → 作用域链
        self._作用域缓存 = {}
        self.报告 = 报告
        self.行 = 行
        self.列 = 列
        self.输出 = []
        self.括号 = []
        self.上一个是点 = False
        self.已记 = set()
        self._新位置 = 0
        # 缓存 import 别名集：_点前是模块 每遇到一个「已定义名字当属性段」
        # 都会调一次，旧实现每次都拿正则把整份源码重扫一遍。
        # 一个大文件里 `甲().核取()` 重复几十次就是几十趟全文扫描。
        self._别名集 = None
        self._异常元组区间 = []
        self._类基区间 = []
        #: 把当前转译文本里的字符串和注释掩成空格后的同长文本（见 _掩码串与注释）
        self._干净文 = None

    # —— 输出与位置 ——

    def 写(self, 文本):
        self.输出.append(文本)

    def 前进(self, 片段):
        for ch in 片段:
            if ch == "\n":
                self.行 += 1
                self.列 = 1
            else:
                self.列 += 1

    def 记录(self, 写法, 类别, 行, 列):
        """记录一次未定义写法。

        每次都计数（这样「出现次数」是真实的），但首次位置保持不变；
        `已记` 只用来避免同一次转译里同一位置被重复记（f-string 会递归转译）。
        """
        if self.报告 is None:
            return
        key = (写法, 类别, 行, 列)
        if key in self.已记:
            return
        self.已记.add(key)
        self.报告.记录(写法, 类别, self.文件名, 行, 列)

    # —— 入口 ——

    def 转译(self, s):
        if self.作用域 is None:
            # 作用域分析用「前置 + 当前」，行号整体偏移。
            # 交互模式靠这个让「上一句定义的变量」这一句认得出来。
            if self.前置:
                self.作用域 = _算作用域(self.前置 + "\n" + s,
                                       self.绑定名, self.名字行号)
                self.行偏移 = self.前置.count("\n") + 1
            else:
                self.作用域 = _算作用域(s, self.绑定名, self.名字行号)
        self._异常元组区间 = _算异常元组区间(s)
        self._类基区间 = _算类基区间(s)
        self._干净文 = _掩码串与注释(s)
        self.扫描(s)
        return "".join(self.输出)

    def _扫空白与注释(self, s, i, n):
        c = s[i]
        if c == "\n":
            self.写("\n")
            self.前进("\n")
            self.上一个是点 = False
            return i + 1
        if c == "\\" and i + 1 < n and s[i + 1] == "\n":
            self.写("\\\n")
            self.前进("\\\n")
            return i + 2
        if c in " \t\r":
            self.写(c)
            self.前进(c)
            return i + 1
        if c == "#":
            j = s.find("\n", i)
            j = n if j < 0 else j
            self.写(s[i:j])
            self.前进(s[i:j])
            return j
        if s.startswith("核核", i) and 是核核注释(s, i):
            j = s.find("\n", i)
            j = n if j < 0 else j
            内容 = s[i + 2:j]
            if not 内容:
                self.写("#")
            elif 内容[:1].isspace():
                self.写("# " + 内容.lstrip())
            else:
                self.写("#" + 内容)
            self.前进(s[i:j])
            return j
        return None

    def _扫标识符(self, s, i, n):
        c = s[i]
        if not (c.isidentifier() or c == "_"):
            return None
        j = i
        buf = []
        while j < n:
            cj = s[j]
            if cj == "_" or cj.isalnum() or cj.isidentifier():
                buf.append(cj)
                j += 1
            else:
                break
        if not buf:
            self.写(c)
            self.前进(c)
            return i + 1
        名字 = "".join(buf)
        是参数 = (
            bool(self.括号)
            and 词左界(s, i)
            and self._前一个有效字符(s, i) in "(,"
            and self._后面是等号(s, j)
        )
        译 = self.翻译标识符(名字, self.行, self.列, 是参数, s, i, j)
        self.写(译)
        self.前进(s[i:j])
        self.上一个是点 = False
        return j

    def _扫数字(self, s, i, n):
        c = s[i]
        if not (c.isdigit() or (
            c == "." and not self.上一个是点 and i + 1 < n
            and s[i + 1].isdigit()
        )):
            return None
        m = _数字.match(s, i)
        if not m:
            return None
        self.写(m.group(0))
        self.前进(m.group(0))
        self.上一个是点 = False
        return m.end()

    def 扫描(self, s):
        i, n = 0, len(s)
        while i < n:
            c = s[i]
            i2 = self._扫空白与注释(s, i, n)
            if i2 is not None:
                i = i2
                continue
            if c == '"' or c == "'" or c in "核rRbBuUfF":
                if self.尝试字符串(s, i):
                    i = self._新位置
                    continue
            i2 = self._扫标识符(s, i, n)
            if i2 is not None:
                i = i2
                continue
            i2 = self._扫数字(s, i, n)
            if i2 is not None:
                i = i2
                continue
            if c == ".":
                self.写(".")
                self.前进(".")
                self.上一个是点 = True
                i += 1
                continue
            if c in "([{":
                self.括号.append(c)
            elif c in ")]}":
                if self.括号:
                    self.括号.pop()
            self.写(c)
            self.前进(c)
            self.上一个是点 = False
            i += 1


    # —— 上下文小工具 ——

    def _代码文(self, s):
        """`s` 去掉字符串/注释内容后的同长文本。"""
        干净 = self._干净文
        if 干净 is not None and len(干净) == len(s):
            return 干净
        return _掩码串与注释(s)

    def _代码前缀(self, s, i):
        """`i` 所在行从行首到 `i` 的代码部分。"""
        干净 = self._代码文(s)
        行首 = 干净.rfind("\n", 0, i) + 1
        return 干净[行首:i]

    def _当前语句前缀(self, s, i):
        """`i` 所在**当前分句**的代码前缀。

        同一行可以写多条语句（`核导入 核数学库; 核正弦 = 1`），
        复合语句也能把 import 写在冒号后（`核若 真：核导入 核数学库`）。
        不切分句时，分号后面的普通名字会被误当成 import / 异常类型。
        """
        前缀 = self._代码前缀(s, i)
        干净 = self._代码文(s)
        # 显式反斜杠续行（`核从 \` / `核导入 \` / `核抛出 \`）在 Python
        # 看来是同一行；只看当前行会丢掉前面的引导词，模块名/异常名
        # 就不会被翻译（`核从 \` 换行 `核数学库 核导入 核正弦` 实测）。
        行首 = 干净.rfind("\n", 0, i) + 1
        while 行首 > 0:
            上行尾 = 行首 - 1
            上行首 = 干净.rfind("\n", 0, 上行尾) + 1
            上行 = 干净[上行首:上行尾].rstrip(" \t\r")
            if not 上行.endswith("\\"):
                break
            前缀 = 上行[:-1] + " " + 前缀
            行首 = 上行首
        最后 = -1
        for 分隔 in (";", "；", ":", "："):
            位 = 前缀.rfind(分隔)
            if 位 > 最后:
                最后 = 位
        if 最后 >= 0:
            前缀 = 前缀[最后 + 1:]
        return 前缀

    @staticmethod
    def _前一个有效字符(s, i):
        # 换行也要跳过：跨行调用里关键字实参常常自己占一行
        #     核说(
        #         甲,
        #         核尾="",
        #     )
        # 只跳 " \t\r" 时，核尾 前面拿到的是 "\n"，判不成参数，
        # 产物保留中文 `核尾=` → TypeError: unexpected keyword argument。
        k = i - 1
        while k >= 0 and s[k] in " \t\r\n\u3000":
            k -= 1
        return s[k] if k >= 0 else ""

    @staticmethod
    def _后面是等号(s, j):
        """名字后面（跳过空白）是不是赋值：`=` 或 `+=` 这类复合赋值。

        `==` 要排除（那是比较，不是绑定），`=>` 也排除；
        `<=` `>=` `!=` 天然不命中 —— 它们以 `<` `>` `!` 开头，不在算符表里。

        这个方法也被「是参数」那条路复用（判断 `名字=` 位置），
        扩认复合赋值对它没有副作用：`核尾=` 这种仍然只命中纯 `=`。
        """
        k = j
        while k < len(s) and s[k] in " \t\r\u3000":
            k += 1
        if s.startswith("==", k) or s.startswith("=>", k):
            return False
        return any(s.startswith(算符, k) for 算符 in 赋值算符)

    @staticmethod
    def _后面是点(s, j):
        """名字后面（跳过空白）是不是紧跟一个点号。

        用来认出 `核数学库.核正弦` 里点号前那一段模块名。
        """
        k = j
        while k < len(s) and s[k] in " \t\r\u3000":
            k += 1
        return k < len(s) and s[k] == "."

    def _在赋值左边(self, s, i, j):
        """判断这个标识符是否处在语句开头、且后面紧跟 = 号（即定义新名字）。"""
        前缀 = self._代码前缀(s, i)
        if 前缀.strip() and not 前缀.strip().isidentifier():
            return False
        return self._后面是等号(s, j)

    def _函数参数名(self, s, i, j):
        """这个名字是不是函数定义的参数名（`核定义 f(甲, 乙):` 里）。

        与 `_是定义侧参数` 共用同一套严格口径：必须是函数签名括号里
        顶层的参数名本身，默认值/注解里的库成员不算参数名。
        """
        return self._是定义侧参数(s, i, j)

    def _在异常位置(self, s, i):
        """判断这个标识符是否是「核异常 …」或「核抛出 …」的类型名。

        只认紧跟在引导词之后的那一个名字：
        `核异常 除零错误 核作为 错误：` 里的 除零错误 是类型，错误 是变量名。
        """
        if any(起 <= i < 止 for 起, 止 in self._异常元组区间):
            return True
        前缀 = self._当前语句前缀(s, i)
        引导位置 = -1
        引导词 = ""
        for 引导 in ("核异常", "核抛出", "except", "raise"):
            位置 = _词界位置(前缀, 引导)
            if 位置 > 引导位置:
                引导位置 = 位置
                引导词 = 引导
        if 引导位置 < 0:
            return False
        之后 = 前缀[引导位置 + len(引导词):]
        # 走到「核作为」/ 英文 `as` 之后，就说明已经在变量名位置了，不再是类型
        if (_词界位置(之后, "核作为") >= 0
                or _词界位置(之后, "as") >= 0):
            return False
        # 多个异常并列时（逗号之后）也都算类型，这里不做限制；
        # 但若这段里已经有别的标识符（说明当前不是第一个），也照常允许。
        return True

    def _在类基位置(self, s, i):
        """当前名字是不是在 `核类 名(…)` 的**基类**括号里（P1-10）。

        类声明括号里放的是基类：`核类 狗(核数学库)`。
        它既不是 import 语句、后面也没跟点号，所以 `_在模块位置`
        的三种合法位置都套不上 —— 产物落成 `class 狗(核数学库)`，
        NameError。这里单独认一个位置。

        括号必须**尚未闭合**：`核类 狗()` 之后同一行再出现的名字
        不属于基类列表。
        """
        if any(起 < i < 止 for 起, 止 in self._类基区间):
            return True
        前缀 = self._当前语句前缀(s, i)
        处 = max(_词界位置(前缀, "核类"), _词界位置(前缀, "class"))
        if 处 < 0:
            return False
        起 = 前缀.find("(", 处)
        if 起 < 0:
            return False
        return 前缀.rfind(")") < 起

    def _在模块位置(self, s, i, j):
        """判断这个标识符是不是 import 语句里的模块名 / 类基类里的模块名。

        只认四种合法位置：

            `核导入 核数学库`            引导词之后
            `核从 核随机库 核导入 …`      `核从` 之后
            `核数学库.核正弦`             点号前的模块段
            `核类 狗(核数学库)`           类基类括号里

        `核从 … 核导入 …` 里 `核导入` 之后那个名字是**成员名**，不算模块名。
        赋值左边与普通引用位置也都不算 —— 「数学库」是常见中文词，
        当变量名很正常，不能因为名字像模块就改写用户写的赋值。
        """
        if self._在类基位置(s, i):
            return True
        前缀 = self._当前语句前缀(s, i)
        导入处 = _词界位置(前缀, "核导入")
        从处 = _词界位置(前缀, "核从")
        if 从处 > 导入处:
            # `核从 <模块> …`：当前这个名字就是模块名
            return True
        if 导入处 >= 0 and 从处 < 0:
            # 裸 `核导入 <模块>`；`核从 … 核导入 <成员>` 里的成员名不在此列
            return True
        if self._后面是点(s, j):
            return True
        # **PyPI 中文名的模块段**：`核数值库.array([1,2])` 里那个
        # `核数值库` 是模块名，必须译成 `numpy`，否则产物里
        # 会出现「import numpy」配「numpy 没定义」的错配。
        #
        # 只在**后面跟着点**时才算 —— 因为这类中文名（核数值库、绘图库…）
        # 完全可能只是用户的普通变量名，不能见到就改。
        #
        # 这个方法没有「名字」参数（它只拿到 s/i/j），所以自己取。
        k = i
        while k > 0 and 是标识符字符(s[k - 1]):
            k -= 1
        名字 = s[k:i]
        return bool(_pypi英文(名字))

    def _点前是模块(self, s, i):
        """i 处这个属性段，点号左边是不是一个模块名（含 import 别名）。

        用来把「用户对象的同名方法」和「模块成员」分开：
            甲().核取      → 左边是调用，不是模块 → 保住用户的方法名
            核数学库.核正弦 → 左边是模块         → 照译成 math.sin
        """
        k = i - 1
        while k >= 0 and s[k] in " \t　":
            k -= 1
        if k < 0 or s[k] != ".":
            return False
        k -= 1
        while k >= 0 and s[k] in " \t　":
            k -= 1
        止 = k + 1
        while k >= 0 and 是标识符字符(s[k]):
            k -= 1
        名 = s[k + 1:止]
        if not 名:
            return False
        if 名 in 模块表 or 名 in _模块英文名:
            return True
        if self._别名集 is None:
            self._别名集 = set()
            for 匹 in _导入别名.finditer(s):
                self._别名集.add(匹.group(1))
                if 匹.group(2):
                    self._别名集.add(匹.group(2))
        return 名 in self._别名集

    def _是本作用域的绑定(self, 名字, 行):
        """这个名字在**当前作用域链**上被绑定了吗？

        是 → 它是变量，保留中文（不能译成库成员）。
        否 → 它是库成员，照译。

        与「全文件绑定集」的区别（这正是要修的那个洞）：

            核导入 核数学库
            核定义 取(核正弦):
                核返回 1
            核说(核正弦)

        `核正弦` 只在**函数体内**被绑定（它是参数），
        模块级那个 `核正弦` 是 math 的成员 → 该译成 `sin`。
        以前用全文件集合判断，模块级那个也被拦下 → NameError。

        遮蔽规则和 Python 一样：从内层往外找，**找到第一个**就是它。
        所以内层局部变量能遮蔽外层同名的全局变量，反过来不行。

        作用域分析不可用时（模块不在、解析出错）退回全文件集合 ——
        宁可回到旧行为，也不能把东西全译坏。
        """
        作用域 = self.作用域
        if 作用域 is None:
            return 名字 in self.绑定名
        try:
            # 行号要加偏移 —— 作用域分析算的是「前置 + 当前」，
            # 而这里的 行 是「当前」里的行号（交互模式的情况）。
            # 统一走 作用域.是绑定：类体作用域不参与方法体的词法查找
            # 这类规则只维护一份，免得两边口径漂移。
            return 作用域.是绑定(名字, 行 + self.行偏移)
        except 可恢复异常:  # noqa: BLE001 - 分析器出问题就退回旧行为
            return 名字 in self.绑定名

    def _是定义侧参数(self, s, i, j):
        """这个位置是不是**函数定义的参数位**。

        `_函数参数名` 判断「这个名字是不是某个函数的参数名」，
        但它对**函数体内**的同名引用也会返回 True（那个函数的头在
        同一行里）。这里要更严一点：**名字本身**必须落在
        `核定义 名(` 的那个括号里。
        """
        码 = self._代码文(s)
        行首 = 码.rfind("\n", 0, i) + 1
        前缀 = 码[行首:i]
        定 = max(_词界位置(前缀, "核定义"), _词界位置(前缀, "核匿名"),
                 _词界位置(前缀, "def"))
        if 定 < 0:
            return False
        头 = 前缀[定:]
        # 找**函数签名的那个**圆括号（函数名之后的第一个开括号），
        # 不能从名字往前找最近的开括号——默认值里的 `(核正弦, 核余弦)`
        # 会让我们误以为那是参数表。
        开 = -1
        for k, ch in enumerate(头):
            if ch in "([{（［｛":
                开 = k
                break
            if ch in ")]}）］｝":
                return False
        if 开 < 0:
            return False
        左 = 头[:开].lstrip()
        if not _是函数定义引导(左):
            return False
        段 = 头[开 + 1:]
        嵌套 = 0
        段起 = 0
        for idx, ch in enumerate(段):
            if ch in "([{（［｛":
                嵌套 += 1
            elif ch in ")]}）］｝":
                if 嵌套 > 0:
                    嵌套 -= 1
                else:
                    return False  # 签名括号已经闭合，当前名字在参数表外面
            elif ch in ",，" and 嵌套 == 0:
                段起 = idx + 1
        if 嵌套 != 0:
            return False  # 当前名字在默认值/注解里面的括号里
        名前 = 段[段起:].strip().lstrip("*").strip()
        return not 名前

    def _点左名字(self, s, i):
        """取 `i` 处属性段点号左边那个标识符的名字；不是 `名.` 形状返回空串。"""
        k = i - 1
        while k >= 0 and s[k] in " \t\u3000":
            k -= 1
        if k < 0 or s[k] != ".":
            return ""
        k -= 1
        while k >= 0 and s[k] in " \t\u3000":
            k -= 1
        止 = k + 1
        while k >= 0 and 是标识符字符(s[k]):
            k -= 1
        return s[k + 1:止]

    def _点左是绑定(self, s, i):
        """点号**左边**那个名字，是不是本作用域里绑定的？

        是 → 它是「我自己的东西」（变量/参数/类体属性），
        点号右边就是它的成员，不该按库成员译。
        否 → 左边是个模块，右边就是模块的成员，照译。

        只在属性段（`上一个是点`）才有意义。
        """
        名 = self._点左名字(s, i)
        if not 名:
            return False
        # 左边的名字本身是绑定 → 右边是它的成员
        if 名 in self.定义名:
            return True
        # 左边的名字是参数/局部变量 → 也是「我自己的东西」
        行号 = self._当前行号(s, i)
        if 行号 and self._是本作用域的绑定(名, 行号):
            return True
        return False

    def _右边是自己的成员(self, s, i, 名字):
        """点号右边这个成员，是不是「我自己的」？

        两种情况算「自己的」：
        1. 它**不在**标准库表里（方法表/库成员表/函数表/参数表）
           —— 那它多半是用户自己对象上的属性。
        2. 它在**点左那个名字所属的作用域**里被绑定了
           —— 比如类体里 `核正弦 = 1` 定义了属性，
              那 `自己.核正弦` 读的就是这个，不是 math.sin。

        第 2 条是第 1 条的补充：`核正弦` 碰巧也在 库成员表 里（sin），
        但类里重新定义过它，就以类里的为准。
        """
        if not self._是标准库成员(名字):
            return True
        # 查**整条作用域链**（从当前层往外）——
        # Python 的名字解析就是这么做的。
        #
        # 类体的例子：
        #     核类 甲:            ← 作用域 1（类体）绑了 核正弦
        #         核正弦 = 1
        #         核定义 取(自己):  ← 作用域 2（方法体）
        #             核返回 自己.核正弦
        # `自己` 在作用域 2，`核正弦` 在作用域 1 —— 是 2 的**外层**。
        # 只查点左那一层就找不到 → 误判成标准库成员 → 译成 `自己.sin`。
        作用域 = self.作用域
        if 作用域 is None:
            return False
        try:
            # 类体外直接取属性：`甲.核余弦` 时当前链在模块级，查不到
            # `甲` 类体里的绑定；点左确实是本文件定义的类名时，按类体成员保留原名。
            左名 = self._点左名字(s, i)
            if 左名 and 作用域.是类成员(左名, 名字):
                return True
        except 可恢复异常:  # noqa: BLE001
            pass
        try:
            快照 = 作用域.作用域快照(self._当前行号(s, i) + self.行偏移)
        except 可恢复异常:  # noqa: BLE001
            return False
        for 层 in reversed(快照):
            if 名字 in 作用域.绑定表.get(层, ()):
                return True
        return False

    def _是标准库成员(self, 名字):
        """这个名字是不是标准库的成员（方法/函数/库成员）？

        是 → 属性段里要照译（`甲.核加入` → `甲.append`）。
        否 → 可能是用户自己对象上的属性，保留中文
             （`自己.核正弦` → `自己.核正弦`）。
        """
        return (名字 in 方法表 or 名字 in 库成员表
                or 名字 in 函数表 or 名字 in 参数表)

    def _当前行号(self, s, i):
        """位置 i 在第几行（1 起）。

        **不要用 `s.count("\n", 0, i)`** —— 那是 O(n) 扫描，
        每遇一个标识符就扫一遍：3000 个标识符 × 6000 字符
        = 1800 万次字符比较。实测「引号交替」用例从 29 ms 涨到 2484 ms。

        转译器本来就在逐字符扫，`self.行` 就是当前行号 ——
        直接用它。
        """
        return self.行

    def _在导入位置(self, s, i):
        """当前名字是不是跟在 `核导入` / `核从` 之后（import 语句的一部分）。

        import 行里的名字（模块名、成员名，以及 `核作为` 的别名）必须译成
        英文 —— `from math import 核正弦` 会直接 ImportError。
        所以这一处要豁免「文件里绑过这个名字」的判断，见 翻译标识符 开头。
        """
        前缀 = self._当前语句前缀(s, i)
        in_import = any(_词界位置(前缀, 词) >= 0
                        for 词 in ("核导入", "核从", "import", "from"))
        if not in_import:
            return False
        # `核作为` / `as` 后面紧跟的别名是用户自己起的变量名，不是模块名
        # 或库成员名；即使它恰好叫 `核正弦` 也保留中文，避免别名行译成
        # sin、使用处却因绑定集保留中文而 NameError。
        for 词 in ("核作为", "as"):
            位 = _词界位置(前缀, 词)
            if 位 >= 0 and not 前缀[位 + len(词):].strip():
                return False
        return True

    # —— 标识符 ——

    def _参数名应保留(self, 名字, 是参数, s, i, j):
        return (是参数 and 名字 in 库成员表
                and (名字 in self.绑定名 or self._函数参数名(s, i, j)))

    def _译导入名(self, 名字, s, i):
        if self.上一个是点 or not self._在导入位置(s, i):
            return None
        if 名字 in 模块表:
            return 模块表[名字]
        if 名字 in 库成员表:
            return 库成员表[名字]
        英文 = _pypi英文(名字)
        return 英文 or None

    def _在绑定保护中(self, 名字, 行, s, i, j):
        return ((名字 in 模块表 or 名字 in 库成员表)
                and not self.上一个是点
                and (self._是本作用域的绑定(名字, 行)
                     or self._在赋值左边(s, i, j)))

    def _译模块段(self, 名字, s, i, j):
        if self.上一个是点:
            return None
        if 名字 in 模块表 and self._在模块位置(s, i, j):
            return 模块表[名字]
        if not self._在模块位置(s, i, j):
            return None
        英文 = _pypi英文(名字)
        if 英文 and not (名字 in self.绑定名 or self._在赋值左边(s, i, j)):
            return 英文
        return None

    def _点段应保留(self, 名字, s, i):
        if self._点前是模块(s, i):
            return False
        if 名字 in self.定义名:
            return True
        return (self._点左是绑定(s, i)
                and self._右边是自己的成员(s, i, 名字))

    def _译属性段(self, 名字, 行, 列, s, i):
        if self._点段应保留(名字, s, i):
            return 名字
        if 名字 in 库成员表:
            return 库成员表[名字]
        if 名字 in 方法表:
            return 方法表[名字]
        if 名字 in 英文方法 and 名字 not in 已定义英文方法:
            self.记录(名字, "方法", 行, 列)
        return 名字

    def _译参数分支(self, 名字, 行, 列):
        if 名字 in 参数表:
            return 参数表[名字]
        if 名字 in 英文参数 and 名字 not in 已定义英文参数:
            self.记录(名字, "参数名", 行, 列)
        return 名字

    def _译普通名(self, 名字, 行, 列, s, i, j):
        if 名字 in 异常表 and self._在异常位置(s, i):
            return 异常表[名字]
        if 名字 in 关键词表:
            return 关键词表[名字]
        if 名字 in 函数表:
            return 函数表[名字]
        if 名字 in 库成员表 and not (
            self._函数参数名(s, i, j) and self._是定义侧参数(s, i, j)
        ):
            return 库成员表[名字]
        if 名字 in 英文关键词:
            return 名字
        if self._在赋值左边(s, i, j):
            return 名字
        if 名字 in 英文内置 and 名字 not in 已定义英文函数:
            self.记录(名字, "内置函数", 行, 列)
            return 名字
        return 名字

    def 翻译标识符(self, 名字, 行, 列, 是参数, s, i, j):
        if self._参数名应保留(名字, 是参数, s, i, j):
            return 名字
        if not self.上一个是点 and self._在导入位置(s, i):
            导入译 = self._译导入名(名字, s, i)
            if 导入译 is not None:
                return 导入译
        if self._在绑定保护中(名字, 行, s, i, j):
            return 名字
        if self.上一个是点:
            return self._译属性段(名字, 行, 列, s, i)
        模块译 = self._译模块段(名字, s, i, j)
        if 模块译 is not None:
            return 模块译
        if 是参数:
            return self._译参数分支(名字, 行, 列)
        return self._译普通名(名字, 行, 列, s, i, j)


    # —— 字符串 ——

    def 尝试字符串(self, s, i):
        m = _字符串起点.match(s, i)
        if not m:
            return False
        py前缀 = m.group("py")
        he前缀 = m.group("he")
        if (py前缀 or he前缀) and i > 0 and 是标识符字符(s[i - 1]):
            return False

        前缀 = ""
        是f串 = False
        if py前缀:
            前缀 = py前缀
            是f串 = "f" in py前缀.lower()
        elif he前缀:
            前缀 = "f"
            是f串 = True

        引号 = m.group("q")
        内容起 = m.end()
        # f-string 的收尾要跳过 {…} 字段（字段里可能有同款引号的串）
        结束 = _找f串结束(s, 内容起, 引号) if 是f串 else _找引号结束(s, 内容起, 引号)
        闭合 = 结束 < len(s)
        内容 = s[内容起:结束]

        if 是f串:
            内容 = self.处理f内容(内容, self.行, self.列)

        # 引号没配上对时**不要**替用户补一个收尾引号。
        # 以前无条件 self.写(前缀 + 引号 + 内容 + 引号)：
        # 文件末尾写了一半的 x = "abc 会被悄悄变成合法的 x = "abc"，
        # 用户拿到的是「凭空的字符串」而不是「字符串没闭合」的报错。
        self.写(前缀 + 引号 + 内容 + (引号 if 闭合 else ""))
        if 闭合:
            self.前进(s[i:结束 + len(引号)])
            self._新位置 = 结束 + len(引号)
        else:
            self.前进(s[i:])
            self._新位置 = len(s)
        return True

    def 处理f内容(self, 内容, 行, 列):
        结果 = []
        i, n = 0, len(内容)
        cur行, cur列 = 行, 列
        while i < n:
            c = 内容[i]
            if c == "{":
                if 内容.startswith("{{", i):
                    结果.append("{{")
                    i += 2
                    cur列 += 2
                    continue
                结束 = _找字段结束(内容, i)
                if 结束 < 0:
                    结果.append(c)
                    i += 1
                    cur列 += 1
                    continue
                字段 = 内容[i + 1:结束]
                表达式, 后缀 = _切分字段(字段)
                # **必须把外层的绑定名传下去**（P1-8）。
                # 字段表达式只是文件的一小片，单独扫它扫不到外面的赋值：
                #   核正弦 = 5
                #   核说(核"值是{核正弦}")
                # 以前译成 print(f"值是{sin}") —— NameError。
                # 函数参数、函数局部变量同理（它们都只在外层可见）。
                译 = _递归转译(
                    表达式, self.文件名, self.报告, cur行, cur列 + 1,
                    绑定名=self.绑定名, 定义名=self.定义名,
                    作用域=self.作用域,
                )
                # 后缀（格式说明）里还可能嵌着替换字段 {…}，见 _处理格式后缀
                if 后缀:
                    后缀 = self._处理f内容后缀(后缀)
                结果.append("{" + 译 + 后缀 + "}")
                for ch in 内容[i:结束 + 1]:
                    if ch == "\n":
                        cur行, cur列 = cur行 + 1, 1
                    else:
                        cur列 += 1
                i = 结束 + 1
                continue
            结果.append(c)
            i += 1
            if c == "\n":
                cur行, cur列 = cur行 + 1, 1
            else:
                cur列 += 1
        return "".join(结果)

    def _处理f内容后缀(self, 后缀):
        """翻译格式说明里的**嵌套替换字段**（P2-17）。

        `核"{乙:>{核长度(乙)}}"` 的后缀是 `:>{核长度(乙)}`。
        以前整段后缀原样拼回去，里面的 `核长度` 没被翻译 →
        `f"{乙:>{len(乙)}}"` 里留着中文名，NameError。

        规范允许格式说明里再嵌一层 `{…}`（宽度、精度都可以是表达式），
        这里递归地把每一层里的表达式翻掉。绑定名一路沿用外层的集合。
        """
        结果 = []
        i, n = 0, len(后缀)
        while i < n:
            c = 后缀[i]
            if c == "{":
                if 后缀.startswith("{{", i):
                    结果.append("{{")
                    i += 2
                    continue
                结束 = _找字段结束(后缀, i)
                if 结束 < 0:
                    结果.append(c)
                    i += 1
                    continue
                内层 = 后缀[i + 1:结束]
                表达式, 内后缀 = _切分字段(内层)
                译 = _递归转译(
                    表达式, self.文件名, self.报告, self.行, self.列,
                    绑定名=self.绑定名, 定义名=self.定义名,
                    作用域=self.作用域,
                )
                if 内后缀:
                    内后缀 = self._处理f内容后缀(内后缀)
                结果.append("{" + 译 + 内后缀 + "}")
                i = 结束 + 1
                continue
            结果.append(规范化单字(c))
            i += 1
        return "".join(结果)


def _递归转译(*args, **kwargs):
    """递归转译 f-string 里的表达式：延迟取顶层 `转译`，避免与 核绑定 循环导入。"""
    from 核绑定 import 转译 as 顶层转译
    return 顶层转译(*args, **kwargs)

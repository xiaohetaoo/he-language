# -*- coding: utf-8 -*-
"""静态检查.py 重写：收窄到「宁可漏报，不可误报」。

第一版误报太多（拿 `例子/` 一试：04 报 15 个、07 报 29 个）：
- 函数参数没认（`核定义 f(名字)` → 名字 报「未定义」）
- `核异常 ... 核作为 甲`（except as）没认
- 循环变量重名被报成「重名遮蔽」（`核用 i 遍历` 两次是正常写法）
- 方法里的 `自己`（self）没认

误报比漏报更糟 —— 用户看到满屏假警报就不看了。
所以这一版：
1. **只报「未定义的名字」**（最有价值的一条）
2. 正确认：函数参数、except as、for 目标、with as、推导式变量
3. **不报「未使用」「重名」** —— 那两条误报率太高
   （未使用：函数参数/循环变量/临时变量都可能是有意的；
    重名：两个 for 循环都用 i 是完全正常的写法）

改完之后拿 `例子/` 全跑一遍，误报必须是 0。
"""
import os
import re
import sys

根目录 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 根目录)

import 核  # noqa: E402


class 问题:
    """一条检查结果。"""

    def __init__(self, 行, 列, 种类, 文字, 级别="错误"):
        self.行 = 行
        self.列 = 列
        self.种类 = 种类
        self.文字 = 文字
        self.级别 = 级别

    def __repr__(self):
        return "%s:%d:%d  [%s] %s" % (
            self.级别, self.行, self.列, self.种类, self.文字)

    def 排序键(self):
        return (self.行, self.列)


#: Python 层面真正常量的名字 —— 内核原样保留，不该报未定义
内置常量 = set("""
True False None NotImplemented Ellipsis __debug__
__name__ __file__ __doc__ __package__ __spec__ __loader__ __builtins__
self cls
""".split())

#: 常见英文名（用户可以直接写英文的）
常用英文 = set("""
print input len range int str float list dict set tuple bool type
sum max min abs sorted reversed enumerate zip map filter open round round
any all getattr setattr hasattr delattr isinstance issubclass callable
chr ord bin hex oct repr format hash iter next slice vars globals locals
compile eval exec dir id pow divmod frozenset bytes bytearray memoryview
property staticmethod classmethod super object
breakpoint exit quit help license copyright credits
monotonic perf_counter sleep time argv executable platform version
""".split())


def _去注释与串(行, 起始引号=None):
    """去掉注释和字符串内容，返回 (干净文本, 本行末尾未闭合的三引号)。

    `起始引号` 是**上一行**留下的未闭合三引号：跨行字符串的中间行
    整行都是字符串内容，不带上这个状态的话，中间行会被当成代码 ——
    实测 `核说(\"\"\"甲\\n乙\"\"\")` 会把第二行的「乙」报成未定义。

    处理不了就返回 (None, 起始引号)（调用方保持原状态继续往下走）。
    """
    try:
        串区, 注释起, 未闭合 = 核.扫描行(行, 起始引号)
    except Exception:  # noqa: BLE001
        return None, 起始引号
    出 = []
    i = 0
    n = len(行)
    while i < n:
        if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
            break
        在串 = False
        for 起, 止 in 串区:
            if 起 <= i < 止:
                在串 = True
                break
        if 在串:
            出.append(" ")
            i += 1
            continue
        出.append(行[i])
        i += 1
    return "".join(出), 未闭合


def 收集定义(源码):
    """收集源码里定义过的名字 → {名字: [行号, …]}。"""
    行集 = 源码.split("\n")
    定义 = {}

    def 记(名, 行号):
        if 名 and 名.isidentifier():
            定义.setdefault(名, []).append(行号)

    # 跨行字符串（三引号）的状态要一行一行带下去：中间行整行都是字符串，
    # 不带状态会被当成代码，里面的中文词全被当成「用到的名字」。
    起始引号 = None
    for 号, 行 in enumerate(行集, 1):
        干净, 起始引号 = _去注释与串(行, 起始引号)
        if 干净 is None:
            continue

        # 核定义 名(参数1, 参数2) / 核类 名
        for m in re.finditer(
                r"(?:^|[\s（(])核(?:定义|类)\s+([^\s:：（(]+)\s*[（(]?",
                干净):
            记(m.group(1), 号)
        # 核定义 名（无括号）
        for m in re.finditer(r"(?:^|[\s（(])核(?:定义|类)\s+([^\s:：（(]+)\s*$",
                             干净):
            记(m.group(1), 号)

        # 函数参数：`核定义 f(甲, 乙=1, *丙, **丁)`
        for m in re.finditer(r"核定义\s+[^\s（(]*\s*[（(]([^）)]*)[）)]", 干净):
            for 段 in m.group(1).split(","):
                段 = 段.strip()
                段 = 段.split("=")[0].split(":")[0].strip()
                段 = 段.lstrip("*").strip()
                if 段:
                    记(段, 号)

        # 导入：`核导入 包` / `核导入 包 核作为 别名` /
        # `核从 包 核导入 甲, 乙` —— 被导入的名字都是「已定义」。
        #
        # 漏了这几条会误报两类**正常写法**：
        #     核导入 numpy              → 「numpy」未定义
        #     核导入 工具                → 本地 .xht 包名未定义
        # 前者是这张表的本职（让核语言用 pip 生态），后者是包管理器的主路径，
        # 两种都会让用户第一次试就撞上假警报。
        _导入段 = 干净
        if "核从" in _导入段:
            # `核从 工具 核导入 甲` —— `工具` 是模块名，也是「已知」的，
            # 不然会误报「工具没有定义过」。
            _从 = re.search(r"核从\s+([^\s,，]+)\s+核导入", _导入段)
            if _从:
                记(_从.group(1), 号)
            _位 = _导入段.find("核导入")
            if _位 >= 0:
                _导入段 = "核导入" + _导入段[_位 + len("核导入"):]
        for m in re.finditer(r"核导入\s+([^\n]+)$", _导入段):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip()
                # `X 核作为 Y` / `X as Y` —— 绑定的是别名
                _别 = re.split(r"核作为|\bas\b", 段)
                if len(_别) > 1:
                    段 = _别[-1].strip()
                else:
                    段 = 段.split()[0] if 段.split() else ""
                if 段 and 段.isidentifier():
                    记(段, 号)

        # 赋值：`名 = ...`（排除 ==、!=、<=、>=）
        for m in re.finditer(
                r"(?:^|[^\w.])([^\s=!<>+\-*/%:\[\]{},()]+)\s*=(?![=])", 干净):
            名 = m.group(1).strip()
            记(名, 号)

        # **元组解包**：`a, b = 0, 1` 左边每个名字都是定义。
        # 漏了它 `a`/`b` 会被报「未定义」——
        # 第一版拿 例子/04_函数.xht 一试就误报了 4 个。
        for m in re.finditer(
                r"(?:^|[^\w.])([^=\n]+?)\s*=(?![=])", 干净):
            左边 = m.group(1).strip()
            if not 左边 or "核" in 左边:
                continue
            if "," in 左边 or "，" in 左边:
                for 段 in re.split(r"[,，]", 左边):
                    段 = 段.strip().strip("()（）").strip()
                    # 解包里的星号（`甲, *乙 = …`）不是名字的一部分
                    段 = 段.lstrip("*").strip()
                    if 段 and re.fullmatch(r"[^\s=!<>+\-*/%:\[\]{},()]+", 段):
                        记(段, 号)

        # for 目标：`核用 X 遍历 列表`（X 可以是 `甲, 乙` 这种并列/解包目标）
        #
        # 以前只抓第一个名字（`([^\s，,]+)`），于是
        #     核用 甲, 乙 遍历 一对对:
        # 里 甲 和 乙 **都被报「未定义」** —— 每个循环都刷两行假警报。
        #
        # `核在` 也是 in（本轮补）：`核用 i 核在 [1, 2]` 是完全合法的写法
        # （关键词表里 核在 → in），但以前只认 遍历，于是 i 被报未定义 ——
        # 一条假警报出现在一个能正常跑的程序上，最伤信任。
        for m in re.finditer(r"核用\s+(.+?)\s+(?:遍历|核在)", 干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip().strip("()（）[]［］").strip()
                # **星号目标是解包**（本轮补）：`核用 *甲, 乙 核在 对:` 是
                # 合法写法（Python 的 `for *a, b in ...`），星号不是名字。
                # 不剥掉的话 `*甲` 不是标识符，甲 一直进不了定义表 ——
                # 实测这一个循环体就刷出两行「甲没有定义过」的假警报。
                段 = 段.lstrip("*").strip()
                if 段 and 段.isidentifier():
                    记(段, 号)

        # 海象 `(甲 := 3)` —— 左边的名字是**新绑定**。
        # 不认它的话 `核若 (甲 := 输入()) > 0:` 里 甲 用一次报一次。
        for m in re.finditer(r"(?:^|[^\w])([^\s(),\[\]{},:=+\-*/%<>!]+)\s*:=",
                             干净):
            段 = m.group(1).strip()
            if 段 and 段.isidentifier():
                记(段, 号)

        # 匿名函数参数：`核匿名 甲, 乙: 甲 + 乙`
        for m in re.finditer(r"核匿名\s+([^:：]+)[:：]", 干净):
            for 段 in re.split(r"[,，]", m.group(1)):
                段 = 段.strip().split("=")[0].strip()
                if 段 and 段.isidentifier():
                    记(段, 号)

        # except as：`核异常 ... 核作为 甲` / `except X as 甲`
        for m in re.finditer(
                r"核(?:异常|捕获)[^\n：:]*?(?:核作为|as)\s+([^\s，,：:]+)", 干净):
            记(m.group(1), 号)
        for m in re.finditer(r"\bas\s+([^\s，,：:]+)", 干净):
            记(m.group(1), 号)

        # with as：`核带 ... 核作为 甲`（`核用` 是 for，`核带` 才是 with ——
        # 以前只写了 `核用`，于是 `核带 打开(…) 核作为 文件:` 里的
        # 文件 每一处都被报「未定义」）
        for m in re.finditer(r"核(?:用|带)\s+[^\n]*?(?:核作为|as)\s+([^\s，,：:]+)",
                            干净):
            记(m.group(1), 号)

        # 推导式 / 列表推导里的循环变量：`核用 X 遍历 ...`（`核在` 同理）
        for m in re.finditer(r"核用\s+([^\s，,]+)\s+(?:遍历|核在)", 干净):
            记(m.group(1), 号)

    # **签名跨行的参数**（0.3.2 补）：逐行扫的规则一条都碰不到它们。
    #     核定义 f(
    #         甲,
    #         乙,
    #     ):
    # 不认的话，甲/乙 在定义处和每一处使用都被报「未定义」——
    # 一个多行签名能刷出四行假警报，而「误报必须为 0」是这张表的前提。
    for 名, 行号 in _跨行签名参数(源码).items():
        记(名, 行号)
    return 定义


def _跨行签名参数(源码):
    """`核定义 名(` 的参数表跨行时，把参数名找出来 → {名字: 行号}。

    为什么单独一遍：上面的规则都是**逐行**正则，参数在下一行就碰不到。
    这里按「先找到定义行，再从那个 `(` 开始数括号配对」来切，
    所以换多少行都行；括号里的默认值 `(1, 2)` 也不会把逗号切错。

    只认**行首**的 `核定义`（前面可以有缩进）：写在字符串里、或者在
    表达式中间的「核定义」不认，免得把字符串内容当成参数名 ——
    那样会漏报（把错名字当成已定义），比误报还难查。
    """
    出 = {}
    for m in re.finditer(r"(?m)^[ \t]*核定义[ \t]+[^\s（(\n]+[ \t]*[（(]", 源码):
        起 = m.end()          # 参数表第一个字符
        深 = 1
        j = 起
        while j < len(源码) and 深:
            c = 源码[j]
            if c in "([{（［｛":
                深 += 1
            elif c in ")]}）］｝":
                深 -= 1
            j += 1
        段起 = 起
        段们 = []
        深 = 1
        for k in range(起, j):
            c = 源码[k]
            if c in "([{（［｛":
                深 += 1
            elif c in ")]}）］｝":
                深 -= 1
                if 深 == 0:
                    段们.append(源码[段起:k])
                    break
            elif c in ",，" and 深 == 1:
                段们.append(源码[段起:k])
                段起 = k + 1
        for 段 in 段们:
            段 = 段.strip()
            段 = 段.split("=")[0].split(":")[0].strip()
            段 = 段.lstrip("*").strip()
            if 段 and 段.isidentifier():
                出.setdefault(段, 源码.count("\n", 0, m.start()) + 1)
    return 出


def 收集使用(源码):
    """收集源码里用到的名字 → [(名字, 行, 列), …]。"""
    行集 = 源码.split("\n")
    用到 = []
    # 跨行字符串状态（同 收集定义）：三引号中间行整行都是内容，不是代码。
    起始引号 = None
    for 号, 行 in enumerate(行集, 1):
        串区, 注释起, 起始引号 = 核.扫描行(行, 起始引号)
        i = 0
        n = len(行)
        while i < n:
            if 注释起 is not None and 注释起 >= 0 and i >= 注释起:
                break
            跳过 = False
            for 起, 止 in 串区:
                if 起 <= i < 止:
                    跳过 = True
                    break
            if 跳过:
                i += 1
                continue
            字 = 行[i]
            if 核.是标识符字符(字):
                j = i
                while j < n and 核.是标识符字符(行[j]):
                    j += 1
                名 = 行[i:j]
                # **数字字面量不是名字**（本轮补）。以前只跳过纯数字 `123`，
                # 于是 `0x1F`、`0o17`、`1_000`、`3j`、`1e-3`（切成 `1e`）
                # 全被当成「用到的名字」报未定义 —— 一片假警报。
                # 判据取「首字符是数字」：Python 的标识符不可能以数字开头，
                # 反过来凡是数字开头的串都是数字字面量的一部分。
                if not 名[0].isdigit():
                    用到.append((名, 号, i + 1))
                i = j
                continue
            i += 1
    return 用到


def 已知名字():
    """语言层面已知的名字（不算「未定义」）。"""
    已知 = set(常用英文) | set(内置常量)
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.参数表,
               核.模块表, 核.库成员表, 核.异常表):
        已知 |= set(表.keys())
        已知 |= set(表.values())
    try:
        import pypi映射

        已知 |= set(pypi映射.pypi映射.keys())
    except Exception:  # noqa: BLE001
        pass
    return 已知


def _关键字池():
    """「给出拼写建议」时只拿中文词来比。

    别拿整个 已知名字() 去比：那个集合里有 `print`/`super` 这些英文值，
    一个 `核数据` 被建议成某个英文单词纯属添乱。
    只收**用户可能想写的**中文词：关键字、函数、方法、模块、异常。
    """
    池 = set()
    for 表 in (核.关键词表, 核.函数表, 核.方法表, 核.模块表, 核.异常表):
        池 |= set(表.keys())
    池.add("遍历")  # 核用 的 in 写法，表里没有它（在 关键词表 之外单独认）
    return sorted(池)


def 建议(名, 池=None):
    """给写错的「核某某」找一条最像的关键字；找不到返回空串。

    **只认「少写了尾巴」这一种错法**：关键字比它长、且以它开头
    （`核循环` → `核循环若`）。这条规则是确切的，不会乱指。

    试过、但**放弃了**的做法：按 difflib 相似度或「同长度错一个字」挑候选。
    中文关键字池只有一百来个词、彼此都只差一两个字，实测
    `核跳出` 会被指到 `核产出`、`核对于` 被指到 `核对象`、`核定义`
    被指到 `核定位` —— 给错的建议比不给建议更糟。
    """
    if not 名.startswith("核"):
        return ""
    池 = 池 if 池 is not None else _关键字池()
    更长的 = [词 for 词 in 池 if len(词) > len(名) and 词.startswith(名)]
    if not 更长的:
        return ""
    return min(更长的, key=lambda 词: (len(词), 词))


def 检查(源码, 文件名="<检查>"):
    """检查一段核语言源码，返回 [问题, …]。

    现在只报「未定义的名字」—— 误报率必须低，宁可漏报。
    """
    结果 = []
    定义 = 收集定义(源码)
    用到 = 收集使用(源码)
    已知 = 已知名字()
    行集 = 源码.split("\n")

    for 名, 行, 列 in 用到:
        if 名 in 已知 or 名 in 定义:
            continue
        # 属性段（`.` 后面）跳过 —— 那是对象的方法，不是变量
        if _前面是点(行集, 行, 列):
            continue
        # 赋值左边不算「使用」
        if _是赋值左边(行集, 行, 列):
            continue
        # 定义关键字后面（核定义 名）不算
        if _在定义位置(行集, 行, 列):
            continue
        # 关键字本身（核说、核若…）不算
        if 名.startswith("核") and 名 in 已知:
            continue
        # dunder 名字（`__import__`、`__name__`…）是 Python 的内建/约定，
        # 用户不可能把它们当变量名用 —— 报「未定义」只会是假警报。
        # 例子/05 里就有一条 `__import__（"math"）`，正好被这条挡住。
        if 名.startswith("__") and 名.endswith("__"):
            continue
        # 「核」开头的词最容易被当成关键字猜着写（核对于 / 核情形 / 核匹配），
        # 这些词不认识时，转译器会原样留在 Python 里，用户最后看到的是一条
        # 指着中文的 `SyntaxError: invalid syntax` —— 完全看不出错在哪儿。
        # 这里顺手指出「它既不是关键字、也没定义过」，能对上号就给个候选。
        if 名.startswith("核"):
            近 = 建议(名)
            if 近:
                文字 = ("「%s」没有定义过 —— 以「核」开头的词要么是关键字，"
                        "要么得先 核定义；是不是想写「%s」？" % (名, 近))
            else:
                文字 = ("「%s」没有定义过 —— 以「核」开头的词要么是关键字，"
                        "要么得先 核定义（关键字全表见 对照表.md）" % 名)
        elif ("核" + 名) in 已知:
            # 忘写「核」前缀（本轮补）。`核用 i 在 列表` 里 `在` 会被原样
            # 留给 Python → 用户看到一条指着中文的 invalid syntax，
            # 完全看不出「关键字少打了个核」。这里直接点出来。
            文字 = ("「%s」没有定义过 —— 核语言的关键字都带「核」前缀，"
                    "是不是想写「核%s」？" % (名, 名))
        else:
            文字 = "「%s」没有定义过 —— 是不是拼错了？" % 名
        结果.append(问题(行, 列, "未定义", 文字))

    结果.sort(key=lambda x: x.排序键())
    return 结果


def _前面是点(行集, 行, 列):
    """这个位置前面是不是点（属性段）。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    k = 列 - 2
    while k >= 0 and 文[k] in " \t　":
        k -= 1
    return k >= 0 and 文[k] == "."


def _是赋值左边(行集, 行, 列):
    """这个位置是不是在赋值左边。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1]
    j = 列 - 1
    while j < len(文) and 核.是标识符字符(文[j]):
        j += 1
    k = j
    while k < len(文) and 文[k] in " \t　":
        k += 1
    return k < len(文) and 文[k] == "=" and (
        k + 1 >= len(文) or 文[k + 1] != "=")


def _在定义位置(行集, 行, 列):
    """这个位置是不是在 `核定义 名` / `核类 名` 后面。"""
    if 行 - 1 >= len(行集):
        return False
    文 = 行集[行 - 1][:列 - 1]
    for 引导 in ("核定义", "核类"):
        位 = 文.rfind(引导)
        if 位 >= 0 and not 文[位 + len(引导):].strip():
            return True
    return False


def 报告(问题们, 文件名="<检查>"):
    """把问题们格式化成给人看的文字。"""
    if not 问题们:
        return "%s：没发现问题。" % 文件名
    错误数 = sum(1 for p in 问题们 if p.级别 == "错误")
    提示数 = len(问题们) - 错误数
    行们 = ["%s：%d 个问题（%d 个错误，%d 个提示）"
            % (文件名, len(问题们), 错误数, 提示数)]
    for p in 问题们:
        行们.append("%s:%d:%d  %s  %s"
                    % (文件名, p.行, p.列, p.级别, p.文字))
    return "\n".join(行们)

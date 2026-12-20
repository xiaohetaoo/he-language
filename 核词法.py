# -*- coding: utf-8 -*-
"""核语言词法扫描层：引号/注释/源码规范化与扫描行缓存。

从 核.py 拆出；只做纯文本词法处理，不导入界面模块，也不反向依赖 核.py。
"""

import functools
import os
import re
import sys
import unicodedata

from 未定义清单 import 未定义文件名, 未定义报告, 取报告, 默认报告路径
from 核对照表 import 关键词表
from 异常边界 import 可恢复异常


引号别名 = {
    "\u201c": '"',  # 左双引号 “
    "\u201d": '"',  # 右双引号 ”
    "\u2018": "'",  # 左单引号 ‘
    "\u2019": "'",  # 右单引号 ’
    "\u300c": '"',  # 「
    "\u300d": '"',  # 」
    "\u300e": '"',  # 『
    "\u300f": '"',  # 』
}


括号别名 = {
    "\u3010": "[",  # 【
    "\u3011": "]",  # 】
}


def 规范化单字(c):
    """单字符 NFKC 归一；长度变化（罕见）时保持原样。"""
    if ord(c) < 128:
        return c
    别名 = 引号别名.get(c)
    if 别名 is not None:
        return 别名
    别名 = 括号别名.get(c)
    if 别名 is not None:
        return 别名
    n = unicodedata.normalize("NFKC", c)
    return n if len(n) == 1 else c


def _是收尾符(s, k, 收尾集, 开引号):
    """s[k] 这个符号算「字符串收尾」，还是算内容里重复的中文引号？

    中文输入法下 `核说（“他说“你好””）` 很常见：内外两层用的是同一对
    “ ”。从左到右扫时第一个 ” 可能是内层的收尾，也可能是外层的收尾，
    语法上无法区分。按中文排版的习惯判：右引号**紧跟着又一个右引号**
    时，前一个是内容（内层收尾），后一个才是外层收尾。

    `“甲“乙”` 里第一个 ” 后面是 乙，照旧当收尾 —— 与原行为一致，
    不让新规则把旧写法带偏。ASCII 引号不参与这条判断：
    `""` 是空串，不能把第一个 " 当内容。
    """
    if s[k] not in 收尾集:
        return False
    if 开引号 in "\"'":
        return True
    后 = s[k + 1] if k + 1 < len(s) else ""
    return 后 not in 收尾集


def _转义折引号内容(内容, 引号, 是f串):
    """把中文引号折成 ASCII 引号时，内容里同款引号要转义。

    有两个坑：

    ① **f-string 字段里不能乱转义**。字段 `{…}` 里的 `"abc"` 是内层
       字符串的定界符，给它们加反斜杠会得到 `{len(\\"abc\\")}` —— 表达式坏了。
       所以字段整段原样搬过去，只转义字段外面的字符。
    ② **以反斜杠结尾的内容**。`核说（「目录 D:\\」）` 折成 `"目录 D:\"`
       之后，尾部的反斜杠会把收尾引号吃掉，报「字符串未闭合」。
       补一个反斜杠变 `"目录 D:\\"`，运行时仍是「目录 D:\」一个字符。
    """
    结果 = []
    i, n = 0, len(内容)
    while i < n:
        c = 内容[i]
        if 是f串 and c == "{":
            if 内容.startswith("{{", i):
                结果.append("{{")
                i += 2
                continue
            止 = _找字段结束(内容, i)
            if 止 >= 0:
                结果.append(内容[i:止 + 1])
                i = 止 + 1
                continue
            结果.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            结果.append(内容[i:i + 2])
            i += 2
            continue
        if c == 引号:
            结果.append("\\" + c)
        else:
            结果.append(c)
        i += 1
    文本 = "".join(结果)
    run = len(文本) - len(文本.rstrip("\\"))
    if run % 2 == 1:
        文本 += "\\"
    return 文本


def _转义折三引号内容(内容, 引号, 是f串):
    """中文三引号折成 ASCII 三引号时，内容里的同款引号与结尾反斜杠要转义。

    中文三引号可以包含 ASCII 英文引号（如 中文三引号里写 他说"你好"）。
    折成 ASCII 三引号后，结尾的内容引号会跟收尾三连粘在一起，Python
    只按前三个引号收尾，留下一个孤引号报语法错。把内容里的同款引号转义，
    并把结尾奇数个反斜杠补成偶数个，产物才合法且内容不变。
    f-string 的 `{…}` 字段原样保留，不能把字段表达式里的引号转义。
    """
    结果 = []
    i, n = 0, len(内容)
    定界 = 引号[0]
    while i < n:
        c = 内容[i]
        if 是f串 and c == "{":
            if 内容.startswith("{{", i):
                结果.append("{{")
                i += 2
                continue
            止 = _找字段结束(内容, i)
            if 止 >= 0:
                结果.append(内容[i:止 + 1])
                i = 止 + 1
                continue
            结果.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            结果.append(内容[i:i + 2])
            i += 2
            continue
        if c == 定界:
            结果.append("\\" + c)
        else:
            结果.append(c)
        i += 1
    文本 = "".join(结果)
    run = len(文本) - len(文本.rstrip("\\"))
    if run % 2 == 1:
        文本 += "\\"
    return 文本


def _选raw引号(内容):
    """raw 串被折成 ASCII 引号时，挑一个内容里没出现过的定界符。

    raw 串不能转义（`\\"` 在 raw 里是两个字面字符），所以内容里若有
    与定界符相同的引号，就只能换一种定界符：先单引号，再双引号，
    最后三引号。都躲不开时返回 `"`，让编译期如实报错，不悄悄改语义。
    """
    for 候选 in ("'", '"', "'''", '"""'):
        if 候选 in 内容:
            continue
        if len(候选) == 3 and 内容.endswith(候选[0]):
            # 三引号串不能以同款引号结尾（收尾会吃掉它）
            continue
        return 候选
    return '"'


def _转义引号(内容, 引号):
    """把内容里**未转义**的 引号 加上反斜杠。

    已经写成 \\" 的不能碰（再转一次就从「双引号」变成「反斜杠 + 双引号」），
    所以不能简单 replace。
    """
    结果 = []
    k, n = 0, len(内容)
    while k < n:
        ch = 内容[k]
        if ch == "\\" and k + 1 < n:
            结果.append(内容[k:k + 2])
            k += 2
            continue
        if ch == 引号:
            结果.append("\\" + ch)
        else:
            结果.append(ch)
        k += 1
    return "".join(结果)


def 是标识符字符(c):
    return c == "_" or c.isalnum() or (ord(c) > 127 and c.isidentifier())


def _串前缀(s, i):
    """s[i] 是引号时，返回 (前缀, 前缀起点)。

    前缀是 f/r/b/u 的组合（最多两个字母）或中文的「核」。
    前缀前面若紧跟标识符字符，就算不上前缀（x'abc' 里的 abc 不是字符串）。
    """
    if i > 0 and s[i - 1] == "核":
        return "核", i - 1
    k = i
    while k > 0 and i - k < 2 and s[k - 1] in "rRbBuUfF":
        k -= 1
    前缀 = s[k:i]
    if 前缀 and k > 0 and 是标识符字符(s[k - 1]):
        return "", i
    return 前缀, k


def _是f串前缀(s, i):
    """s[i] 处的字符串字面量是不是 f-string。"""
    前缀, _ = _串前缀(s, i)
    return 前缀 == "核" or "f" in 前缀.lower()


def _是raw前缀(s, i):
    """s[i] 处的字符串字面量是不是 raw（r 前缀）。

    raw 串里反斜杠是字面字符：规范化源码 把中文引号折成 ASCII 引号时，
    **不能**给内容里的同款 ASCII 引号加反斜杠 —— r"\"" 在 Python 里
    是「反斜杠 + 引号」两个字符，不是引号。
    """
    前缀, _ = _串前缀(s, i)
    return "r" in 前缀.lower()


def 词左界(s, i):
    return i <= 0 or not 是标识符字符(s[i - 1])


def _pypi英文(名字):
    """中文名 → PyPI 英文包名。认不出来返回 None。

    映射表在 `pypi映射.py` 里 —— 单独一个文件，是为了：
    - 加一条包不用碰内核
    - 能单独跑 `测试/查PyPI映射.py` 自检（撞名、缺说明、映射能不能用）

    `pypi映射.py` 不在（比如裁剪过的发行版）时，一切照旧 ——
    英文名本来就能直接用，少了这张表只是少了中文别名。
    """
    try:
        import pypi映射
    except 可恢复异常:  # noqa: BLE001 - 没有这个模块就用不了中文别名
        return None
    try:
        return pypi映射.英文名(名字)
    except 可恢复异常:  # noqa: BLE001
        return None


作用域失效原因 = None


def _算作用域(源码, 绑定=None, 名字行号=None):
    """算作用域（`作用域.py` 的分析器）。

    `绑定` / `名字行号` 由调用方算好传进来 —— **别在这里再扫一遍**。
    `扫绑定名` 里的 `受保护()` 是 O(串区数) 的，扫两遍代价翻倍
    （实测病态输入「引号交替」从 5.5 ms 涨到 1606 ms）。

    模块不在（裁剪过的发行版）或者分析出错 → 返回 None，
    转译器会退回「全文件绑定集」这个旧行为。
    """
    try:
        import 作用域 as 作用域模块

        return 作用域模块.作用域分析(源码, 绑定, 名字行号)
    except 可恢复异常 as e:  # noqa: BLE001
        # **不要完全静默**。
        #
        # 之前这里是 `except 可恢复异常: return None` —— 结果踩了一次
        # 典型的「静默失效」：`作用域分析.__init__` 的签名（一个参数）
        # 和这里的调用（三个参数）对不上 → TypeError → 被吞掉 →
        # 返回 None → 转译器退回「全文件绑定集」→
        # **作用域功能整个不生效**，而外部一点报错都没有。
        #
        # 那种「不报错、只是行为悄悄变回从前」的失败最难查 ——
        # 为它花了好几轮打桩才定位。所以这里留下痕迹：
        # ① 记到模块级变量，界面/测试能查
        # ② 打印一句（只在真出问题时才响）
        global 作用域失效原因
        作用域失效原因 = "%s: %s" % (type(e).__name__, e)
        主模块 = sys.modules.get("核")
        if 主模块 is None:
            入口 = sys.modules.get("__main__")
            if 入口 is not None and os.path.basename(
                    getattr(入口, "__file__", "") or "") == "核.py":
                主模块 = 入口
        if 主模块 is not None:
            setattr(主模块, "作用域失效原因", 作用域失效原因)
        print("警告：作用域分析不可用（%s）—— 绑定名按全文件算，"
              "局部同名会互相干扰" % 作用域失效原因, file=sys.stderr)
        return None


def 词右界(s, i):
    return i >= len(s) or not 是标识符字符(s[i])


def _词界位置(行文, 词, 起=0):
    """词 在 行文[起:] 里作为**独立词**出现的最后一个位置；没有返回 -1。

    以前判断「这一处是不是 import 行 / 异常类型位」直接用 rfind，
    于是 `核导入仪 = 1` 会被当成 import 行、`核异常处理` 会被当成
    异常引导词。中文没有空格分词，这类误判只能靠词边界来挡：
    引导词前后都不能紧挨标识符字符。
    """
    位置 = -1
    处 = 起
    while True:
        处 = 行文.find(词, 处)
        if 处 < 0:
            return 位置
        if 词左界(行文, 处) and 词右界(行文, 处 + len(词)):
            位置 = 处
        处 += 1


_表达式续接 = set("=+-*/%<>!&|^~,)]}[:.([")


def _核核前文类型(s, i):
    行首 = s.rfind("\n", 0, i) + 1
    前文 = s[行首:i].rstrip(" \t\u3000")
    if not 前文:
        return ""
    if 前文[-1] in "([{,=+-*/%<>!&|^~":
        return "expr"
    尾 = len(前文)
    头 = 尾
    while 头 > 0 and 是标识符字符(前文[头 - 1]):
        头 -= 1
    if 头 < 尾 and 前文[头:尾] in 关键词表:
        return "expr"
    return "code"


def _核核后接中文运算符(s, t, n):
    for 词 in 关键词表:
        if s.startswith(词, t):
            u = t + len(词)
            while u < n and s[u] in " \t\u3000":
                u += 1
            return not (u < n and s[u] in "([{\"'-+0123456789")
    return True


def 是核核注释(s, i):
    """`核核` 在这里是注释开头，还是 `核核某某` 这样一个名字的开头？"""
    if not 词左界(s, i):
        return False
    n = len(s)
    j = i + 2
    if j >= n:
        return True
    if not 是标识符字符(s[j]):
        return True
    k = j
    while k < n and 是标识符字符(s[k]):
        k += 1
    t = k
    while t < n and s[t] in " \t\u3000":
        t += 1
    if t < n and s[t] in _表达式续接:
        return False
    前文类型 = _核核前文类型(s, i)
    if 前文类型 == "expr":
        return False
    if 前文类型 == "code":
        return True
    return _核核后接中文运算符(s, t, n)



def _行尾位置(s, i, n):
    j = s.find("\n", i)
    return n if j < 0 else j


def _收尾命中(s, k, n, 引号, c, 收尾集):
    if len(引号) == 1:
        return _是收尾符(s, k, 收尾集, c)
    if c in 引号别名:
        if (k + 2 < n and s[k] in 收尾集 and s[k + 1] in 收尾集
                and s[k + 2] in 收尾集):
            return True
        return False
    return (k + 2 < n and s[k] == 引号[0] and s[k + 1] == 引号[0]
            and s[k + 2] == 引号[0])


def _跳过串特殊位置(s, k, c, 是f串):
    if s[k] == "\\" and c not in 引号别名:
        return k + 2
    if 是f串 and s[k] == "{":
        if s.startswith("{{", k):
            return k + 2
        字段止 = _找字段结束(s, k)
        if 字段止 >= 0:
            return 字段止 + 1
    return None


def _找串收尾位置(s, 内容起, c, 引号, 收尾集, 是f串, n):
    行末 = s.find("\n", 内容起)
    if 行末 < 0:
        行末 = n
    找到收尾 = False
    k = 内容起
    上限 = 行末 if len(引号) == 1 else n
    while k < 上限:
        跳过 = _跳过串特殊位置(s, k, c, 是f串)
        if 跳过 is not None:
            k = 跳过
            continue
        if _收尾命中(s, k, n, 引号, c, 收尾集):
            if len(引号) == 3 and c in 引号别名:
                k = _三引号收尾起点(s, k, 收尾集)
            找到收尾 = True
            break
        k += 1
    if len(引号) == 1 and 引号自收退路.get(c) is not None:
        B = _自收位置(s, 内容起, c, 行末)
        if B >= 0 and (not 找到收尾 or B < k):
            k = B
            找到收尾 = True
    return k, 找到收尾, 行末


def _改写串定界符(内容, 引号, c, 是f串, 是raw):
    if 引号 != c and len(引号) == 1:
        if 是raw:
            return 内容, _选raw引号(内容)
        return _转义折引号内容(内容, 引号, 是f串), 引号
    if len(引号) == 3 and c in 引号别名:
        if not 是raw:
            return _转义折三引号内容(内容, 引号, 是f串), 引号
        if '"""' not in 内容 and not 内容.endswith('"'):
            return 内容, '"""'
        if "'''" not in 内容 and not 内容.endswith("'"):
            return 内容, "'''"
    return 内容, 引号


def _规范化字符串(s, i, c, nc, n):
    引号 = nc
    if i + 2 < n and s[i + 1] == c and s[i + 2] == c:
        引号 = nc * 3
    收尾集 = 引号收尾.get(c, {c})
    内容起 = i + len(引号)
    是f串 = _是f串前缀(s, i)
    k, 找到收尾, _ = _找串收尾位置(s, 内容起, c, 引号, 收尾集, 是f串, n)
    内容, 出引号 = _改写串定界符(s[内容起:k], 引号, c, 是f串, _是raw前缀(s, i))
    出 = [出引号, 内容]
    if 找到收尾 and k < n:
        出.append(出引号)
        k += len(引号)
    return "".join(出), k


def 规范化源码(s):
    """代码区全角→半角、行首 Tab 按 4 列制表位→空格；字符串与注释内容保持原样。"""
    结果 = []
    i, n = 0, len(s)
    在行首空白 = True
    行首列 = 0
    while i < n:
        c = s[i]
        if c == "\n":
            结果.append(c)
            在行首空白 = True
            行首列 = 0
            i += 1
            continue
        if c == "#":
            j = _行尾位置(s, i, n)
            结果.append(s[i:j])
            在行首空白 = False
            i = j
            continue
        if s.startswith("核核", i) and 是核核注释(s, i):
            j = _行尾位置(s, i, n)
            结果.append(s[i:j])
            在行首空白 = False
            i = j
            continue
        nc = 规范化单字(c)
        if nc in ("'", '"'):
            片段, i = _规范化字符串(s, i, c, nc, n)
            结果.append(片段)
            在行首空白 = False
            continue
        if c == "\u3000" and nc == " ":
            nc = "  "
        if c == "\t" and 在行首空白:
            步 = 4 - (行首列 % 4)
            nc = " " * 步
            行首列 += 步
        elif 在行首空白 and not nc.strip():
            行首列 += len(nc)
        结果.append(nc)
        if nc.strip():
            在行首空白 = False
        i += 1
    return "".join(结果)



_兼容导出未定义清单 = (未定义文件名, 未定义报告, 取报告, 默认报告路径)


_最大嵌套 = 8


_字符串起点 = re.compile(
    r"(?:(?P<py>[rRbBuUfF]{1,2})|(?P<he>核))?"
    # 全角/中文引号也要认：规范化源码 会把「」『』“”‘’ 折成普通引号，
    # 内核拿它们当字符串边界。高亮若只认 ASCII 引号，同一段文字
    # 内核说是字符串、高亮说是代码 —— 两边口径必须一致。
    r"(?P<q>'''|\"\"\"|“{3}|”{3}|‘{3}|’{3}|「{3}|」{3}|『{3}|』{3}|'|\"|\u300c|\u300d|\u300e|\u300f|\u201c|\u201d|\u2018|\u2019)"
)


引号收尾 = {
    '"': {'"'},
    "'": {"'"},
    "\u201c": {"\u201d"},                       # “ → ”
    "\u201d": {"\u201d", "\u300d", "\u300f"},   # ” （手误只打右边）
    "\u2018": {"\u2019"},                       # ‘ → ’
    "\u2019": {"\u2019"},                       # ’
    "\u300c": {"\u300d"},                       # 「 → 」
    "\u300d": {"\u300d", "\u300f", "\u201d"},   # 」
    "\u300e": {"\u300f"},                       # 『 → 』
    "\u300f": {"\u300f", "\u201d"},             # 』
}


引号自收退路 = {
    "\u201c": "\u201d",   # “ → 也用 “ 收（手误只打了左边两次）
    "\u2018": "\u2019",
    "\u300c": "\u300d",
    "\u300e": "\u300f",
}


自收后随 = set(")]}）］｝,，:：;；") | set("+-*/%=<>!&|^~") | set(" \t\r") | {"#"}


注释引导 = ("#", "\uff03")


_数字 = re.compile(
    r"""
    (?:
        0[xX][0-9a-fA-F_]+
      | 0[bB][01_]+
      | 0[oO][0-7_]+
      | (?:\d[\d_]*)?\.\d[\d_]*(?:[eE][+-]?\d+)?
      | \d[\d_]*(?:\.(?!\.)[\d_]*)?(?:[eE][+-]?\d+)?
    )
    """,
    re.X,
)


def _自收位置(s, j, 开引号, 行末=None):
    """同款左引号「可以当收尾」的第一个位置；没有则 -1。

    条件是：它的**下一个字符**是分隔符 / 运算符 / 行尾（见 自收后随）。
    这样 `核说（“他说“你好”）` 里内层那个 “ 不会被误认成收尾
    （它后面跟的是汉字「你」），而 `核说（“甲“）` 里的能认出
    （后面是「）」）。
    """
    n = 行末 if 行末 is not None else len(s)
    k = j
    while k < n:
        if s[k] == "\\" and 开引号 not in 引号别名:
            k += 2
            continue
        if s[k] == 开引号:
            后 = s[k + 1] if k + 1 < n else ""
            if 后 == "" or 后 in 自收后随:
                return k
        k += 1
    return -1


def _三引号收尾起点(s, k, 收尾集):
    """中文三引号闭合从 k 开始时，返回真正的收尾起点。

    内容结尾也带同款右引号时会形成 4 个以上连续收尾符；
    最后三个才是定界符收尾，前面多出的属于内容。
    """
    尾 = k + 3
    n = len(s)
    while 尾 < n and s[尾] in 收尾集:
        尾 += 1
    return 尾 - 3


def _找三引号结束(s, j, 引号, n):
    k = j
    收尾集 = 引号收尾.get(引号[0], {引号[0]})
    中文起 = 引号[0] in 引号别名
    while k < n:
        if s[k] == "\\" and not 中文起:
            k += 2
            continue
        if 中文起:
            if (k + 2 < n and s[k] in 收尾集 and s[k + 1] in 收尾集
                    and s[k + 2] in 收尾集):
                return _三引号收尾起点(s, k, 收尾集)
        elif s.startswith(引号, k):
            return k
        k += 1
    return n


def _找单引号结束(s, j, 引号, n):
    收尾 = 引号收尾.get(引号[0], {引号[0]})
    行末 = s.find("\n", j)
    if 行末 < 0:
        行末 = n
    A = -1
    k = j
    中文引号 = 引号[0] in 引号别名
    while k < 行末:
        if s[k] == "\\" and not 中文引号:
            k += 2
            continue
        if s[k] in 收尾 and _是收尾符(s, k, 收尾, 引号[0]):
            A = k
            break
        k += 1
    if 引号自收退路.get(引号[0]) is None:
        return A if A >= 0 else n
    B = _自收位置(s, j, 引号[0], 行末)
    if B >= 0 and (A < 0 or B < A):
        return B
    return A if A >= 0 else n


def _找引号结束(s, j, 引号):
    n = len(s)
    if len(引号) == 3:
        return _找三引号结束(s, j, 引号, n)
    return _找单引号结束(s, j, 引号, n)



def 扫描行(s, 起始引号=None):
    """一次扫完一行，给出字符串区间、注释起点、跨行未闭合的三引号。

    为什么必须一次扫完：字符串里可以写「核核」，注释里可以写引号，
    分几遍各自用正则找必然打架 —— 0.0.12 实测到的
    「字符串内容被关键字色覆盖」「注释里的引号被当成字符串开头」
    都是这么来的。左到右逐字符扫，谁先出现谁优先，语义唯一，
    而且与 转译器 的扫描次序一致。

    起始引号 非空表示本行开头就已经处在某个三引号串内部
    （由上一行的块状态传下来）。

    返回 (字符串区间列表, 注释起点或 -1, 未闭合的三引号或 None)。
    """
    # 同一行在一次高亮里会被问五遍（块头判定、括号配对、异常名、块尾、
    # 缩进线各调一次），而 扫描行 是逐字符 Python 循环：粘贴进来的
    # 200K 单行文件每遍都要扫完，实测一次 rehighlight 0.7 秒。
    # 按 (行文本, 起始引号) 缓存结果 —— 字符串哈希在 C 层做，几十微秒。
    # 返回**拷贝**的区间列表：调用方有的会 append / 排序，
    # 共享同一个 list 会把缓存带坏。
    区间, 注释起, 未闭合 = _扫描行缓存(s, 起始引号)
    return list(区间), 注释起, 未闭合


def _扫起始续引号(s, 起始引号, n):
    区间: list[tuple[int, int]] = []
    if not 起始引号:
        return 区间, 0, None
    结束 = _找引号结束(s, 0, 起始引号)
    if 结束 >= n:
        区间.append((0, n))
        return 区间, n, 起始引号
    止 = min(结束 + len(起始引号), n)
    区间.append((0, 止))
    return 区间, 止, None


def _匹配字符串起点(s, i):
    m = _字符串起点.match(s, i)
    if not m:
        return None
    前缀 = m.group("py") or m.group("he")
    if 前缀 and i > 0 and 是标识符字符(s[i - 1]):
        return None
    引号 = m.group("q")
    内容起 = m.end()
    是f串 = bool(m.group("he")) or "f" in (m.group("py") or "").lower()
    结束 = (_找f串结束(s, 内容起, 引号) if 是f串
            else _找引号结束(s, 内容起, 引号))
    return 引号, 结束


@functools.lru_cache(maxsize=1024)
def _扫描行缓存(s, 起始引号):
    """`扫描行` 的缓存内核，语义与返回值完全同 `扫描行`（私有）。"""
    n = len(s)
    区间, i, 未完引号 = _扫起始续引号(s, 起始引号, n)
    if 未完引号 is not None:
        return 区间, -1, 未完引号
    while i < n:
        c = s[i]
        if c in 注释引导:
            return 区间, i, None
        if s.startswith("核核", i) and 是核核注释(s, i):
            return 区间, i, None
        命中 = _匹配字符串起点(s, i)
        if 命中:
            引号, 结束 = 命中
            if 结束 >= n and len(引号) == 3:
                区间.append((i, n))
                return 区间, -1, 引号
            止 = min(结束 + len(引号), n)
            区间.append((i, 止))
            i = 止 if 止 > i else i + 1
            continue
        i += 1
    return 区间, -1, None



def _f串收尾命中(s, k, n, 引号, 收尾, 三, 中文):
    if not 三:
        return s[k] in 收尾 and _是收尾符(s, k, 收尾, 引号[0])
    if 中文:
        return (k + 2 < n and s[k] in 收尾 and s[k + 1] in 收尾
                and s[k + 2] in 收尾)
    return s.startswith(引号, k)


def _找f串结束(s, j, 引号, 层=0):
    """f-string 的收尾位置；找不到返回 len(s)。"""
    if 层 >= _最大嵌套:
        return len(s)
    n = len(s)
    三 = len(引号) == 3
    收尾 = 引号收尾.get(引号[0], {引号[0]})
    中文 = 引号[0] in 引号别名
    k = j
    while k < n:
        c = s[k]
        if c == "\\" and not 中文:
            k += 2
            continue
        if c == "{":
            if s.startswith("{{", k):
                k += 2
                continue
            结束 = _找字段结束(s, k, 层 + 1)
            k = 结束 + 1 if 结束 >= 0 else k + 1
            continue
        if _f串收尾命中(s, k, n, 引号, 收尾, 三, 中文):
            return _三引号收尾起点(s, k, 收尾) if (三 and 中文) else k
        k += 1
    return n



def _查串头(s, i):
    """s[i:] 是否是一个字符串字面量的开头。是则返回 (前缀, 引号, 内容起)。

    与 扫描行 / 尝试字符串 共用同一套判断（含「前缀后面不能紧跟标识符字符」），
    免得三处各写一份再慢慢漂移。
    """
    m = _字符串起点.match(s, i)
    if not m:
        return None
    py前缀 = m.group("py")
    he前缀 = m.group("he")
    前缀 = py前缀 or he前缀
    if 前缀 and i > 0 and 是标识符字符(s[i - 1]):
        return None
    if he前缀:
        return "f", m.group("q"), m.end()
    return (py前缀 or ""), m.group("q"), m.end()


def _找字段结束(s, i, 层=0):
    """s[i] == '{'，返回配对的 '}'；失败返回 -1。

    层 是「嵌套了几层 f-string 字段」。超过 _最大嵌套 就不再往下钻，
    否则「字段里开 f-string、f-string 里又开字段」会无限递归。
    """
    if 层 >= _最大嵌套:
        return -1
    深度 = 0
    k, n = i + 1, len(s)
    while k < n:
        # 字段里可以再放字符串，而字符串里可以再有 {…}（嵌套 f-string）。
        # 交给 _跳过字符串 递归处理，层数由 _最大嵌套 封顶。
        串 = _跳过字符串(s, k, 层 + 1)
        if 串 > k:
            k = 串
            continue
        c = s[k]
        归 = 规范化单字(c)
        if 归 in "([{":
            深度 += 1
        elif 归 in ")}]":
            # 只有原样的 ASCII `}` 才是当前字段的收尾；全角 ｝ 若前面没有
            # 对应开括号，不能把字段提前截断。
            if c == "}" and 深度 == 0:
                return k
            深度 -= 1
        k += 1
    return -1


def _跳过字符串(s, i, 层=0):
    """若 s[i:] 是字符串字面量，返回它之后的位置；否则返回 -1。"""
    if 层 >= _最大嵌套:
        return -1
    头 = _查串头(s, i)
    if 头 is None:
        return -1
    前缀, 引号, 内容起 = 头
    if "f" in 前缀.lower():
        结束 = _找f串结束(s, 内容起, 引号, 层 + 1)
    else:
        结束 = _找引号结束(s, 内容起, 引号)
    return min(结束 + len(引号), len(s))


def _切分字段(字段):
    """把 f-string 花括号内容切成「表达式」和「!转换:格式」两段。

    三个容易切错的地方（P2-17）：

    ① **字符串字面量里的冒号不是格式分隔符**。
       `核"{'a:b' + 核长度(乙)}"` 里那个 `:` 在字符串内部，
       以前会在它上面切开，于是后半段 `b' + 核长度(乙)` 不参与翻译，
       产物里留下中文函数名 → NameError。
       所以要在扫描时维护「是否在字符串里」的状态，串内不切。

    ② **`!=` 不是转换符**。`!` 只有在后面不是 `=` 时才是转换
       （`!r` / `!s` / `!a`）。以前 `{甲 != 核长度(乙)}` 会在 `!=`
       的 `!` 上切开，把 `= 核长度(乙)` 当成「转换+格式」原样留下，
       `核长度` 因此没被翻译 → NameError。

    ③ 字符串要按内核同一个扫描器整段跳过。以前手写状态机只记单引号，
       字段里放三引号串（`核"{\"\"\"甲\"乙:丙\"\"\"}"`）时，串里那个
       英文引号会让状态提前结束，冒号被当格式分隔符切开。
    """
    深度 = 0
    k = 0
    长 = len(字段)
    while k < 长:
        c = 字段[k]
        头 = _查串头(字段, k)
        if 头 is not None:
            前缀, 引号, 内容起 = 头
            if "f" in 前缀.lower():
                结束 = _找f串结束(字段, 内容起, 引号)
            else:
                结束 = _找引号结束(字段, 内容起, 引号)
            if 结束 >= 长:
                # 字符串没闭合：后面的冒号/感叹号都还在串里，不切
                return 字段, ""
            k = min(结束 + len(引号), 长)
            continue
        归 = 规范化单字(c)
        if 归 in "([{":
            深度 += 1
        elif 归 in ")]}":
            深度 -= 1
        elif 深度 == 0:
            if 归 == ":":
                # 全角 ： 也按格式说明分隔符切，但把分隔符归一成 ASCII，
                # 否则后缀原样写回产物会留下全角冒号导致语法错误。
                return 字段[:k], ":" + 字段[k + 1:]
            if 归 == "!":
                # `!=` / `!==` 是比较，不是转换符（全角/混用同样归一后判）
                if (k + 1 < 长
                        and 规范化单字(字段[k + 1]) == "="):
                    k += 1
                    continue
                return 字段[:k], "!" + 字段[k + 1:]
        k += 1
    return 字段, ""


赋值算符 = (
    "**=", "//=", ">>=", "<<=", "+=", "-=", "*=", "/=", "%=",
    "&=", "|=", "^=", "=",
)


def _是函数定义引导(左):
    """`(` 左边的文本是不是函数定义引导（含英文 `def`）。

    中英文关键字允许混写：`核定义 名` / `核异步 核定义 名` / `def 名` /
    `async def 名` 都算。但必须是「引导词 + 函数名」本身，
    `def f(cb=(…` 里默认值括号左边的 `def f(cb=` 不能也算定义引导。
    """
    左 = 左.strip()
    for 异步 in ("核异步", "async"):
        if (左.startswith(异步) and len(左) > len(异步)
                and 左[len(异步)].isspace()):
            左 = 左[len(异步):].lstrip()
            break
    for 引导 in ("核定义", "def"):
        if 左.startswith(引导):
            余 = 左[len(引导):]
            if not 余 or not 余[0].isspace():
                continue
            余 = 余.strip()
            return bool(余) and 余.isidentifier()
    return 左 in ("核匿名", "lambda")


def _掩码串与注释(s):
    """把字符串和注释的内容换成空格（长度、换行与原文一一对应）。

    上下文判断（是不是 import 行、异常类型位、类基类括号……）只看代码，
    不能把字符串或注释里的 `from`、`except`、`核类` 当成语法引导词。
    以前这些判断直接截原始行前缀做 `_词界位置`，于是
    `核说("from"); 核正弦 = 1` 会把赋值目标译成 `sin`，
    后面的 `核说(核正弦)` 又按绑定名保留中文，直接 NameError。
    """
    干净 = list(s)
    起始引号 = None
    行起 = 0
    for 行文 in s.split("\n"):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)
        for 起, 止 in 串区:
            for k in range(起, min(止, len(行文))):
                干净[行起 + k] = " "
        if 注释起 is not None and 注释起 >= 0:
            for k in range(注释起, len(行文)):
                干净[行起 + k] = " "
        行起 += len(行文) + 1
    return "".join(干净)


def _跳过异常空白(干净文, k):
    n = len(干净文)
    while k < n:
        if 干净文[k] in " \t":
            k += 1
            continue
        if 干净文[k] == "\\" and k + 1 < n:
            if 干净文[k + 1] == "\n":
                k += 2
                continue
            if (干净文[k + 1] == "\r" and k + 2 < n
                    and 干净文[k + 2] == "\n"):
                k += 3
                continue
        return k
    return k


def _配平的括号区间(干净文, k):
    深 = 0
    j = k
    while j < len(干净文):
        c = 干净文[j]
        if c == "(":
            深 += 1
        elif c == ")":
            深 -= 1
            if 深 == 0:
                return (k, j)
        j += 1
    return None


def _算异常元组区间(s):
    """找出 `核异常 (` / `核抛出 (` / `except (` / `raise (` 括号内的绝对字符区间。"""
    干净文 = _掩码串与注释(s)
    区间 = []
    for 词 in ("核异常", "核抛出", "except", "raise"):
        搜索 = 0
        while True:
            位 = 干净文.find(词, 搜索)
            if 位 < 0:
                break
            搜索 = 位 + len(词)
            if not (词左界(干净文, 位)
                    and 词右界(干净文, 位 + len(词))):
                continue
            k = _跳过异常空白(干净文, 搜索)
            if k >= len(干净文) or 干净文[k] != "(":
                continue
            对 = _配平的括号区间(干净文, k)
            if 对 is not None:
                区间.append(对)
    return 区间



def _算类基区间(s):
    """找出 `核类 名(…)` / `class 名(…)` 基类括号的绝对字符区间（可跨行）。

    `_在类基位置` 原先只看当前行行首前缀：基类写成多行时
    `核类 狗(\\n    核数学库,\\n):` 的续行看不到 `核类`，
    `核数学库` 不会被译成 `math`，运行时报 NameError。
    与异常元组区间一样预先标出括号范围，续行也能认出基类位置。
    """
    干净文 = _掩码串与注释(s)
    区间 = []
    for 词 in ("核类", "class"):
        搜索 = 0
        while True:
            位 = 干净文.find(词, 搜索)
            if 位 < 0:
                break
            搜索 = 位 + len(词)
            if not (词左界(干净文, 位)
                    and 词右界(干净文, 位 + len(词))):
                continue
            k = 搜索
            # 类名之后、冒号之前出现的第一个 `(` 才是基类列表。
            # 没有基类时 `class 狗:` 的冒号会先出现，不能把类体里的调用
            # `f()` 的括号当成基类括号。
            while k < len(干净文) and 干净文[k] not in ":：;；":
                if 干净文[k] == "(":
                    break
                k += 1
            if k >= len(干净文) or 干净文[k] != "(":
                continue
            深 = 0
            j = k
            while j < len(干净文):
                c = 干净文[j]
                if c == "(":
                    深 += 1
                elif c == ")":
                    深 -= 1
                    if 深 == 0:
                        区间.append((k, j))
                        break
                j += 1
    return 区间

# -*- coding: utf-8 -*-
"""核语言绑定扫描、语法错误与顶层转译入口。"""

from 核词法 import (
    是标识符字符, 词左界, 词右界, _词界位置, 规范化源码,
    扫描行,
)
from 核转译 import 转译器


_绑定引导词 = {
    "核在", "遍历", "核导入", "核从", "核作为", "核若", "核否则", "核返回",
    "核略过",
    # 以下英文关键字用于中英文混写时阻止 `_取绑定目标` 把它们当绑定名。
    "in", "as", "import", "from", "if", "else", "elif", "for", "while",
    "def", "class", "return", "raise", "except", "finally", "try", "with",
    "del", "global", "nonlocal", "lambda", "pass", "break", "continue",
}


def _取下一个名字(行文, 起点, 受保护):
    """取起点之后紧挨着的一个标识符（用于 `核作为` / `as` 别名）。"""
    i = 起点
    while i < len(行文) and 行文[i] in " \t\u3000":
        i += 1
    起 = i
    while i < len(行文) and 是标识符字符(行文[i]):
        i += 1
    if i > 起 and not 受保护(起):
        return 行文[起:i]
    return ""


def _取绑定目标(行文, 起点, 受保护):
    """从引导词之后取出被绑定的名字（支持逗号并列和括号解包）。"""
    名字 = []
    i = 起点
    括号深 = 0
    while True:
        i = _跳过绑定空白(行文, i, " \t\r")
        if i >= len(行文):
            break
        c = 行文[i]
        if c in "([{（［｛":
            括号深 += 1
            i += 1
            continue
        if c in ")]}）］｝":
            括号深 = max(0, 括号深 - 1)
            i += 1
            continue
        起 = i
        while i < len(行文) and 是标识符字符(行文[i]):
            i += 1
        if i == 起:
            break
        if 行文[起:i] in _绑定引导词:
            break
        if not 受保护(起):
            名字.append(行文[起:i])
        j = _跳过绑定空白(行文, i, " \t\r")
        if j < len(行文) and 行文[j] in ",，":
            i = j + 1
            continue
        if 括号深 > 0:
            i = j
            continue
        break
    return 名字


def _跳过绑定空白(行文, i, 空白):
    while i < len(行文) and 行文[i] in 空白:
        i += 1
    return i


def 只由左值字符组成(前缀):
    """前缀是不是「赋值左边允许的字符组合」。

    用于识别链式与解包赋值：`甲 = 乙 = 1` / `甲, 乙 = …` / `(甲, 乙) = …`。
    这些前缀里只该出现名字、`=`、`*`、逗号、括号与空白；出现别的
    （`+`、`:`、`核说(` 之类）就说明当前不在左值位置。

    为什么不能简单用 `前缀.isidentifier()`：`甲 = ` 显然不是标识符，
    但它正是链式赋值里下一个目标的前缀。
    """
    允许 = set(" ,，") | set("()[]{}") | set("（［｛）］｝")
    允许 |= {"=", "*", chr(32), chr(9), chr(13)}
    for c in 前缀:
        if c in 允许 or 是标识符字符(c):
            continue
        return False
    return bool(前缀)


def _抹掉串与注释(行文, 串区, 注释起):
    """把字符串内容与注释**换成空格**，长度和位置都不变。

    给「跨行取参数」用：拼起来的签名要再交给 `_取参数段` 切，
    而那里的 `受保护(位置)` 只认**当前这一行**的串区；拼上后面几行后，
    位置已经对不上任何一行了。与其让 受保护 形同虚设（字符串里的
    `,` `(` 会被当成真的分隔符），不如先把串和注释抹成空格再拼。
    """
    出 = list(行文)
    for 起, 止 in 串区:
        for k in range(起, min(止, len(出))):
            出[k] = " "
    if 注释起 is not None and 注释起 >= 0:
        for k in range(注释起, len(出)):
            出[k] = " "
    return "".join(出)


def _括号净增量(行文, 受保护):
    """这一行让括号深度净增多少（串和注释里的括号不算）。"""
    开 = 闭 = 0
    for k, c in enumerate(行文):
        if 受保护(k):
            continue
        if c in "([{":
            开 += 1
        elif c in ")]}":
            闭 += 1
    return 开 - 闭


def _取参数段(行文, 起点, 受保护):
    """取出 `核定义 名(...)` 参数表里**顶层逗号**分开的那几段。

    以前是 `行文.find(")")` 找第一个右括号、再按所有逗号切：
        核定义 f(cb=(核正弦, 核余弦)):
    第一个 `)` 是默认值里那个，切出来的第二段是 `核余弦` —— 它被当成
    参数名收进绑定集，于是默认值里的 `核余弦` 不再译成 cos，
    产物 `def f(cb=(sin, 核余弦))` 一运行就 NameError。
    这里按括号深度配对、只切顶层逗号，字符串与注释里的符号一概跳过。
    """
    括号起 = -1
    for k in range(起点, len(行文)):
        if 受保护(k):
            continue
        c = 行文[k]
        if c == "(":
            括号起 = k
            break
        if c in ":：":
            return []
    if 括号起 < 0:
        return []
    深 = 0
    段起 = 括号起 + 1
    段们 = []
    for k in range(括号起, len(行文)):
        if 受保护(k):
            continue
        c = 行文[k]
        if c in "([{":
            深 += 1
        elif c in ")]}":
            深 -= 1
            if 深 == 0:
                段们.append(行文[段起:k])
                return 段们
        elif c == "," and 深 == 1:
            段们.append(行文[段起:k])
            段起 = k + 1
    # 括号跨行没闭合：本行能认出的那几段照样收，剩下的交给下一行
    if 行文[段起:].strip():
        段们.append(行文[段起:])
    return 段们


def _括号层次(行文, 受保护=None, 止=None):
    """返回每个位置处的方括号深度列表（字符串/注释里的括号默认排除）。

    只给 扫绑定名 判「这个名字是不是在括号里」用，不追求通用。
    受保护(位置) 为真时该位置的括号不计数 —— 否则字符串里的 `(` 会把
    后面整行的深度都抬高，绑定判定跟着错。
    """
    深 = 0
    表 = []
    for k, c in enumerate(行文):
        if 止 is not None and k >= 止:
            break
        表.append(深)
        if 受保护 is not None and 受保护(k):
            continue
        if c in "([{":
            深 += 1
        elif c in ")]}":
            深 = max(0, 深 - 1)
    return 表


def _找顶层赋值(行文, 受保护, 起=0, 止=None):
    """从 起 到 止，找本语句第一个**真正的赋值**算符位置。

    排除比较类：`==` `<=` `>=` `!=` `=>`；复合赋值（`+=` 等）不在这里
    算「新名字绑定」，它们的目标本来就已经存在（`甲 += 1` 会由旧路径接住）。
    括号里的 `=`（关键字实参、函数默认值）一律不算 —— 那不是绑定。
    """
    n = len(行文) if 止 is None else 止
    深 = 0
    i = 起
    while i < n:
        if 受保护(i):
            i += 1
            continue
        c = 行文[i]
        if c in "([{":
            深 += 1
        elif c in ")]}":
            深 = max(0, 深 - 1)
        elif c == "=" and 深 == 0:
            前 = 行文[i - 1] if i > 0 else ""
            后 = 行文[i + 1] if i + 1 < n else ""
            if 后 in ("=", ">"):
                i += 2
                continue
            if 前 in "<>!+-*/%&|^=":
                i += 1
                continue
            return i
        i += 1
    return -1


def _开括号前是名字或右括号(行文, k):
    p = k - 1
    while p >= 0 and 行文[p] in " \t":
        p -= 1
    return p >= 0 and (是标识符字符(行文[p]) or 行文[p] in ")]}")


def _是左值目标(行文, i, j, 止):
    """名字（行文[i:j]）是不是一个可以直接绑定的赋值目标。"""
    k = j
    while k < 止 and 行文[k] in " \t":
        k += 1
    if k < 止 and 行文[k] in "[(.":
        return False
    深 = 0
    for k in range(i - 1, -1, -1):
        c = 行文[k]
        if c in ")]}":
            深 += 1
            continue
        if c in "([{":
            if 深:
                深 -= 1
                continue
            if _开括号前是名字或右括号(行文, k):
                return False
            continue
        if c in ",;" and 深 == 0:
            break
        if c == "." and 深 == 0:
            return False
    return True


def _左值目标名字(行文, 起, 止, 受保护):
    """收集一段左值（`核正弦, 乙` / `(甲, 乙)`）里的绑定名。"""
    名字 = []
    i = 起
    while i < 止:
        c = 行文[i]
        if c == "_" or c.isalnum() or c.isidentifier():
            j = i
            while j < 止 and (
                行文[j] == "_" or 行文[j].isalnum() or 行文[j].isidentifier()
            ):
                j += 1
            if not 受保护(i) and _是左值目标(行文, i, j, 止):
                名字.append(行文[i:j])
            i = j
            continue
        i += 1
    return 名字


_块引导词 = (
    "核若", "又核若", "核否则", "核用", "核循环若", "核定义",
    "核类", "核试", "核异常", "核最终", "核带", "核异步",
    # match/case（任务 B）：两个都是块头 ——
    # `核匹配 值:` 开一层，`核情况 ...:` 在里面再开一层。
    "核匹配", "核情况",
    # 英文关键字（中英文混写）：行内单行块 `if 甲: 乙 = 1` 的冒号前面
    # 是条件而不是左值，不排掉会把条件里的名字误收进绑定集。
    "if", "elif", "else", "for", "while", "def", "class", "try",
    "except", "finally", "with", "async",
)


def _块头有同行体(文本):
    """块头冒号后同一行还有内容吗（`核定义 f(): 核返回 1` 这种内联体）。

    `文本` 是已抹掉字符串与注释的签名/块头文本；默认值、注解、lambda
    里的冒号都在括号内，只有括号外那个才是块冒号。
    """
    深 = 0
    for i, 字 in enumerate(文本):
        if 字 in "([{（［｛【":
            深 += 1
        elif 字 in ")]}）］｝】":
            if 深 > 0:
                深 -= 1
        elif 字 in (":", "：") and 深 == 0:
            return bool(文本[i + 1:].strip())
    return False


def _扫行内别名(行文, 受保护, 绑):
    待别名 = False
    for 引导 in ("核作为", "as"):
        处 = 0
        while True:
            处 = 行文.find(引导, 处)
            if 处 < 0:
                break
            起点 = 处 + len(引导)
            处 = 起点
            if not (词左界(行文, 处 - len(引导)) and 词右界(行文, 起点)):
                continue
            if 受保护(处 - len(引导)):
                continue
            名 = _取下一个名字(行文, 起点, 受保护)
            if 名:
                绑(名)
            elif 行文[起点:].strip() == "\\":
                待别名 = True
    return 待别名


def _收函数参数绑定(行文, 行集, 行号, 起始引号, 串区, 注释起,
                 起点, 绑定, 记行号, 名字行号):
    _末行 = 行号
    参数文 = _抹掉串与注释(行文, 串区, 注释起)
    深 = 参数文.count("(") - 参数文.count(")")
    后行 = 行号
    后续引号 = 起始引号
    while 深 > 0 and 后行 < len(行集):
        后文 = 行集[后行]
        后行 += 1
        _末行 = 后行
        后串区, 后注释起, 后续引号 = 扫描行(后文, 后续引号)
        抹后 = _抹掉串与注释(后文, 后串区, 后注释起)
        参数文 += "\n" + 抹后
        深 += 抹后.count("(") - 抹后.count(")")
    _参数行 = _末行 if _块头有同行体(参数文) else _末行 + 1
    for 段 in _取参数段(参数文, 起点, lambda _位: False):
        段 = 段.strip()
        段 = 段.split("=")[0].strip()
        段 = 段.split(":")[0].strip()
        段 = 段.lstrip("*")
        位 = 参数文.find(段, 起点)
        if 段 and 段.isidentifier() and 位 >= 0:
            绑定.add(段)
            if 记行号:
                名字行号.setdefault(段, set()).add(_参数行)


def _扫引导绑定(行文, 行集, 行号, 起始引号, 串区, 注释起,
              受保护, 绑, 绑定, 记行号, 名字行号):
    for 引导 in ("核删", "核用", "核定义", "核类",
                 "核全局", "核非局部",
                 "del", "for", "def", "class", "global", "nonlocal"):
        处 = 0
        while True:
            处 = 行文.find(引导, 处)
            if 处 < 0:
                break
            起点 = 处 + len(引导)
            处 = 起点
            if not (词左界(行文, 处 - len(引导)) and 词右界(行文, 起点)):
                continue
            if 受保护(处 - len(引导)):
                continue
            for 名 in _取绑定目标(行文, 起点, 受保护):
                绑(名)
            if 引导 in ("核定义", "def"):
                _收函数参数绑定(行文, 行集, 行号, 起始引号, 串区, 注释起,
                               起点, 绑定, 记行号, 名字行号)


def _找语句止(行文, 受保护, 语句起):
    k = 语句起
    while k < len(行文):
        if 受保护(k):
            k += 1
            continue
        if 行文[k] == ";":
            return k
        k += 1
    return len(行文)


def _找顶层冒号(行文, 受保护, 深表, 起, 止):
    for k in range(起, 止):
        if 受保护(k) or 深表[k] != 0:
            continue
        if 行文[k] in ":：":
            return k
    return -1


def _收赋值左值(行文, 受保护, 深表, 语句起, 赋处, 绑):
    左值起, 左值止 = 语句起, 赋处
    冒处 = _找顶层冒号(行文, 受保护, 深表, 语句起, 赋处)
    if 冒处 >= 0:
        头 = 行文[语句起:冒处].strip()
        引导 = 头.split()[0] if 头 else ""
        if 引导 in _块引导词:
            左值起 = 冒处 + 1
        else:
            左值止 = 冒处
    for 名 in _左值目标名字(行文, 左值起, 左值止, 受保护):
        绑(名)


def _前缀是块头(前缀):
    if not (前缀.endswith(":") or 前缀.endswith("：")):
        return False
    引导 = 前缀.split()[0] if 前缀 else ""
    return 引导 in _块引导词


def _是海象(行文, j, 语句止):
    k = j
    while k < 语句止 and 行文[k] in " \t":
        k += 1
    return 行文[k:k + 2] == ":="


def _是赋值绑定目标(行文, i, j, 前缀, 深, 受保护, 语句止):
    if 受保护(i):
        return False
    if _是海象(行文, j, 语句止):
        return True
    if 深 != 0:
        return False
    if not (not 前缀 or 只由左值字符组成(前缀) or _前缀是块头(前缀)
            or 前缀.endswith("=")):
        return False
    return 转译器._后面是等号(行文, j)


def _扫赋值名前缀(行文, 受保护, 深表, 语句起, 语句止, 绑):
    i = 语句起
    while i < min(语句止, len(行文)):
        c = 行文[i]
        if c == "_" or c.isalnum() or c.isidentifier():
            j = i
            while j < 语句止 and (
                行文[j] == "_" or 行文[j].isalnum() or 行文[j].isidentifier()
            ):
                j += 1
            前缀 = 行文[语句起:i].strip()
            if _是赋值绑定目标(行文, i, j, 前缀, 深表[i], 受保护, 语句止):
                绑(行文[i:j])
            i = j
            continue
        i += 1


def _扫赋值绑定(行文, 受保护, 绑):
    深表 = _括号层次(行文, 受保护)
    语句起 = 0
    while 语句起 <= len(行文):
        语句止 = _找语句止(行文, 受保护, 语句起)
        赋处 = _找顶层赋值(行文, 受保护, 语句起, 语句止)
        if 赋处 >= 0:
            _收赋值左值(行文, 受保护, 深表, 语句起, 赋处, 绑)
        _扫赋值名前缀(行文, 受保护, 深表, 语句起, 语句止, 绑)
        语句起 = 语句止 + 1


def 扫绑定名(s, 记行号=False):
    """先扫一遍，收集全文件的「绑定名」。"""
    绑定 = set()
    名字行号: dict[str, set[int]] = {}
    起始引号 = None
    行集 = s.split("\n")
    括号深 = 0
    待别名 = False
    for 行号, 行文 in enumerate(行集, 1):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)

        def 受保护(位置, _串区=串区, _注释起=注释起):
            if any(起 <= 位置 < 止 for 起, 止 in _串区):
                return True
            return _注释起 is not None and _注释起 >= 0 and 位置 >= _注释起

        def 绑(名):
            绑定.add(名)
            if 记行号:
                名字行号.setdefault(名, set()).add(行号)

        if 待别名:
            余行 = 行文.strip()
            名 = _取下一个名字(行文, 0, 受保护)
            if 名:
                绑(名)
                待别名 = False
            elif not (余行 == "\\" or
                      (余行.endswith("\\") and not 余行[:-1].strip())):
                待别名 = False

        待别名 = _扫行内别名(行文, 受保护, 绑) or 待别名

        if 括号深 > 0:
            括号深 += _括号净增量(行文, 受保护)
            if 括号深 < 0:
                括号深 = 0
            continue

        _扫引导绑定(行文, 行集, 行号, 起始引号, 串区, 注释起,
                  受保护, 绑, 绑定, 记行号, 名字行号)
        _扫赋值绑定(行文, 受保护, 绑)
        括号深 += _括号净增量(行文, 受保护)
        if 括号深 < 0:
            括号深 = 0
    if 记行号:
        return 绑定, 名字行号
    return 绑定


def _定义位置有效(行文, 位, 长度, 串区, 注释起):
    if not (词左界(行文, 位) and 词右界(行文, 位 + 长度)):
        return False
    if any(起 <= 位 < 止 for 起, 止 in 串区):
        return False
    return not (注释起 is not None and 注释起 >= 0 and 位 >= 注释起)


def _取定义名(行文, 起点):
    k = 起点
    while k < len(行文) and 行文[k] in " \t　":
        k += 1
    起 = k
    while k < len(行文) and 是标识符字符(行文[k]):
        k += 1
    return 行文[起:k]


def _收定义引导(行文, 引导, 串区, 注释起, 定义):
    处 = 0
    while True:
        处 = 行文.find(引导, 处)
        if 处 < 0:
            break
        位 = 处
        处 = 位 + len(引导)
        if not _定义位置有效(行文, 位, len(引导), 串区, 注释起):
            continue
        名 = _取定义名(行文, 处)
        if 名 and 名.isidentifier():
            定义.add(名)


def 扫定义名(s):
    """收集 `核定义 X` / `核类 X` 定义出来的名字（只这两类）。"""
    定义: set[str] = set()
    起始引号 = None
    for 行文 in s.split("\n"):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)
        for 引导 in ("核定义", "核类", "def", "class"):
            _收定义引导(行文, 引导, 串区, 注释起, 定义)
    return 定义


def _位置在串区(位置, 串区):
    return any(起 <= 位置 < 止 for 起, 止 in 串区)


def _找异常引导(行文, 串区, 注释起):
    引导 = None
    处 = -1
    类型 = ""
    for 词, 词类 in (("核异常", "异常"), ("except", "异常"),
                     ("核抛出", "抛出"), ("raise", "抛出")):
        位 = 行文.find(词)
        while 位 >= 0:
            if (词左界(行文, 位) and 词右界(行文, 位 + len(词))
                    and not _位置在串区(位, 串区)
                    and not (注释起 is not None and 注释起 >= 0 and 位 >= 注释起)):
                if 处 < 0 or 位 < 处:
                    引导, 处, 类型 = 词, 位, 词类
                break
            位 = 行文.find(词, 位 + 1)
    return 引导, 处, 类型


def _异常段状态(头, 认冒号):
    深度 = 0
    有顶层逗号 = False
    写过括号 = False
    冒号处 = -1
    for 序, c in enumerate(头):
        if c in "([{（［｛":
            if 深度 == 0 and not 写过括号:
                写过括号 = True
            深度 += 1
        elif c in ")]}）］｝":
            深度 = max(0, 深度 - 1)
        elif c in ",，" and 深度 == 0:
            有顶层逗号 = True
        elif 认冒号 and c in ":：" and 深度 == 0:
            冒号处 = 序
            break
    return 有顶层逗号, 写过括号, 冒号处


def _补一行异常括号(行文, 串区, 注释起):
    """给一行的 `核异常 A, B：` / `核抛出 A, B` 补上括号。"""
    引导, 处, 类型 = _找异常引导(行文, 串区, 注释起)
    if 引导 is None:
        return 行文
    起点 = 处 + len(引导)
    止 = 注释起 if (注释起 is not None and 注释起 > 起点) else len(行文)
    段 = 行文[起点:止]

    if 类型 == "抛出":
        头 = 段.rstrip()
        有顶层逗号, 写过括号, _ = _异常段状态(头, False)
        插点 = len(头)
    else:
        作为处们 = [位 for 位 in (_词界位置(段, "核作为"), _词界位置(段, "as"))
                    if 位 >= 0]
        作为处 = min(作为处们) if 作为处们 else -1
        头 = 段[:作为处] if 作为处 >= 0 else 段
        有顶层逗号, 写过括号, 冒号处 = _异常段状态(头, True)
        插点 = 作为处 if 作为处 >= 0 else 冒号处

    if 插点 < 0 or not 有顶层逗号 or 写过括号:
        return 行文

    目标 = 头[:插点]
    左空 = 目标[: len(目标) - len(目标.lstrip())]
    右空 = 目标[len(目标.rstrip()):]
    中间 = 目标.strip()
    if not 中间:
        return 行文
    return 行文[:起点] + 左空 + "(" + 中间 + ")" + 右空 + 段[插点:] + 行文[止:]


class 语法错误(SyntaxError):
    """核语言层面的语法错误（比 Python 的 SyntaxError 更早、更中文）。

    **必须继承 SyntaxError**：调用方（运行/检查/编译exe/编辑器）都用
    `except SyntaxError` 接编译错误。以前这里继承的是 Exception，
    于是 `核抛出 A, B` 这种在**转译阶段**就判出来的错误会一路穿出去，
    用户看到的是 `Traceback (most recent call last): File 核.py line …`
    —— 明明是最普通的手误，却像内核崩了。
    """

    def __init__(self, 消息, 行=None):
        self.消息 = 消息
        SyntaxError.__init__(self, 消息)
        # **行号存两处**：
        #   · `self.lineno` —— SyntaxError 的标准属性，供按行高亮的调用方用
        #   · `self.行`     —— 核语言自己的属性，`_显示核语法错误` 读它
        #     （以前只有 lineno，于是渲染时报「第 0 行」，原文和指示符
        #       也跟着出不来 —— 截图审查里看到的就是这个）
        self.行 = 行
        if 行 is not None:
            self.lineno = 行

    def __str__(self):
        # SyntaxError 设了 lineno 之后 __str__ 会在末尾追加 " (line 1)"，
        # 而消息本身第一句就是「第 1 行：…」—— 重复且像调试信息。
        return self.消息


def _找抛出引导(行文, 串区, 注释起):
    for 候选 in ("核抛出", "raise"):
        处 = 行文.find(候选)
        while 处 >= 0:
            if (词左界(行文, 处)
                    and 词右界(行文, 处 + len(候选))
                    and not _位置在串区(处, 串区)
                    and not (注释起 is not None and 注释起 >= 0
                             and 处 >= 注释起)):
                return 处, 候选
            处 = 行文.find(候选, 处 + len(候选))
    return -1, ""


def _括号内有顶层逗号(文本):
    深度 = 0
    for c in 文本:
        if c in "([{（［｛":
            深度 += 1
        elif c in ")]}）］｝":
            深度 = max(0, 深度 - 1)
        elif c in ",，" and 深度 == 0:
            return True
    return False


def _找并列抛出(行文, 串区, 注释起):
    """这一行是不是 `核抛出 A, B`（并列抛出）？是就返回 (列号, 原文段)。"""
    位, 引导 = _找抛出引导(行文, 串区, 注释起)
    if 位 < 0:
        return None
    起点 = 位 + len(引导)
    止 = 注释起 if (注释起 is not None and 注释起 > 起点) else len(行文)
    段 = 行文[起点:止].rstrip()
    if not 段:
        return None
    if _括号内有顶层逗号(段):
        return (位 + 1, 段)
    去空 = 段.strip()
    if 去空.startswith(("(", "（")) and 去空.endswith((")", "）")):
        内 = 去空[1:-1].strip()
        if "(" not in 内 and "（" not in 内 and _括号内有顶层逗号(内):
            return (位 + 1, 段)
    return None


def 查并列抛出(s):
    """扫一遍，遇到 `核抛出 A, B` 就抛 语法错误。

    在 `补异常括号` **之前**调用 —— 否则它会被补成 `(A, B)`，
    那时再查就只剩「写过括号」了，查不出来。
    """
    起始引号 = None
    for 号, 行文 in enumerate(s.split("\n"), 1):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)
        命中 = _找并列抛出(行文, 串区, 注释起)
        if 命中 is None:
            continue
        列, 段 = 命中
        raise 语法错误(
            "第 %d 行：`核抛出` / `raise` 一次只能抛一个异常，这里写了并列的\n"
            "        %s\n"
            "    Python 会把括号里那串当成**一个元组**去抛，"
            "运行时给的是\n"
            "    「TypeError: exceptions must derive from BaseException」，"
            "看不出是自己写了个逗号。\n"
            "    想抛一个就写：核抛出 值错误(\"说明\")\n"
            "    （`核异常 A, B：` 是另一回事 —— except 本来就允许多个类型，"
            "那个照写。）" % (号, 段), 号)
    return s


_括号对 = {"(": ")", "[": "]", "{": "}", "（": "）", "［": "］", "｛": "｝"}


_右括号 = set(_括号对.values())


def 查括号配对(s):
    """扫一遍，括号没闭合/不匹配就抛 语法错误（带行号）。

    跳过字符串与注释 —— 那里的括号是内容，不算。

    为什么要有这一步（A-8）：
        核说((1
        核正弦 = 2
        核说(核正弦)

    第 1 行少一个 `)`。转译器把后面几行当成续行（正常的多行括号
    就是这样），于是第 2 行的赋值没收进绑定集、第 3 行译成
    `print(sin)`。产物不好看，而且用户最后看到的是一条英文的
    `'(' was never closed`，指不出是哪一行。

    有这一步之后，报的是：
        第 1 行：`(` 没有闭合（这里开的是 `(`，一直到文件结束都没等到 `)`）
    """
    栈 = []          # [(左括号, 行号, 列号), …]
    起始引号 = None
    for 号, 行文 in enumerate(s.split("\n"), 1):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)

        def 在串里(位置, _串区=串区):
            return any(起 <= 位置 < 止 for 起, 止 in _串区)

        for 列, c in enumerate(行文):
            if 注释起 is not None and 注释起 >= 0 and 列 >= 注释起:
                break
            if 在串里(列):
                continue
            if c in _括号对:
                栈.append((c, 号, 列 + 1))
            elif c in _右括号:
                if not 栈:
                    raise 语法错误(
                        "第 %d 行第 %d 列：多了一个「%s」，前面没有与它配对的括号。"
                        % (号, 列 + 1, c), 号)
                左, 左行, 左列 = 栈.pop()
                if _括号对[左] != c:
                    raise 语法错误(
                        "第 %d 行第 %d 列：「%s」配的是「%s」，这里却写成了「%s」。\n"
                        "    对应的「%s」在第 %d 行第 %d 列。"
                        % (号, 列 + 1, 左, _括号对[左], c, 左, 左行, 左列), 号)

    if 栈:
        左, 左行, 左列 = 栈[-1]
        raise 语法错误(
            "第 %d 行第 %d 列：「%s」没有闭合 —— 这里开了括号，"
            "一直到文件结束都没等到「%s」。\n"
            "    常见原因：漏写了右括号，或者字符串里的括号被当成了代码。"
            % (左行, 左列, 左, _括号对[左]), 左行)
    return s


def 补异常括号(s):
    """逐行给并列异常补括号。

    Python 3 不再接受 `except ValueError, TypeError:`（那是 Python 2 的写法），
    核语言照字面翻译会产出非法代码：编译报 invalid syntax，
    _语法线索 又只能给出「看看是不是拼错」这种指错方向的兜底提示。
    `核抛出 A, B` 同理（P3-28）。

    同行加字符不影响行号 —— 报错行号仍然与 .xht 原文一一对应。
    已经写过括号的（`核异常 (A, B)：`）不重复补。
    """
    结果 = []
    起始引号 = None
    for 行文 in s.split("\n"):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)
        结果.append(_补一行异常括号(行文, 串区, 注释起))
    return "\n".join(结果)


def 转译(源码, 文件名="<源码>", 报告=None, 行=1, 列=1, 绑定名=None, 定义名=None,
         作用域=None, 前置=None):
    """把核语言源码转译成 Python 源码，行号保持不变。

    `绑定名` 是「全文件范围内被赋过值的名字」集合（见 扫绑定名）。
    正常入口留空，这里自己扫。
    但**递归转译**（f-string 字段 `{…}` 里的表达式）必须由调用方把
    **外层那个集合**传进来 —— 字段表达式是文件的一小片，单独扫它
    看不到外面的赋值，于是 `核正弦 = 5` 之后写 `核"{核正弦}"`
    会被译成 `f"{sin}"`，运行时报 NameError（P1-8）。
    """
    # 这里写 `"\ufeff"` 而不是直接粘一个 BOM 字符：粘进去的那个字在编辑器里
    # **完全看不见**，肉眼无法确认它还在不在，任何一次格式化/复制都可能把它吃掉。
    if 源码.startswith("\ufeff"):
        源码 = 源码[1:]
    # 行尾统一成 \n。Python 自己三种行尾都认，但转译过程中 补异常括号
    # 是**按 "\n" 切行再拼回去**的 —— CRLF 的 "\r" 会留在每一行末尾，
    # 转译产物于是混着 CRLF，`核 转译` 输出与 diff 都多出无意义的行尾噪声。
    # 统一之后产物恒为 LF；转换不改变行数（\r\n 算一个换行），
    # 报错行号仍与原文一一对应。
    if "\r" in 源码:
        源码 = 源码.replace("\r\n", "\n").replace("\r", "\n")
    规范 = 规范化源码(源码)
    # **`核抛出 A, B` 先拒绝掉**（必须在 补异常括号 之前 ——
    # 补完括号就变成 `核抛出 (A, B)`，那时查不出来）。
    #
    # 为什么拒绝而不是「只抛第一个」：只抛第一个 = 静默丢掉用户写的
    # 异常类型，等哪天真该抛第二个时行为会莫名其妙。
    # 报错能一次说清楚，用户改一个字就好了。
    查并列抛出(规范)
    # **括号配对**（A-8）：不闭合的括号会让后面几行被当成续行 ——
    # 转译产物不好看，用户最后只能看到一条英文的
    # `'(' was never closed`，指不出是哪一行。
    查括号配对(规范)
    # 并列异常补括号：`核异常 A, B：` -> `核异常 (A, B)：`。
    # Python 3 不接受无括号写法，照字面翻译会得到非法代码（见 补异常括号）。
    # **`核异常` 是 except，本来就允许多个类型，补括号是对的，不动。**
    规范 = 补异常括号(规范)
    # 绑定名要先全文件扫一遍：翻译标识符 逐字符走，只看得到「这一刻」，
    # 看不到同一个名字在别处是不是被赋过值（见 扫绑定名 的说明）。
    名字行号 = None
    if 绑定名 is None:
        # **一次扫描，两样东西** —— 全文件绑定集 + 每个名字在哪些行被绑定。
        # 作用域分析要用后者归类；自己再扫一遍在病态输入下代价翻倍。
        绑定名, 名字行号 = 扫绑定名(规范, 记行号=True)
    if 定义名 is None:
        定义名 = 扫定义名(规范)
    return 转译器(文件名, 报告, 行, 列, 绑定名, 定义名, 作用域,
                 前置, 名字行号).转译(规范)

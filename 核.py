#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核语言（第一版）

把 .xht 源文件转译成 Python 3 源码后执行，只用标准库。

设计要点
--------
1. 转译保证行号不变，运行时报错的行号与 .xht 源文件一致。
2. 中英文符号视同：代码区的全角标点自动归一，字符串与注释内容保持原样。
3. 源码里出现、但对照表没有定义的英文写法，原样交给 Python 执行，
   同时记入 未定义.txt（跨运行累积去重），方便后续扩展语言。

用法见 `核 帮助`。
"""

import codeop
import os
import re
import sys
import threading
import time
import traceback
import unicodedata

#: 当前版本号。每次发布递增，并把整套源码归档到 版本/ 目录（见 版本记录.md）。
版本 = "0.2.9"
程序名 = "核语言"

扩展名 = ".xht"

# ---------------------------------------------------------------------------
# 一、对照表
# ---------------------------------------------------------------------------

#: 语句关键字。标「补」的是规则表之外、为了让第一版可写而补齐的。
关键词表 = {
    # —— 规则表原有 ——
    "核若": "if",
    "又核若": "elif",
    "核否则": "else",
    "核用": "for",
    "遍历": "in",
    "核循环若": "while",
    "核定义": "def",
    "核返回": "return",
    "核删": "del",
    "核否": "not",
    "核和": "and",
    "核或": "or",
    "核对": "True",
    "核错": "False",
    # —— 补 ——
    "核空": "None",
    "核断开": "break",
    "核跳过": "continue",
    "核略过": "pass",
    "核是": "is",
    "核在": "in",
    "核导入": "import",
    "核从": "from",
    "核作为": "as",
    "核类": "class",
    "核试": "try",
    "核异常": "except",
    "核最终": "finally",
    "核抛出": "raise",
    "核断言": "assert",
    "核全局": "global",
    "核非局部": "nonlocal",
    "核带": "with",
    "核产出": "yield",
    "核匿名": "lambda",
    "核异步": "async",
    "核等待": "await",
}

#: 内置函数。
函数表 = {
    # —— 规则表原有 ——
    "说核": "input",
    "核说": "print",
    "核整数": "int",
    "核实数": "float",
    "核字符": "str",
    "核列表": "list",
    "核字典": "dict",
    "核集合": "set",
    "核长度": "len",
    "核最小": "min",
    "核最大": "max",
    "核排好": "sorted",
    "核绝对值": "abs",
    "核数列": "range",
    "核取舍": "round",
    # —— 用户已定名 ——
    "核布尔": "bool",
    "核帮助": "help",
    "核求和": "sum",
    # —— 第二批（按命名规律补） ——
    "核全": "all",
    "核有": "any",
    "核二进": "bin",
    "核可调": "callable",
    "核字符号": "chr",
    "核复数": "complex",
    "核删属": "delattr",
    "核列属": "dir",
    "核除余": "divmod",
    "核编号": "enumerate",
    "核求值": "eval",
    "核格化": "format",
    "核执行": "exec",
    "核筛选": "filter",
    "核冻结集": "frozenset",
    "核取属": "getattr",
    "核全局表": "globals",
    "核有属": "hasattr",
    "核哈希": "hash",
    "核十六": "hex",
    "核编号值": "id",
    "核是类": "isinstance",
    "核是子类": "issubclass",
    "核迭代": "iter",
    "核局部表": "locals",
    "核映射": "map",
    "核下一个": "next",
    "核对象": "object",
    "核八进": "oct",
    "核打开": "open",
    "核码位": "ord",
    "核乘方": "pow",
    "核表示": "repr",
    "核反排": "reversed",
    "核设属": "setattr",
    "核切片": "slice",
    "核父类": "super",
    "核元组": "tuple",
    "核类型": "type",
    "核变量表": "vars",
    "核拉链": "zip",
    # —— 第三批（0.2.6 补齐剩余待定义项）——
    # 这 8 个是「英文内置里最后没有中文名的」：此前一直挂在 对照表.md
    # 第八节的「待定义」清单上。命名取向是**贴近 Python 原文**而不是
    # 造新词 —— 它们本来就不是日常高频词，硬造中文反而更难记。
    # 大小写敏感的缩写一律照抄原文写法（ASCII），不译成「阿斯科」。
    "核ASCII": "ascii",
    "核字节数组": "bytearray",
    "核字节串": "bytes",
    "核类方法": "classmethod",
    "核编译": "compile",
    "核内存视图": "memoryview",
    "核属性": "property",
    "核静态方法": "staticmethod",
}

#: 方法名，只在 `.` 之后生效。
方法表 = {
    # —— 规则表原有 ——
    "木亥": "split",
    "核排序": "sort",
    "核加入": "append",
    "核找": "find",
    "核数": "count",
    "核换": "replace",
    # —— 补 ——
    "核去除": "strip",
    "核去左": "lstrip",
    "核去右": "rstrip",
    "核取": "get",
    "核键": "keys",
    "核值": "values",
    "核项": "items",
    "核弹出": "pop",
    "核上": "upper",
    "核下": "lower",
    "核插入": "insert",
    "核倒序": "reverse",
    "核扩展": "extend",
    "核开头": "startswith",
    "核结尾": "endswith",
    "核连接": "join",
    "核复制": "copy",
    "核更新": "update",
    "核格式": "format",
    "核转列表": "splitlines",
    # —— 第二批（按命名规律补） ——
    "核添加": "add",
    "核首大写": "capitalize",
    "核居中": "center",
    "核清空": "clear",
    "核关闭": "close",
    "核差集": "difference",
    "核差集更新": "difference_update",
    "核舍弃": "discard",
    "核展制表": "expandtabs",
    "核即刷": "flush",
    "核建字典": "fromkeys",
    "核位序": "index",
    "核交集": "intersection",
    "核交集更新": "intersection_update",
    "核是字数值": "isalnum",
    "核是字母": "isalpha",
    "核是十进制串": "isdecimal",
    "核是数字": "isdigit",
    "核不相交": "isdisjoint",
    "核是标识符": "isidentifier",
    "核是小写": "islower",
    "核是数值": "isnumeric",
    "核可打印": "isprintable",
    "核是空白": "isspace",
    "核是子集": "issubset",
    "核是超集": "issuperset",
    "核是标题式": "istitle",
    "核是大写": "isupper",
    "核左齐": "ljust",
    "核三分": "partition",
    "核弹项": "popitem",
    "核读取": "read",
    "核读行": "readline",
    "核读多行": "readlines",
    "核移除": "remove",
    "核右找": "rfind",
    "核右位序": "rindex",
    "核右齐": "rjust",
    "核右三分": "rpartition",
    "核右木亥": "rsplit",
    "核定位": "seek",
    "核取默认": "setdefault",
    "核换大小": "swapcase",
    "核对称差": "symmetric_difference",
    "核对称差更新": "symmetric_difference_update",
    "核位置": "tell",
    "核标题式": "title",
    "核翻译": "translate",
    "核并集": "union",
    "核写入": "write",
    "核写多行": "writelines",
    "核补零": "zfill",
    # —— 第三批（0.2.6 补齐剩余待定义项）——
    "核折小写": "casefold",
    "核是ASCII": "isascii",
}

#: 关键字参数名，只在 `名字=` 位置生效。
参数表 = {
    "核尾": "end",
    "核隔": "sep",
    "核文件": "file",
    "核键序": "key",
    # 与方法表里的 flush(核即刷)/reverse(核倒序) 是不同位置上的同名参数：
    # 参数只在 `名字=` 处生效，方法只在 `.` 之后生效，互不干扰。
    "核刷新": "flush",
    "核反序": "reverse",
}

#: 常见英文关键字参数；出现在 `名字=` 位置且没定义时也要记一笔。
英文参数 = {"end", "sep", "file", "flush", "key", "reverse"}

#: 字符串前缀：核"..." 等价于 f"..."
字符串前缀 = "核"

# —— 英文侧清单：用于「中英都认」和识别未定义写法 ——

英文关键词 = set("""
False None True and as assert async await break class continue def del elif else
except finally for from global if import in is lambda nonlocal not or pass raise
return try while with yield
""".split())

英文内置 = set("""
abs aiter all anext any ascii bin bool breakpoint bytearray bytes callable chr
classmethod compile complex delattr dict dir divmod enumerate eval exec filter
float format frozenset getattr globals hasattr hash help hex id input int
isinstance issubclass iter len list locals map max memoryview min next object oct
open ord pow print property range repr reversed round set setattr slice sorted
staticmethod str sum super tuple type vars zip __import__
""".split())

英文方法 = set("""
append clear copy count extend index insert pop remove reverse sort
capitalize casefold center endswith expandtabs find format format_map isalnum
isalpha isascii isdecimal isdigit isidentifier islower isnumeric isprintable
isspace istitle isupper join ljust lower lstrip partition replace rfind rindex
rjust rpartition rsplit rstrip split splitlines startswith strip swapcase title
translate upper zfill
add difference difference_update discard intersection intersection_update
isdisjoint issubset issuperset symmetric_difference symmetric_difference_update
union update
get items keys values setdefault popitem fromkeys
read readline readlines write writelines close seek tell flush
""".split())

已定义英文函数 = set(函数表.values()) | set(关键词表.values())
已定义英文方法 = set(方法表.values())
已定义英文参数 = set(参数表.values())

#: 异常类型名。写 `核异常 除零错误：` 时转成 `except ZeroDivisionError:`。
#: 这些名字只在 `核异常` / `核抛出` 之后生效，别处仍按普通标识符处理。
异常表 = {
    "错误": "Exception",
    "常见错误": "Exception",
    "除零错误": "ZeroDivisionError",
    "零除错误": "ZeroDivisionError",
    "类型错误": "TypeError",
    "值错误": "ValueError",
    "下标错误": "IndexError",
    "越界错误": "IndexError",
    "键错误": "KeyError",
    "名字错误": "NameError",
    "属性错误": "AttributeError",
    "断言错误": "AssertionError",
    "断词错误": "StopIteration",
    "迭代结束": "StopIteration",
    "文件找不到": "FileNotFoundError",
    "文件错误": "FileNotFoundError",
    "系统错误": "OSError",
    "缩进错误": "IndentationError",
    "制表符错误": "TabError",
    "递归太深": "RecursionError",
    "模块找不到": "ModuleNotFoundError",
    "语法错误": "SyntaxError",
    "未绑定错误": "UnboundLocalError",
    # —— 补齐常用异常的中文名 ——
    # 这几个是最常撞见的（跑崩了、权限不够、文件已存在、目录当文件用），
    # 但以前表里没有翻译，用户写 `核异常 RuntimeError：` 时翻译器
    # 认不出这是异常类型，直接把它当普通标识符 → 变成 NameError，
    # 报错信息完全指错方向。核对过：写中文名和写英文原名结果一致。
    "判错": "RuntimeError",
    "溢出错误": "OverflowError",
    "解码错误": "UnicodeDecodeError",
    "编码错误": "UnicodeEncodeError",
    "权限错误": "PermissionError",
    "已存在错误": "FileExistsError",
    "是目录错误": "IsADirectoryError",
    "不是目录错误": "NotADirectoryError",
    "连接错误": "ConnectionError",
    "超时错误": "TimeoutError",
    "内存错误": "MemoryError",
    "执行中断": "KeyboardInterrupt",
}

#: 常见异常的中文提示。
异常说明 = {
    "Exception": "所有异常的总类；写 `核异常 错误：` 能兜住任何异常",
    "NameError": "用到了没定义的变量或函数，检查名字是否写错",
    "UnboundLocalError": "变量在赋值前就被使用了",
    "ZeroDivisionError": "除数不能为 0",
    "TypeError": "类型不匹配，检查参与运算的值",
    "ValueError": "类型对，但内容不合法",
    "IndexError": "下标超出范围",
    "KeyError": "字典里没有这个键",
    "AttributeError": "对象没有这个属性或方法",
    "FileNotFoundError": "找不到文件",
    "RecursionError": "递归太深",
    "ModuleNotFoundError": "找不到模块。.xht 模块要和主脚本放在同一目录；Python 库第一版不引入",
    "IndentationError": "缩进不对，检查每行开头的空格",
    "TabError": "缩进里混用了空格和制表符",
    "SyntaxError": "语法不对",
    "StopIteration": "迭代已经结束",
    "AssertionError": "断言失败",
    "OSError": "文件或系统调用出错",
    # —— 补齐说明（与上面的新中文名一一对应）——
    "RuntimeError": "程序运行到不该到的地方，看报错行号的上下文",
    "OverflowError": "数值太大，超出了这个类型能表示的范围",
    "UnicodeDecodeError": "读进来的字节不是 UTF-8 文本，文件编码不对",
    "UnicodeEncodeError": "要写的字符在目标编码里不存在",
    "PermissionError": "没有权限操作这个文件或目录（只读、被占用、或在受保护目录）",
    "FileExistsError": "目标已经存在，换一个名字或先删掉",
    "IsADirectoryError": "这里要的是文件，给的是个目录",
    "NotADirectoryError": "这里要的是目录，给的是个文件",
    "ConnectionError": "网络连不上，检查地址、防火墙和网络状态",
    "TimeoutError": "操作超时，对方没有在限定时间内响应",
    "MemoryError": "内存不够了，数据量太大",
    "KeyboardInterrupt": "被手动中断（按了停止或 Ctrl+C）",
}

#: —— 标准库：模块名 ——
#:
#: 写 `核导入 核数学库` 会变成 `import math`；`核从 核随机库 核导入 …`
#: 会变成 `from random import …`。省掉「核」的简写也认。
#:
#: 值可以是带点的子模块（`os.path`）—— `import os.path` 是合法语句，
#: `os.path.join` 也是合法引用。但**中文名必须是合法标识符**：
#: 不能含空格或 ASCII 以外的标点，否则转译器的扫描器根本切不出这个名字。
#: 所以是「核JSON库」而不是「核 JSON 库」。
模块表 = {
    "核数学库": "math",
    "核随机库": "random",
    "核时间库": "time",
    "核路径库": "os.path",
    "核系统库": "os",
    "核命令行库": "sys",
    "核JSON库": "json",
    "核网络库": "urllib.request",
    "数学库": "math",
    "随机库": "random",
    "时间库": "time",
    "路径库": "os.path",
    "系统库": "os",
    "命令行库": "sys",
    "JSON库": "json",
    "网络库": "urllib.request",
}

#: 模块表里的英文名（math / os …），判断「点号左边是不是模块」时用。
_模块英文名 = frozenset(模块表.values())
#: `核导入 X 核作为 Y` / `import X as Y`，取模块名与别名两段。
_导入别名 = re.compile(
    r"(?:核导入|import)\s+([^\s.,()]+)(?:\s+(?:核作为|as)\s+([^\s.,()]+))?"
)

#: —— 标准库：成员名（函数与常数）——
#:
#: 这些名字有两个位置可用：
#:   1. `核从 核数学库 核导入 核正弦` → `from math import sin`
#:   2. `核数学库.核正弦(x)`          → `math.sin(x)`
#: 两处都只需换成裸名，模块那一段已经由 模块表 换掉了。
#:
#: 命名沿用核语言既有规律（「核」+ 中文，如 核说 / 核整数）。
#: 英文原名照旧可用：直接写 `sin(x)` 或 `math.sin(x)` 也能跑，
#: 它们被原样交给 Python，只是不会记进对照表。
库成员表 = {
    # ===================== 核数学库 =====================
    # —— 常数 ——
    "核圆周率": "pi",
    "核自然常数": "e",
    "核周率": "tau",
    "核无穷": "inf",
    "核非数": "nan",
    # —— 三角函数 ——
    "核正弦": "sin",
    "核余弦": "cos",
    "核正切": "tan",
    "核反正弦": "asin",
    "核反余弦": "acos",
    "核反正切": "atan",
    "核反正切2": "atan2",
    "核斜边": "hypot",
    # —— 指数与对数 ——
    "核指数": "exp",
    "核指数减一": "expm1",
    "核对数": "log",
    "核对数加一": "log1p",
    "核常用对数": "log10",
    "核二底对数": "log2",
    # —— 幂与根 ——
    "核平方根": "sqrt",
    "核立方根": "cbrt",
    # —— 取整与截断 ——
    "核进一取整": "ceil",
    "核舍尾取整": "floor",
    "核浮绝对值": "fabs",
    "核截断取整": "trunc",
    # —— 求和与连乘 ——
    "核精确和": "fsum",
    "核连乘": "prod",
    # —— 角度与弧度 ——
    "核转角度": "degrees",
    "核转弧度": "radians",
    # —— 数论 ——
    "核最大公约": "gcd",
    "核最小公倍": "lcm",
    "核阶乘": "factorial",
    "核组合数": "comb",
    "核排列数": "perm",
    # —— 判断与工具 ——
    "核近似相等": "isclose",
    "核是非数": "isnan",
    "核是无穷": "isinf",
    "核带符号": "copysign",
    "核拆整数小数": "modf",
    "核浮取余": "fmod",
    "核余数": "remainder",
    "核误差函数": "erf",
    "核补误差函数": "erfc",
    "核伽马函数": "gamma",
    "核对数伽马": "lgamma",
    # ===================== 核随机库 =====================
    # —— 基本随机 ——
    "核随机数": "random",
    "核随机整数": "randint",
    "核随机范围": "randrange",
    "核随机比特": "getrandbits",
    # —— 从序列里取 ——
    "核随机选一": "choice",
    "核随机选多": "choices",
    "核随机采样": "sample",
    "核随机打乱": "shuffle",
    # —— 连续分布 ——
    "核均匀随机": "uniform",
    "核高斯随机": "gauss",
    "核正态随机": "normalvariate",
    "核三角随机": "triangular",
    "核指数随机": "expovariate",
    "核伽马随机": "gammavariate",
    "核贝塔随机": "betavariate",
    "核对数正态": "lognormvariate",
    "核帕累托随机": "paretovariate",
    "核威布尔随机": "weibullvariate",
    "核冯米塞斯随机": "vonmisesvariate",
    # —— 随机状态 ——
    "核随机种子": "seed",
    "核取随机态": "getstate",
    "核设随机态": "setstate",
    # ===================== 核时间库 =====================
    # —— 时间与日期 ——
    "核当前秒": "time",
    "核纳秒": "time_ns",
    "核格式化时间": "strftime",
    "核解析时间": "strptime",
    "核本地时间": "localtime",
    "核时间文本": "ctime",
    # —— 休眠与延迟 ——
    "核睡眠": "sleep",
    # ===================== 核路径库（os.path）=====================
    # —— 路径拼接与检查 ——
    "核拼接路径": "join",
    "核绝对路径": "abspath",
    "核路径存在": "exists",
    "核是文件": "isfile",
    "核是目录": "isdir",
    "核目录名": "dirname",
    "核文件名": "basename",
    "核扩展名": "splitext",
    # ===================== 核系统库（os / sys）=====================
    "核工作目录": "getcwd",
    "核列表目录": "listdir",
    "核建目录": "makedirs",
    "核删文件": "remove",
    "核改文件名": "rename",
    # ===================== 核命令行库（sys）=====================
    "核取参数": "argv",
    "核Python版": "version_info",
    # ===================== 核JSON库 =====================
    # —— 序列化 / 反序列化 ——
    "核序列化": "dumps",
    "核反序列化": "loads",
    "核读JSON": "load",
    "核写JSON": "dump",
    # ===================== 核网络库（弱）=====================
    # —— 只读拉取 URL ——
    "核拉取URL": "urlopen",
}

#: 英文成员名 -> (模块中文名, 成员中文名)。
#:
#: 只给报错提示用：用户漏写 `核导入` 时，NameError 里冒出来的是英文名
#: （sin），要能反查到「它属于核数学库、中文名是核正弦」，才能告诉
#: 用户该补哪一句导入。
#:
#: 归属靠 hasattr 现问标准库，**不手写第二份映射** —— 以后往 库成员表
#: 里加成员，这里自动跟上，不会出现两张表对不上的情况。
def _建库成员反查():
    import importlib

    模块实例 = {}
    for 模块英 in 模块表.values():
        if 模块英 in 模块实例:
            continue
        # 任何一个标准库模块在当前环境里缺失（精简版 Python、被裁剪的
        # PyInstaller 包、某些平台的 ssl 缺失）都不该让整个内核**导入失败** ——
        # 那等于「少一个提示」把整个语言废掉。缺了就跳过，反查表少几条而已。
        try:
            模块实例[模块英] = importlib.import_module(模块英)
        except Exception:  # noqa: BLE001 - 导入失败只影响提示，不影响功能
            模块实例[模块英] = None
    归属 = {}
    for 模块中, 模块英 in 模块表.items():
        # 只认带「核」的全称，省写（数学库 / 随机库）不重复记一遍
        if not 模块中.startswith("核"):
            continue
        模块 = 模块实例.get(模块英)
        if 模块 is None:
            continue
        for 成员中, 成员英 in 库成员表.items():
            if hasattr(模块, 成员英):
                归属.setdefault(成员英, (模块中, 成员中))
    return 归属


库成员反查 = _建库成员反查()

#: 名字 -> 模块的规范中文名。两个方向都认：
#:
#:     math            -> 核数学库      （用户写 `核说(math.pi)` 时）
#:     核数学库 / 数学库 -> 核数学库      （用户写 `甲 = 核数学库` 时）
#:
#: 为什么中文名也要认：0.2.1 起，被绑过的名字不再译成英文，所以
#: `甲 = 核数学库` 报出来的是 `NameError: name '核数学库' is not defined` ——
#: 反查表只认英文名的话，这条就漏成泛泛提示了。
#: 同样由 模块表 推导，不手写第二份。
模块名反查 = {}
for _中, _英 in 模块表.items():
    全称 = _中 if _中.startswith("核") else "核" + _中
    模块名反查.setdefault(_英, 全称)
    模块名反查[_中] = 全称
del _中, _英


# ---------------------------------------------------------------------------
# 二、基础工具
# ---------------------------------------------------------------------------


#: NFKC 不会改写的中文引号，额外映射成普通引号（只在代码区生效）。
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


#: NFKC 不会改写的中文方头括号，单独映射成方括号（只在代码区生效）。
#: 为什么是 `[ ]` 而不是 `( )`：中文输入法在中文标点状态下，按 `[` `]` 键
#: 出来的就是【】—— 想写方括号的人手里拿到的正是这两个字；而圆括号按
#: Shift+9 / Shift+0 出来的是（），NFKC 本来就归一，用不着另开别名。
#: 两套别名互不重叠，不会出现「想写括号却变成下标」的错位。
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


#: 紧跟在名字后面、说明「这个名字处在表达式里」的字符。
#:
#: 用来区分 `核核甲` 是变量还是注释文字。判据是**名字后面接什么**，
#: 而不是「后面是不是等于号」：赋值只是表达式的一种。
#:
#:   =  +=  -=  赋值          核核甲 = 1 / 核核甲 += 1
#:   ) ] }      实参/下标/字典值  核说(核核甲) / 表[核核甲] / {"k": 核核甲}
#:   ,          并列           核说(核核甲, 1)
#:   :          字典键 / 切片     {核核甲: 1} / 表[核核甲:2]
#:   . [ (      属性 / 下标 / 调用 核核甲.属性 / 核核甲[0] / 核核甲(1)
#:   + - * / …  二元运算        核说(核核甲 + 1)
_表达式续接 = set("=+-*/%<>!&|^~,)]}[:.([")


def 是核核注释(s, i):
    """`核核` 在这里是注释开头，还是 `核核某某` 这样一个名字的开头？

    `核核` 是核语言的注释符，作用同 Python 的 `#`：后面不需要空格，
    所以 `核核这是一条注释` 必须是注释。

    难点在于中文标识符：`核核甲` 既可能是「注释：甲」，也可能是一个
    叫 `核核甲` 的变量。只看「核核后面有没有空格」区分不了，
    只看「后面是不是 = 或 .」又会漏掉绝大部分用法（P1-1）：
    以前 `核说(核核甲)`、`核核甲 += 1`、`{核核甲: 1}` 全被当成注释，
    译成 `print(#甲)` 这种非法代码。

    现在的判据是**词法位置**：把 `核核` 后面那串连续标识符字符整个读完
    （中文没有词边界，一串汉字必然是一个整体），再看它后面接什么。

    * 读到行尾 / 全角标点 / 其他非表达式字符 → 这是注释文字；
    * 读到 ASCII 表达式续接符（`=` `+` `)` `,` `:` …）或中文运算符
      （`核在` `核和` …）→ 这个整体是名字，处在表达式里，不是注释。

    这个判据只看词法，不依赖其它行的上下文，所以 规范化源码 与 扫描行
    （高亮/折叠用它）能得出完全一致的结论。
    """
    if not 词左界(s, i):
        return False
    n = len(s)
    j = i + 2
    if j >= n:
        return True
    if not 是标识符字符(s[j]):
        # `核核 说明`、`核核(备注)`、行尾光秃秃一个 `核核`
        return True
    k = j
    while k < n and 是标识符字符(s[k]):
        k += 1
    t = k
    while t < n and s[t] in " \t\u3000":
        t += 1
    if t < n and s[t] in _表达式续接:
        # 名字后面接表达式续接符 —— 它是变量/函数名，不是注释
        return False
    # —— 看**前面**是什么（P1-1 补） ——
    #
    # 中文注释里出现「核是 / 核在 / 核和」这些词是很自然的：
    #     甲 = 1 核核这里 核是 计数器
    # 只看「名字后面跟了个中文关键词」会把它判成表达式，产物落成
    # `甲 = 1 核核这里 is 计数器` —— 一行合法代码被改成语法错误。
    #
    # Python 里两个表达式之间不能只隔空格，所以「前面已经是一段写完的
    # 代码」时，后面跟的只可能是注释。反过来，前面是**引导词**
    # （核返回 / 核若 / 核用 …）或**运算符/开括号**时，这里必然是表达式：
    #     核返回 核核甲      核若 甲 核和 核核乙:      核说(甲, 核核乙)
    行首 = s.rfind("\n", 0, i) + 1
    前文 = s[行首:i].rstrip(" \t\u3000")
    if 前文:
        if 前文[-1] in "([{,=+-*/%<>!&|^~":
            return False
        尾 = len(前文)
        头 = 尾
        while 头 > 0 and 是标识符字符(前文[头 - 1]):
            头 -= 1
        if 头 < 尾 and 前文[头:尾] in 关键词表:
            return False
        # 前面是一段写完的代码 → 这里只能是行尾注释
        return True
    # 中文运算符（核在 / 核和 / 核是 …）同样说明前面那个名字在表达式里。
    # 这一条是为了 `核核甲 核在 (1, 2)` 这类全中文表达式 —— 中间没有
    # 任何 ASCII 符号可以依靠。只在**行首**（前面没有别的代码）时才认，
    # 否则行尾注释里的中文词会把它带偏。
    #
    # 而且还要看关键词**后面**跟的是什么：
    #     核核甲 核在 (1, 2)      → 后面是 ASCII 的 ( ，是表达式
    #     核核这里 核是 计数器     → 后面是中文词，这是一句注释
    # 「核核这里 核是 计数器」是很自然的中文说明，而单独一行
    # `核核甲 核是 计数器` 作为表达式语句毫无意义 —— 判成注释才对。
    for 词 in 关键词表:
        if s.startswith(词, t):
            u = t + len(词)
            while u < n and s[u] in " \t\u3000":
                u += 1
            if u < n and s[u] in "([{\"'-+0123456789":
                return False
            return True
    return True


def 规范化源码(s):
    """代码区全角→半角；字符串内容与注释内容保持原样。"""
    结果 = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\n":
            结果.append(c)
            i += 1
            continue
        if c == "#":
            j = s.find("\n", i)
            j = n if j < 0 else j
            结果.append(s[i:j])
            i = j
            continue
        if s.startswith("核核", i) and 是核核注释(s, i):
            j = s.find("\n", i)
            j = n if j < 0 else j
            结果.append(s[i:j])
            i = j
            continue

        nc = 规范化单字(c)
        if nc in ("'", '"'):
            引号 = nc
            if i + 2 < n and 规范化单字(s[i + 1]) == nc and 规范化单字(s[i + 2]) == nc:
                引号 = nc * 3
            # 关键：收尾只看「原字符」是否与起始引号相同，或者是否属于
            # 与之对应的那一对中文别名。
            # 之前用 规范化单字(s[k]) 判断，而 NFKC/别名会把 「」『』 都归一成
            # 普通的 "，于是字符串内容里的「」被当成结束符，内容被悄悄改写
            # —— 与「字符串内容保持原样」的承诺相违。
            #
            # 左右引号要**各自配对**：「 只由 」收尾，『 只由 』收尾。
            # 以前是「」『』“” 六个字符共用一个收尾集，于是
            #   核说（“成绩里没有「数学」这一项”）
            # 里的 」 会被当成外层 “ 的收尾符，字符串从中间断开，
            # 产物落成 print("成绩里没有「数学"这一项"） —— 编译不过，
            # 而且报错完全指不到真正的原因。中文里在引号中再嵌一层「」
            # 是很常见的写法，不能这样牺牲。
            # 反过来，只写了右引号当开头（“ 用 ” 收尾、」用 」收尾）的情形
            # 仍然放宽，因为那多半是「只打了一边」的手误，能容就容。
            收尾集 = 引号收尾.get(c, {c})
            k = i + len(引号)
            内容起 = k
            # 这个字符串是不是 f-string（前缀里有 f，或者中文的 核"…"）。
            # 是的话，{…} 字段要整段原样跳过 —— 字段里可以再放字符串，
            # 而字符串里可以出现 ” ’ 」 之类看起来像收尾符的字符。
            # 不跳的话外层的收尾判断会在字段内部那个引号上提前结束，
            # 把字段后半段当普通代码去归一化：实测
            # 核说（核“外层{核“内层”}结束”） 里的内层引号就是这样被
            # 折成 ASCII 半角，产物落成 f"外层{核"内层"}结束"，编译不过。
            # 跳过之后，字段内容由 处理f内容 → 转译(表达式) 再单独处理一次，
            # 该归一化的照样归一化。
            是f串 = _是f串前缀(s, i)
            k = 内容起
            行末 = s.find("\n", 内容起)
            if 行末 < 0:
                行末 = n
            # 单字符引号**只在本行内**找收尾（跨行只有三引号合法）。
            #
            # 判定分两步，与 _找引号结束 完全同一套口径：
            #   A = 合法收尾（”/』/」…）的位置
            #   B = 「同款左引号后面紧跟分隔符」的位置（手误只打了左边两次）
            # 取更早的那个。只判「找不到合法收尾才用退路」是不够的 ——
            # `核说（“甲“） + 核说（“乙”）` 里行尾那个 ” 属于第二个字符串，
            # 会被误认为「找到了」，于是第一个手误串把中间整段代码吞进内容，
            # 产物 print("甲“） + 核说（“乙") 能编译但语义全变。
            找到收尾 = False
            上限 = 行末 if len(引号) == 1 else n
            while k < 上限:
                # 中文引号折叠之后，反斜杠只在产物里才有转义意义；扫描阶段
                # 若也把反斜杠当转义符，`「目录 D:\」` 这种结尾反斜杠会把
                # 收尾引号一起吃掉，报「字符串未闭合」。所以中文引号里
                # 反斜杠按普通字符处理。
                if s[k] == "\\" and c not in 引号别名:
                    k += 2
                    continue
                if 是f串 and s[k] == "{":
                    if s.startswith("{{", k):
                        k += 2
                        continue
                    字段止 = _找字段结束(s, k)
                    if 字段止 >= 0:
                        k = 字段止 + 1
                        continue
                if len(引号) == 1:
                    if _是收尾符(s, k, 收尾集, c):
                        找到收尾 = True
                        break
                elif (
                    k + 2 < n
                    and s[k] == 引号[0]
                    and s[k + 1] == 引号[0]
                    and s[k + 2] == 引号[0]
                ):
                    找到收尾 = True
                    break
                k += 1
            if len(引号) == 1 and 引号自收退路.get(c) is not None:
                B = _自收位置(s, 内容起, c, 行末)
                if B >= 0 and (not 找到收尾 or B < k):
                    k = B
                    找到收尾 = True
            内容 = s[内容起:k]
            # 中文引号折成 ASCII 时的收尾处理（2026-11-26 修）：
            #
            # ① 普通串：内容里同款 ASCII 引号必须转义，否则产物不合法
            #    （核说（「他说"你好"」） → print("他说"你好"")）；
            #    同时字段 {…} 整段跳过、结尾反斜杠补一个。
            # ② raw 串：**不能转义**（raw 里反斜杠是字面字符），只能换
            #    定界符；内容里两种引号都占着时退回三引号。
            #    r「他说"你好"」以前译成 r"他说"你好"" —— 直接编译失败。
            折引号 = 引号 != c and len(引号) == 1
            是raw = _是raw前缀(s, i)
            出引号 = 引号
            if 折引号:
                if 是raw:
                    出引号 = _选raw引号(内容)
                else:
                    内容 = _转义折引号内容(内容, 引号, 是f串)
            结果.append(出引号)
            结果.append(内容)
            # **只有真的找到收尾才补收尾引号**。
            #
            # 以前的条件只有 `k < n`，而没找到收尾时 k 停在“本行行末”
            # （单引号串只在本行内找），行末之后当然还有字符（下一行）——
            # 于是条件成立，替用户补了一个收尾引号，还把 k 推过换行符。
            # 后果是两行被拼成一行：
            #   甲 = "abc
            #   乙 = 1
            # 译成 `甲 = "abc"乙 = 1` —— 行号全错，报错指不回原来那一行；
            # 下一行以 + 开头时更糟：`甲 = "abc` / `+ "def"` 会拼成
            # `甲 = "abc"+ "def"`，变成合法但语义不同的字符串拼接。
            #
            # 说明.md 承诺过「没闭合的字符串照原样交给 Python 报错，
            # 转译器不替用户补收尾引号」。以前只在**文件末尾**成立，
            # 因为那时 k 正好等于 n、不进这个分支；中间行就漏了。
            # 现在未闭合时原样保留、不吞换行，让 Python 报
            # unterminated string literal，行号指向原始行。
            if 找到收尾 and k < n:
                结果.append(出引号)
                k += len(引号)
            i = k
            continue

        结果.append(nc)
        i += 1
    return "".join(结果)


# ---------------------------------------------------------------------------
# 三、未定义清单
# ---------------------------------------------------------------------------

未定义文件名 = "未定义.txt"

报告头 = [
    "# 核语言 未定义清单",
    "# 说明：下面这些写法出现在源码里，但核语言对照表还没有定义，",
    "#       已按原样交给 Python 执行。把它们补进对照表，就能用中文写。",
    "# 格式：写法 <TAB> 类别 <TAB> 出现次数 <TAB> 首次位置 <TAB> 最近位置",
]

类别序 = {"关键字": 0, "内置函数": 1, "方法": 2, "参数名": 3}


class 未定义报告:
    """跨运行累积的未定义写法记录。"""

    def __init__(self, 路径):
        self.路径 = 路径
        self.条目 = {}
        self._已见签名 = None
        self.读取()

    def 读取(self):
        if not self.路径 or not os.path.exists(self.路径):
            return
        try:
            # 这份清单是**给用户手工编辑**的。记事本在中文 Windows 上
            # 另存为「ANSI」时就是 GBK；以前写死 encoding="utf-8"，
            # 一读就抛 UnicodeDecodeError（外面只 catch OSError），
            # 用户按 F9/运行都会崩在打开清单这一步。
            # 走内核自己的 读源码：UTF-8-sig → UTF-8 → GBK → gb18030
            # 与打开 .xht 是同一套探测口径。
            文本 = 读源码(self.路径)
        except (OSError, UnicodeDecodeError):
            return
        行集 = 文本.splitlines()
        for 行 in 行集:
            行 = 行.rstrip("\r\n")
            if not 行 or 行.startswith("#"):
                continue
            部分 = 行.split("\t")
            if len(部分) < 5:
                continue
            写法, 类别, 次数, 首次, 最近 = 部分[:5]
            try:
                次数 = int(次数)
            except ValueError:
                次数 = 1
            self.条目[(写法, 类别)] = {"次数": 次数, "首次": 首次, "最近": 最近}
        self._已见签名 = self._磁盘签名()

    def _磁盘签名(self):
        """磁盘上这份清单的「版本指纹」：mtime + 大小。不存在返回 None。"""
        if not self.路径:
            return None
        try:
            信息 = os.stat(self.路径)
        except OSError:
            return None
        return (信息.st_mtime_ns, 信息.st_size)

    def 刷新(self):
        """磁盘被外部改过就重读，返回是否真的重读了。

        为什么要这个：取报告 给所有人发同一个实例，而这份清单是
        用户会**手工编辑**的 —— 删掉一行就表示「这条已经处理了」。
        以前实例只在构造时读一次，之后整份写回时内存里那条还在，
        于是用户删掉的行在下次保存时**复活**（实测：删掉的 ascii 行
        下一次运行又回来了）。磁盘才是唯一真相，内存只是它的缓存。

        只在签名真的变了才重读：这样连续两次取报告（中间没人动文件）
        不会平白丢掉已经记在内存、但还没落盘的条目。
        """
        签名 = self._磁盘签名()
        if 签名 == getattr(self, "_已见签名", None):
            return False
        self.条目 = {}
        self.读取()
        # 读不到文件（被删了）时也别留着旧内容 —— 那就是「用户清空了清单」。
        if 签名 is None:
            self._已见签名 = None
        return True

    def 记录(self, 写法, 类别, 文件, 行, 列):
        位置 = "%s:%d:%d" % (self._相对(文件), 行, 列)
        key = (写法, 类别)
        e = self.条目.get(key)
        if e is None:
            self.条目[key] = {"次数": 1, "首次": 位置, "最近": 位置}
        else:
            e["次数"] += 1
            e["最近"] = 位置

    def _相对(self, 文件):
        """位置尽量写成相对清单所在目录的路径，清单更好读。"""
        if not self.路径 or not 文件:
            return 文件
        基准 = os.path.dirname(os.path.abspath(self.路径))
        try:
            相对 = os.path.relpath(os.path.abspath(文件), 基准)
        except (ValueError, OSError):
            return 文件
        return 相对.replace("\\", "/")

    def 条数(self):
        return len(self.条目)

    def 并入快照(self, 快照, 已计):
        """把一次「整份重译」的结果并进来，返回新的已计表。

        交互模式每追加一行就把**整个缓冲**重译一遍。如果一直用同一个
        报告实例，同一处写法会被重复计数 —— 实测缓冲里 ascii 出现 2 次
        被记成 3 次，跨行块膨胀得更多。
        这里按「这次快照的计数 − 上次快照已经计入的计数」补差，
        所以重译多少次，最终次数都等于源码里真实出现的次数。
        """
        新计 = {}
        for key, e in 快照.条目.items():
            次 = e["次数"]
            新计[key] = 次
            差 = 次 - 已计.get(key, 0)
            if 差 <= 0:
                continue
            现 = self.条目.get(key)
            if 现 is None:
                self.条目[key] = {"次数": 差, "首次": e["首次"], "最近": e["最近"]}
            else:
                现["次数"] += 差
                现["最近"] = e["最近"]
        return 新计

    def 保存(self):
        if not self.路径:
            return
        # 一条记录都没有、磁盘上也还没有这份清单时，**不要凭空建一个空文件**。
        # 运行/检查/F9 每次都会在 finally 里调保存，以前哪怕程序完全正常，
        # 也会在用户每个项目目录里留下一个只有表头的 未定义.txt。
        if not self.条目 and not os.path.exists(self.路径):
            return
        数据行 = [
            "%s\t%s\t%d\t%s\t%s"
            % (key[0], key[1], self.条目[key]["次数"],
               self.条目[key]["首次"], self.条目[key]["最近"])
            for key in sorted(self.条目, key=lambda k: (类别序.get(k[1], 9), k[0]))
        ]
        # 内容没变就别重写：表头里带「最近更新」时间戳，每跑一次都写一遍的话
        # 文件 mtime 一直在动 —— 版本控制里看着像「这份清单又改了」，
        # 实际上一个字的记录都没变。
        try:
            # 与 读取 同口径：这份文件可能是 GBK（记事本 ANSI）。
            # 这里以前写死 utf-8，读取 能容忍 GBK 之后，保存 反而会
            # 在「内容有没有变」的比较这一步抛 UnicodeDecodeError。
            旧文本 = 读源码(self.路径)
        except (OSError, UnicodeDecodeError):
            旧数据行 = None
        else:
            旧数据行 = [
                行.rstrip("\r\n") for 行 in 旧文本.splitlines()
                if 行.strip() and not 行.startswith("#")
            ]
        if 旧数据行 == 数据行:
            self._已见签名 = self._磁盘签名()
            return
        行集 = list(报告头)
        行集.append("# 最近更新：%s" % time.strftime("%Y-%m-%d %H:%M:%S"))
        行集.append("")
        行集.extend(数据行)
        临时 = self.路径 + ".tmp"
        try:
            目录 = os.path.dirname(os.path.abspath(self.路径))
            if 目录 and not os.path.isdir(目录):
                os.makedirs(目录, exist_ok=True)
            # 原子写：先写临时文件再 os.replace。
            # 这份清单是用户「核语言还缺什么」的长期积累，写到一半崩了
            # 就全没了 —— 而清单的价值恰恰在积累。
            with open(临时, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(行集) + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(临时, self.路径)
            self._已见签名 = self._磁盘签名()
        except OSError:
            try:
                if os.path.exists(临时):
                    os.remove(临时)
            except OSError:
                pass


#: 同一个清单文件只留一个实例，见 取报告
_报告集 = {}
_报告锁 = threading.Lock()


def 取报告(路径):
    """按路径取一个**共享的** 未定义报告。

    为什么必须共享：`核 运行` 和核工坊的「检查语法」(F9) 会各自 new 一个
    实例，而每个实例都是「构造时读一次文件、保存时整份写回」。同一文件
    先后落盘时，后写的那份会把先写的新增记录整段冲掉 —— 实测按 F9 记下
    的写法，紧接着运行一次就没了。共享同一个实例后，两边都只是往同一份
    字典里加条目，谁先谁后都不会互相覆盖。
    """
    if not 路径:
        return 未定义报告(None)
    键 = os.path.normcase(os.path.abspath(路径))
    with _报告锁:
        报 = _报告集.get(键)
        if 报 is None:
            报 = 未定义报告(路径)
            _报告集[键] = 报
        else:
            # 磁盘被用户手工改过（删行/加行）就重读 —— 否则内存里那条
            # 已删掉的记录会在下次保存时复活。见 未定义报告.刷新。
            报.刷新()
        return 报


def 默认报告路径(源文件=None):
    """未定义清单放在哪儿。

    规则：**源文件所在目录**，一个项目一份。
    以前这个函数收了「源文件」参数却完全没用，永远写到 os.getcwd() ——
    于是从别的目录运行 `核 运行 D:\\项目\\a.xht` 时，清单会掉到
    进程当前目录，而不是项目目录；而且「核 报告 D:\\项目\\a.xht」
    查的是源文件目录下的清单，和实际写出的位置对不上。
    """
    if 源文件:
        目录 = os.path.dirname(os.path.abspath(源文件))
        if 目录:
            return os.path.join(目录, 未定义文件名)
    return os.path.abspath(os.path.join(os.getcwd(), 未定义文件名))


# ---------------------------------------------------------------------------
# 四、转译器
# ---------------------------------------------------------------------------

#: 转译器的正则起点。
#:
#: f-string 的字段里可以再放字符串，字符串里又可以再有 {…}（嵌套 f-string）。
#: 解析这三件事的三个函数（_找f串结束 / _找字段结束 / _跳过字符串）
#: 是**互相递归**的，所以必须有层数上限 —— 否则「字段里开 f-string、
#: f-string 里又开字段」这种输入会无限套下去。
#: 实测触发方式极容易：敲 `核"` 再敲 `{`，重复几次就够了
#: （`核说(核"{" * 50`），8 秒都跑不完。而这个转译跑在 GUI 线程里，
#: 等于整个软件卡死。
#: 真实代码嵌套两层都罕见，给 8 层绰绰有余；超限按「字段没闭合」处理，
#: 让编译期报一个正常的语法错误。
_最大嵌套 = 8

_字符串起点 = re.compile(
    r"(?:(?P<py>[rRbBuUfF]{1,2})|(?P<he>核))?"
    # 全角/中文引号也要认：规范化源码 会把「」『』“”‘’ 折成普通引号，
    # 内核拿它们当字符串边界。高亮若只认 ASCII 引号，同一段文字
    # 内核说是字符串、高亮说是代码 —— 两边口径必须一致。
    r"(?P<q>'''|\"\"\"|'|\"|\u300c|\u300d|\u300e|\u300f|\u201c|\u201d|\u2018|\u2019)"
)

#: 引号的收尾字符集。中文引号左右**各自配对**：「 只由 」收尾，
#: 『 只由 』收尾，绝不能六个字符共用一个集合 —— 那样
#:   核说（“成绩里没有「数学」这一项”）
#: 里的 」 会被当成外层 “ 的收尾符，字符串从中间断开、产物编译不过。
#: 这一份必须与 规范化源码 用的收尾集**逐字一致**：高亮与翻译
#: 对同一段文字的说法不能有分歧。
#: 普通 ASCII 引号只认自己；只写了右引号当开头的情形放宽一些，
#: 因为那多半是「只打了一边」的手误。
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

#: 找收尾符失败时的**退路**：允许同类引号自收（`“甲“` 当作 `"甲"`）。
#:
#: 为什么需要这条退路：中文输入法下把同一个左引号连打两次是很常见的手误
#: （想打 `核说（“你好”）`，结果第二个键还是 “）。没有这条退路时，
#: 转译器把一个 “ 折成 ASCII `"` 之后再也找不到收尾，产物是
#:   核说（“你好“）  →  print("你好“)
#: —— 半截字符串 + 一句 unterminated string，用户完全看不出是自己少打了右引号。
#:
#: **为什么不能直接并进上面的 引号收尾 表**：那样会把
#:   核说（“成绩里没有「数学」这一项”）
#: 里的嵌套关系破坏掉 —— 「 允许自己收尾的话，内层的 「 会被当成外层的收尾。
#: 所以只在「整行都找不到合法收尾」时才启用这条退路（见 _找引号结束）。
引号自收退路 = {
    "\u201c": "\u201d",   # “ → 也用 “ 收（手误只打了左边两次）
    "\u2018": "\u2019",
    "\u300c": "\u300d",
    "\u300e": "\u300f",
}

#: 「自收」判定里，一个引号后面跟什么才算「它是收尾而不是内容」。
#:
#: 只看「同一行里出现同款左引号」是不够的：`核说（“他说“你好”）` 这类
#: 正常写法里，内层的 “ 是**内容**（用户想在字符串里放中文左引号），
#: 不能当成收尾。区别在于它后面跟的是什么：
#:
#:     “甲“）        ← 后面是 ） → 是收尾（手误只打了左边两次）
#:     “甲“ + …      ← 后面是空格/运算符 → 是收尾
#:     “他说“你好”   ← 后面是汉字 → 是内容，不能当收尾
#:
#: 所以自收只在「同款引号后面紧跟分隔符/运算符/行尾」时才成立。
自收后随 = set(")]}）］｝,，:：;；") | set("+-*/%=<>!&|^~") | set(" \t\r") | {"#"}

#: NFKC 会把全角 ＃ 折成 #，所以高亮也要认它。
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


def _找引号结束(s, j, 引号):
    """从 j 起找 引号 的收尾位置；找不到返回 len(s)。

    三引号要求三个相同字符；单字符引号按 引号收尾 表认多种收尾符
    （「」『』“” 是配对的，收尾未必与开头同字）。

    **同类左引号自收**（0.2.7）：中文输入法下把同一个左引号连打两次
    是很常见的手误 —— `核说（“你好“）`。没有这条退路时，转译器把一个 “
    折成 ASCII 双引号之后再也找不到收尾，产物是半截字符串加一句
    unterminated string，用户看不出是自己少打了右引号。

    但退路不能「无条件优先」：`核说（“甲“） + 核说（“乙”）` 这种一行里
    有两个字符串的写法，如果直接找最近的同款左引号，会把后面那段当成
    收尾；如果只在「找不到合法收尾」时才用，又会因为行尾那个 ”
    （属于第二个字符串）而误判「找到了」，把中间整段代码吞进内容。
    所以取**更早**的那个：合法收尾位置 A 与自收位置 B，谁在前用谁。
    加上 `_自收位置` 的「后随分隔符」过滤，两种情形都能判对。
    """
    n = len(s)
    if len(引号) == 3:
        k = j
        while k < n:
            if s[k] == "\\":
                k += 2
                continue
            if s.startswith(引号, k):
                return k
            k += 1
        return n
    收尾 = 引号收尾.get(引号[0], {引号[0]})
    # 行尾：单字符引号不会跨行（跨行只有三引号合法）
    行末 = s.find("\n", j)
    if 行末 < 0:
        行末 = n
    A = -1
    k = j
    中文引号 = 引号[0] in 引号别名
    while k < 行末:
        # 与 规范化源码 同一口径：中文引号里的反斜杠是普通字符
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
    区间 = []
    i, n = 0, len(s)
    if 起始引号:
        结束 = _找引号结束(s, 0, 起始引号)
        if 结束 >= n:
            区间.append((0, n))
            return 区间, -1, 起始引号
        止 = min(结束 + len(起始引号), n)
        区间.append((0, 止))
        i = 止
    while i < n:
        c = s[i]
        if c in 注释引导:
            return 区间, i, None
        if s.startswith("核核", i) and 是核核注释(s, i):
            return 区间, i, None
        m = _字符串起点.match(s, i)
        if m:
            前缀 = m.group("py") or m.group("he")
            # 前缀后面必须不是标识符字符（否则 x'abc' 里的 abc 不是字符串）
            if not (前缀 and i > 0 and 是标识符字符(s[i - 1])):
                引号 = m.group("q")
                内容起 = m.end()
                结束 = _找引号结束(s, 内容起, 引号)
                if 结束 >= n and len(引号) == 3:
                    # 三引号在本行没关闭 —— 剩下的都是字符串，交给下一块续
                    区间.append((i, n))
                    return 区间, -1, 引号
                止 = min(结束 + len(引号), n)
                区间.append((i, 止))
                i = 止 if 止 > i else i + 1
                continue
        i += 1
    return 区间, -1, None


def _找f串结束(s, j, 引号, 层=0):
    """f-string 的收尾位置；找不到返回 len(s)。

    与 _找引号结束 的唯一区别：替换字段 {...} 整段跳过。
    Python 3.12（PEP 701）允许字段里复用外层同款引号，所以

        核说(核"外层{核"内层"}结束")

    应当译成 f"外层{f"内层"}结束"。若还在字段里那个 " 上就判定字符串
    结束，后半段就不再走字符串翻译，产物里留着生「核"」，
    compile 只会报一句晦涩的 f-string: expecting '=' …。

    **层数上限是必须的**：`_找f串结束` → `_找字段结束` → `_跳过字符串`
    → `_找f串结束` 是互相递归的。像

        核说(核"{" * 50

    这种「字段里开 f-string、f-string 里又开字段」的输入（用户只要
    多打一个 `核"` 和 `{` 就会撞上），会让三者无限套下去 ——
    实测 8 秒都跑不完，整个界面卡死（这个转译是在 GUI 线程里跑的）。
    超过上限就当「这个字段没闭合」，按普通字符继续扫，
    让编译期报出一个正常的语法错误，而不是把程序挂住。
    """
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
            if 结束 < 0:
                # 字段没闭合：当普通字符继续扫，让后面的报错更贴近用户写的那一行
                k += 1
                continue
            k = 结束 + 1
            continue
        if 三:
            if s.startswith(引号, k):
                return k
        elif c in 收尾 and _是收尾符(s, k, 收尾, 引号[0]):
            return k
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
        if c in "([{":
            深度 += 1
        elif c in ")}]":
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

    两个容易切错的地方（P2-17）：

    ① **字符串字面量里的冒号不是格式分隔符**。
       `核"{'a:b' + 核长度(乙)}"` 里那个 `:` 在字符串内部，
       以前会在它上面切开，于是后半段 `b' + 核长度(乙)` 不参与翻译，
       产物里留下中文函数名 → NameError。
       所以要在扫描时维护「是否在字符串里」的状态，串内不切。

    ② **`!=` 不是转换符**。`!` 只有在后面不是 `=` 时才是转换
       （`!r` / `!s` / `!a`）。以前 `{甲 != 核长度(乙)}` 会在 `!=`
       的 `!` 上切开，把 `= 核长度(乙)` 当成「转换+格式」原样留下，
       `核长度` 因此没被翻译 → NameError。
    """
    深度 = 0
    引号 = None          # 当前所处的字符串引号（已规范化成 ' 或 "）
    k = 0
    长 = len(字段)
    while k < 长:
        c = 字段[k]
        if 引号 is not None:
            # 串内：处理转义与收尾
            if c == "\\":
                k += 2
                continue
            if 规范化单字(c) == 引号:
                引号 = None
            k += 1
            continue
        nc = 规范化单字(c)
        if nc in ("'", '"'):
            # 三引号在 f-string 字段里极罕见，按单引号处理即可（不影响切分）
            引号 = nc
            k += 1
            continue
        if c in "([{":
            深度 += 1
        elif c in ")]}":
            深度 -= 1
        elif 深度 == 0:
            if c == ":":
                return 字段[:k], 字段[k:]
            if c == "!":
                # `!=` / `!==` 是比较，不是转换符
                if k + 1 < 长 and 字段[k + 1] == "=":
                    k += 1
                    continue
                return 字段[:k], 字段[k:]
        k += 1
    return 字段, ""


#: 赋值算符（含复合赋值）。预扫描与 `_后面是等号` 共用这一份 ——
#: 两边各写一套的话，日后加算符必然漏改一处。
#: 长算符排在前面：`**=` 要先于 `*=` 匹配，否则会截错。
赋值算符 = (
    "**=", "//=", ">>=", "<<=", "+=", "-=", "*=", "/=", "%=",
    "&=", "|=", "^=", "=",
)


class 转译器:
    def __init__(self, 文件名="<源码>", 报告=None, 行=1, 列=1, 绑定名=None,
                 定义名=None):
        self.文件名 = 文件名
        # 全文件扫出来的绑定名（见 扫绑定名）。用 frozenset 是为了
        # 逐字符翻译时每次 `in` 都是 O(1) —— 这个判断在每个标识符上都要走。
        self.绑定名 = 绑定名 if 绑定名 is not None else frozenset()
        # def/class 定义出来的名字，点号后面也要保住（见 扫定义名）。
        self.定义名 = 定义名 if 定义名 is not None else frozenset()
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
        self.扫描(s)
        return "".join(self.输出)

    def 扫描(self, s):
        i, n = 0, len(s)
        while i < n:
            c = s[i]

            if c == "\n":
                self.写("\n")
                self.前进("\n")
                self.上一个是点 = False
                i += 1
                continue

            if c == "\\" and i + 1 < n and s[i + 1] == "\n":
                self.写("\\\n")
                self.前进("\\\n")
                i += 2
                continue

            if c in " \t\r":
                self.写(c)
                self.前进(c)
                i += 1
                continue

            if c == "#":
                j = s.find("\n", i)
                j = n if j < 0 else j
                self.写(s[i:j])
                self.前进(s[i:j])
                i = j
                continue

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
                i = j
                continue

            if c == '"' or c == "'" or c in "核rRbBuUfF":
                if self.尝试字符串(s, i):
                    i = self._新位置
                    continue

            if c.isidentifier() or c == "_":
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
                    i += 1
                    continue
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
                i = j
                continue

            if c.isdigit() or (
                c == "." and not self.上一个是点 and i + 1 < n and s[i + 1].isdigit()
            ):
                m = _数字.match(s, i)
                if m:
                    self.写(m.group(0))
                    self.前进(m.group(0))
                    i = m.end()
                    self.上一个是点 = False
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
        while k < len(s) and s[k] in " \t\r":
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
        while k < len(s) and s[k] in " \t\r":
            k += 1
        return k < len(s) and s[k] == "."

    def _在赋值左边(self, s, i, j):
        """判断这个标识符是否处在语句开头、且后面紧跟 = 号（即定义新名字）。"""
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        if 前缀.strip() and not 前缀.strip().isidentifier():
            return False
        return self._后面是等号(s, j)

    def _函数参数名(self, s, i, j):
        """这个名字是不是函数定义的参数名（`核定义 f(甲, 乙):` 里）。

        判断依据：本行有 核定义/核匿名，且从引导词到当前名字之间没有块冒号、
        且名字处在某个未闭合的 `(` 之内。调用处的关键字实参（`f(甲=1)`）
        不算 —— 那由「名字 in 绑定名」接住（参数名已在扫绑定名里收进绑定集）。
        """
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        定 = max(_词界位置(前缀, "核定义"), _词界位置(前缀, "核匿名"))
        if 定 < 0:
            return False
        头 = 前缀[定:]
        if any(c in 头 for c in ":："):
            return False
        深度 = 0
        for k in range(len(头) - 1, -1, -1):
            c = 头[k]
            if c in ")}]}）］｝":
                深度 += 1
            elif c in "([{（［｛":
                if 深度 == 0:
                    # 这个 `(` 之前的内容必须以引导词开头（中间无冒号已验过），
                    # 即 `核定义 名(…` —— 括号是参数列表而不是调用/下标。
                    左 = 头[:k].lstrip()
                    return 左.startswith("核定义") or 左.startswith("核匿名")
                深度 -= 1
        return False

    def _在异常位置(self, s, i):
        """判断这个标识符是否是「核异常 …」或「核抛出 …」的类型名。

        只认紧跟在引导词之后的那一个名字：
        `核异常 除零错误 核作为 错误：` 里的 除零错误 是类型，错误 是变量名。
        """
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        引导位置 = -1
        引导词 = ""
        for 引导 in ("核异常", "核抛出"):
            位置 = _词界位置(前缀, 引导)
            if 位置 > 引导位置:
                引导位置 = 位置
                引导词 = 引导
        if 引导位置 < 0:
            return False
        之后 = 前缀[引导位置 + len(引导词):]
        # 走到「核作为」之后，就说明已经在变量名位置了，不再是类型
        if "核作为" in 之后:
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
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        处 = _词界位置(前缀, "核类")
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
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        导入处 = _词界位置(前缀, "核导入")
        从处 = _词界位置(前缀, "核从")
        if 从处 > 导入处:
            # `核从 <模块> …`：当前这个名字就是模块名
            return True
        if 导入处 >= 0 and 从处 < 0:
            # 裸 `核导入 <模块>`；`核从 … 核导入 <成员>` 里的成员名不在此列
            return True
        return self._后面是点(s, j)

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

    def _在导入位置(self, s, i):
        """当前名字是不是跟在 `核导入` / `核从` 之后（import 语句的一部分）。

        import 行里的名字（模块名、成员名，以及 `核作为` 的别名）必须译成
        英文 —— `from math import 核正弦` 会直接 ImportError。
        所以这一处要豁免「文件里绑过这个名字」的判断，见 翻译标识符 开头。
        """
        行首 = s.rfind("\n", 0, i) + 1
        前缀 = s[行首:i]
        return _词界位置(前缀, "核导入") >= 0 or _词界位置(前缀, "核从") >= 0

    # —— 标识符 ——

    def 翻译标识符(self, 名字, 行, 列, 是参数, s, i, j):
        # 参数名是**绑定**：`核定义 取值(核正弦):` 定义的名字就是 核正弦。
        # 定义侧与调用侧（`取值(核正弦=5)` 的关键字实参）必须用同一个名字，
        # 否则定义译成 sin、调用还是 核正弦=，Python 直接报
        # "got an unexpected keyword argument"。扫绑定名 已经把参数名收进
        # 绑定集（见 扫绑定名 对 核定义/核类 的处理），这里靠那个集合兜住；
        # 但「是参数」路径在其之前，得先把这层豁免挡住。
        if 是参数 and 名字 in 库成员表 and (
            名字 in self.绑定名
            or self._函数参数名(s, i, j)
        ):
            return 名字

        # import 行里的名字必须译成英文，**不受**「文件里绑过它」影响 ——
        # `核从 核数学库 核导入 核正弦` 若因为后面有 `核正弦 = 5` 就译成
        # `from math import 核正弦`，import 语句本身就坏了（直接 ImportError）。
        # 这个不对称是有意的：import 行有自己的语法，不该被用户变量影响；
        # 裸名引用那边仍然按变量算（见下面的绑定名判断）。
        if not self.上一个是点 and self._在导入位置(s, i):
            if 名字 in 模块表:
                return 模块表[名字]
            if 名字 in 库成员表:
                return 库成员表[名字]

        # 被绑过的名字一律不当作模块名 / 库成员名。
        # 「数学库」「随机库」是常见中文词，教学场景里当变量名的概率很高；
        # 0.1.9 时这里没有判断，`数学库 = 5` 被译成 `math = 5`，标准库被顶掉。
        # 0.2.0 只补了「这一处是不是赋值左边」，于是同名引用处照译：
        #     `核正弦 = 5` / `核说(核正弦)` -> `核正弦 = 5` / `print(sin)`
        # 报 NameError 'sin'，而线索还让人去写 `核导入 核数学库` ——
        # 照做也没用，`import math` 并不会绑定 `sin`。
        # 现在看的是**全文件**的绑定名集合（扫绑定名 预先算好），
        # 所以同一个名字一旦被绑过，处处都按普通变量算。
        # `_在赋值左边` 留作兜底：预扫描万一漏了哪种写法，这一处也不会译错。
        # 关键词与异常表不在此列：它们本来就禁止当变量名，行为保持不变。
        #
        # **但点号后面的属性段不算**（P1-2）：`核数学库.核正弦` 里那个
        # `核正弦` 是 math 的属性，不可能是本文件的变量 —— 哪怕函数参数、
        # 类方法或类体变量也叫这个名字。绑定集是全文件集合，没有作用域信息，
        # 拿它去拦属性段就是让一个局部名字污染整个模块：
        #     `核定义 取(核正弦): 核返回 核正弦`
        #     `核说(核数学库.核正弦(0))`   →  print(math.核正弦(0))  AttributeError
        # 绑定名只保护**裸名**；属性段一律按 模块表/库成员表 正常翻译。
        if (名字 in 模块表 or 名字 in 库成员表) and (
            not self.上一个是点
            and (名字 in self.绑定名 or self._在赋值左边(s, i, j))
        ):
            return 名字

        # 标准库模块名只在其合法位置翻译：import 行里的模块段，
        # 或 `核数学库.核正弦` 里点号前那一段。
        #
        # `上一个是点` 这个条件是必须的 —— 点号前那一段有两种身份：
        #
        #     模块段   核数学库.核正弦     （该译成 math.sin）
        #     属性段   甲.数学库.核正弦     （甲 的属性，绝不能动）
        #
        # 只看「后面跟不跟点」分不出来，于是 `甲.数学库.核正弦(1)` 被译成
        # `甲.math.sin(1)`；而单独写 `甲.数学库` 又保留原样 —— 同一个写法
        # 因为后面跟不跟点而行为不同，自相矛盾。
        # 转译器本来就有 上一个是点 状态能区分这两种身份，接上即可。
        if (
            名字 in 模块表
            and not self.上一个是点
            and self._在模块位置(s, i, j)
        ):
            return 模块表[名字]

        if self.上一个是点:
            # 用户自己 def/class 出来的名字：定义侧保留中文，属性段也得保留，
            # 否则 `核定义 核取(self)` + `甲().核取()` 会变成
            # `def 核取` + `.get()`，运行必炸（见 扫定义名）。
            # 但点号左边是**模块**时不算：`核数学库.核正弦` 里的 核正弦
            # 是 math 的成员，哪怕文件里正好有个同名函数也要照译。
            if 名字 in self.定义名 and not self._点前是模块(s, i):
                return 名字
            if 名字 in 库成员表:
                return 库成员表[名字]
            if 名字 in 方法表:
                return 方法表[名字]
            if 名字 in 英文方法 and 名字 not in 已定义英文方法:
                self.记录(名字, "方法", 行, 列)
            return 名字

        if 是参数:
            if 名字 in 参数表:
                return 参数表[名字]
            if 名字 in 英文参数 and 名字 not in 已定义英文参数:
                self.记录(名字, "参数名", 行, 列)
            return 名字

        # 异常类名：只在本行前面出现过「核异常」或「核抛出」时才算。
        # 这样 `核异常 除零错误：` 能转成 `except ZeroDivisionError:`，
        # 而用户在别处写「除零错误」当变量名时不受影响。
        if 名字 in 异常表 and self._在异常位置(s, i):
            return 异常表[名字]

        if 名字 in 关键词表:
            return 关键词表[名字]
        if 名字 in 函数表:
            return 函数表[名字]
        if 名字 in 库成员表:
            return 库成员表[名字]
        if 名字 in 英文关键词:
            return 名字
        if self._在赋值左边(s, i, j):
            return 名字
        if 名字 in 英文内置 and 名字 not in 已定义英文函数:
            self.记录(名字, "内置函数", 行, 列)
            return 名字
        return 名字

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
                译 = 转译(
                    表达式, self.文件名, self.报告, cur行, cur列 + 1,
                    绑定名=self.绑定名, 定义名=self.定义名,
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
                译 = 转译(
                    表达式, self.文件名, self.报告, self.行, self.列,
                    绑定名=self.绑定名, 定义名=self.定义名,
                )
                if 内后缀:
                    内后缀 = self._处理f内容后缀(内后缀)
                结果.append("{" + 译 + 内后缀 + "}")
                i = 结束 + 1
                continue
            结果.append(c)
            i += 1
        return "".join(结果)


#: 会出现在循环目标后面的引导词。解包括号里遇到它们就该停止收集，
#: 否则 `核用 (甲, 乙) 核在 x:` 会把 `核在` 也当成一个绑定目标。
#:
#: `遍历` 必须在里面（0.2.7 补）：它是 `核用 … 遍历 …` 的标准写法里
#: 那个 `in` 的中文，也是合法标识符串，扫描时会被切出来。
#: 漏掉它的后果实测是「绑定集里多出一个 遍历」—— 目前无害（遍历只在
#: 关键词表里，不在模块表/库成员表，翻译时走不到「绑过就保留原名」那条路），
#: 但这是个会随时间发酵的脏数据：万一以后谁把 遍历 加进库成员表，
#: 它就会因为「被绑定过」而永远译不出来。
_绑定引导词 = {
    "核在", "遍历", "核导入", "核从", "核作为", "核若", "核否则", "核返回",
    "核略过",
}


def _取绑定目标(行文, 起点, 受保护):
    """从引导词之后取出被绑定的名字（`核用 甲, 乙 核在 …` 取两个）。

    只在「紧跟逗号」时才继续取下一个，所以 `核定义 名(参数)：` 只取 `名`，
    `核用 甲, 乙 核在 x：` 只取 `甲` 和 `乙`，不会把 `核在` 也当成循环目标。

    **解包形式也认**（0.2.4）：`核用 (甲, 乙) 核在 …` 与 `核用 [甲, 乙] 核在 …`
    里括号不是名字，但括号里的每一个名字都是绑定。以前遇到 `(` 直接 break，
    于是解包出来的名字一个都没进绑定集 —— 它们若与库成员同名，后面写到
    `核正弦` 就会被译成 `sin`，语义全错。
    """
    名字 = []
    i = 起点
    括号深 = 0
    while True:
        while i < len(行文) and 行文[i] in " " + chr(9) + chr(13):
            i += 1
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
        # 引导词要**在收进名字之前**排掉：`核用 (甲, 乙) 核在 x:` 里
        # `核在` 是个合法标识符串，扫描时会被切出来；先 append 再检查
        # 就等于「已经收进去了」—— 实测它一直混在绑定集里。
        if 行文[起:i] in _绑定引导词:
            break
        if not 受保护(起):
            名字.append(行文[起:i])
        j = i
        while j < len(行文) and 行文[j] in " " + chr(9) + chr(13):
            j += 1
        if j < len(行文) and 行文[j] in ",，":
            i = j + 1
            continue
        if 括号深 > 0:
            i = j
            continue
        break
    return 名字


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


def _是左值目标(行文, i, j, 止):
    """名字（行文[i:j]）是不是一个可以直接绑定的赋值目标。

    排掉三类「看起来在等号左边、其实不是新名字」的写法：

        甲[0] = 1        下标赋值：甲 是已有对象，0 里面也不是名字
        甲.属性 = 1      属性赋值：同上
        f(甲) = 1        非法写法，但不必替用户猜

    判据是：名字后面不能紧跟 `[` `(` `.`；并且从名字往回看，包住它的
    每一层括号都必须是**目标容器**（元组/列表字面量那种），而不能再是
    某个名字后面的下标或调用。
    """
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
            # 开括号前面若紧挨着名字或右括号，说明这是下标/调用/属性链
            p = k - 1
            while p >= 0 and 行文[p] in " \t":
                p -= 1
            if p >= 0 and (是标识符字符(行文[p]) or 行文[p] in ")]}"):
                return False
            continue
        if c in ",;" and 深 == 0:
            break
        # 名字前面紧挨着点：`甲.属性 = 1` 里的 属性 是属性名，不是变量。
        # 不排掉的话它会被收进绑定集，之后源码里裸写 属性 就不再翻译，
        # 运行时报中文名 NameError（而且报错位置离真正写错的地方很远）。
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
)


def 扫绑定名(s):
    """先扫一遍，收集全文件的「绑定名」。

    为什么不能等到翻译时再看：翻译标识符 是逐字符处理的，看到某个名字时
    只知道「它这一刻后面跟不跟等号」，不知道它在文件别处是不是被赋过值。
    于是同一个名字在绑定处按变量处理、在引用处又被译成库名，两边口径分裂：

        核正弦 = 5          核正弦 = 5      （绑定处保住了）
        核说(核正弦)         print(sin)      （引用处还是译了）→ NameError

    而且报错提示让人去写 `核导入 核数学库`，照做也不管用 ——
    `import math` 并不会绑定 `sin`，那是条死胡同。

    这里一次性把绑定位置都找出来：语句开头紧跟 `=` 或复合赋值、
    `核删` 之后、`核用` 的循环目标（含逗号并列）、`核定义` / `核类`
    之后的名字。边界判断复用模块级的 词左界 / 词右界 与
    转译器._后面是等号，与翻译时同一套口径，不另起一套。

    取舍：这份集合是**全文件**的。`核从 核数学库 核导入 核正弦` 绑的是
    `sin`；若文件后面又写了 `核正弦 = 5`，前面那些裸名 `核正弦` 就不再
    译成 `sin`，运行时报的是中文名 NameError。这是「同名一贯按变量算」的
    一致性取舍 —— 比「同一个名字一会儿是变量、一会儿是库函数」好排查。
    """
    绑定 = set()
    起始引号 = None
    for 行文 in s.split("\n"):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)

        def 受保护(位置, _串区=串区, _注释起=注释起):
            if any(起 <= 位置 < 止 for 起, 止 in _串区):
                return True
            return _注释起 is not None and _注释起 >= 0 and 位置 >= _注释起

        # —— 引导词后面的名字：核删 / 核用 / 核定义 / 核类 ——
        for 引导 in ("核删", "核用", "核定义", "核类"):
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
                    绑定.add(名)
                # 函数定义的**参数名**也是绑定：
                # `核定义 取值(核正弦):` 定义侧译成 sin 而调用侧
                # `取值(核正弦=5)` 保留中文的话，Python 直接报
                # unexpected keyword argument。把参数名一并收进
                # 绑定集，两侧就都用同一个名字。
                #
                # **只对 核定义 收，不能对 核类 收**（P1-10）。
                # 类声明括号里放的是**基类**，不是参数：
                #   核导入 核数学库
                #   核类 狗(核数学库):
                # 把 `核数学库` 当成参数名收进绑定集，它就会被
                # 「绑过就保留原名」那条路拦住，产物落成
                # `class 狗(核数学库)` —— NameError，而报错提示会让人
                # 去写 `核导入 核数学库`，照做也不管用（已经写过了）。
                # 基类该走正常的模块表翻译（→ math）。
                # `核类 狗(核对象)` 一直正常，是因为 核对象 走内置表，
                # 不是模块表 —— 正好掩盖了这个洞。
                if 引导 == "核定义":
                    for 段 in _取参数段(行文, 起点, 受保护):
                        段 = 段.strip()
                        段 = 段.split("=")[0].strip()  # 默认值参数
                        段 = 段.split(":")[0].strip()  # 注解参数
                        段 = 段.lstrip("*")  # *args / **kwargs
                        位 = 行文.find(段, 起点)
                        if 段 and 段.isidentifier() and 位 >= 0 and not 受保护(位):
                            绑定.add(段)

        # —— 赋值左边：单个名字、链式、逗号并列、括号解包 ——
        #
        # 判据从「名字后面紧跟等号」改成「名字落在本语句顶层等号的左边」。
        # 旧判据有两个洞（0.2.9 实测）：
        #   ① `核正弦, 乙 = 1, 2` 里 核正弦 后面是逗号不是等号，漏收
        #      → 绑定处译成 sin，引用处也译成 sin，用户写的中文名消失了；
        #   ② 反过来，`f(核正弦=5)` 这种关键字实参**在括号里**，旧判据
        #      只看前缀字符集、不看括号层次，把实参名也收进绑定集 →
        #      之后所有裸名 核正弦 都不再译成 sin，报中文名 NameError。
        # 现在按「语句」找顶层等号：等号左边全是目标名字，括号只允许
        # 目标容器（`(甲, 乙)`），下标/调用/属性一律不算。
        深表 = _括号层次(行文, 受保护)
        语句起 = 0
        while 语句起 <= len(行文):
            语句止 = len(行文)
            k = 语句起
            while k < len(行文):
                if 受保护(k):
                    k += 1
                    continue
                if 行文[k] == ";":
                    语句止 = k
                    break
                k += 1
            赋处 = _找顶层赋值(行文, 受保护, 语句起, 语句止)
            if 赋处 >= 0:
                # 冒号分两种，作用完全相反，不能一概把整段等号左边都当目标：
                #   · 块冒号（`核若 甲： 乙 = 1`）—— 冒号**前**是条件，
                #     只有冒号后才是赋值目标；以前把条件里的 甲 也收进
                #     绑定集，`核若 核正弦： 乙 = 1` 会让后面的裸名
                #     核正弦 不再译成 sin，运行时报中文名 NameError。
                #   · 注解冒号（`甲: 整数 = 5`）—— 冒号前是目标，
                #     冒号后是类型注解；以前把注解里的 整数 也收成了绑定名。
                左值起, 左值止 = 语句起, 赋处
                冒处 = -1
                for k in range(语句起, 赋处):
                    if 受保护(k) or 深表[k] != 0:
                        continue
                    if 行文[k] in ":：":
                        冒处 = k
                        break
                if 冒处 >= 0:
                    头 = 行文[语句起:冒处].strip()
                    引导 = 头.split()[0] if 头 else ""
                    if 引导 in _块引导词:
                        左值起 = 冒处 + 1
                    else:
                        左值止 = 冒处
                for 名 in _左值目标名字(行文, 左值起, 左值止, 受保护):
                    绑定.add(名)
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
                    前缀是块头 = False
                    if 前缀.endswith(":") or 前缀.endswith("："):
                        引导 = 前缀.split()[0] if 前缀 else ""
                        前缀是块头 = 引导 in _块引导词
                    # 顶层（不在任何括号里）且紧跟赋值算符的名字也算绑定：
                    # 这条覆盖 `核若 甲： 乙 = 1`（一行写完整块）与
                    # `甲 += 1` 这类复合赋值。括号里的 `名字=` 是关键字实参/
                    # 默认值，绝不能收（见上面的 ②）。
                    # 海象 `(名字 := 值)` 无论在哪一层都是**新绑定**，
                    # 所以单独放行：`(核正弦 := 5)` 译成 sin 之后，
                    # 后面裸名 核正弦 若还译 sin 就与绑定处口径不一致。
                    是海象 = False
                    k = j
                    while k < 语句止 and 行文[k] in " \t":
                        k += 1
                    if 行文[k:k + 2] == ":=":
                        是海象 = True
                    if (
                        not 受保护(i)
                        and 是海象
                    ) or (
                        not 受保护(i)
                        and 深表[i] == 0
                        and (not 前缀 or 只由左值字符组成(前缀) or 前缀是块头 or 前缀.endswith("="))
                        and 转译器._后面是等号(行文, j)
                    ):
                        绑定.add(行文[i:j])
                    i = j
                    continue
                i += 1
            语句起 = 语句止 + 1
    return 绑定


def 扫定义名(s):
    """收集 `核定义 X` / `核类 X` 定义出来的名字（只这两类，不含变量/参数）。

    为什么要和 扫绑定名 分开：两者在**点号后面**的待遇正好相反。

      · 变量、参数绑的名字：只保护裸名，属性段照译。
        `核定义 取(核正弦)` 之后写 `核数学库.核正弦(0)` 仍要译成 math.sin。
      · def/class 定义的名字：**定义侧本来就保留中文**
        （`核定义 核取():` 产物就是 `def 核取():`），那么点号后面的
        同名属性段也必须保留，否则两边对不上：

            核类 甲:
                核定义 核取(self): 核返回 5
            核说(甲().核取())
            → class 甲: def 核取(self) …  print(甲().get())
            → AttributeError: '甲' object has no attribute 'get'

        用户给自己的方法起「核取 / 核加入 / 核数 / 核找」这类名字太自然了，
        而它们恰好都在方法表里，一用就炸。
    """
    定义 = set()
    起始引号 = None
    for 行文 in s.split("\n"):
        串区, 注释起, 起始引号 = 扫描行(行文, 起始引号)
        for 引导 in ("核定义", "核类"):
            处 = 0
            while True:
                处 = 行文.find(引导, 处)
                if 处 < 0:
                    break
                起点 = 处 + len(引导)
                处 = 起点
                if not (词左界(行文, 处 - len(引导)) and 词右界(行文, 起点)):
                    continue
                if any(起 <= 处 - len(引导) < 止 for 起, 止 in 串区):
                    continue
                if 注释起 is not None and 注释起 >= 0 and 处 - len(引导) >= 注释起:
                    continue
                k = 起点
                while k < len(行文) and 行文[k] in " \t　":
                    k += 1
                起 = k
                while k < len(行文) and 是标识符字符(行文[k]):
                    k += 1
                名 = 行文[起:k]
                if 名 and 名.isidentifier():
                    定义.add(名)
    return 定义

def _补一行异常括号(行文, 串区, 注释起):
    """给一行的 `核异常 A, B：` / `核抛出 A, B` 补上括号。

    只在「引导词之后到块冒号（`核抛出` 则到行尾）」有**顶层逗号**、
    而且没写过括号时才补：

        核异常 值错误, 类型错误：          -> 核异常 (值错误, 类型错误)：
        核异常 值错误, 类型错误 核作为 错： -> 核异常 (值错误, 类型错误) 核作为 错：
        核异常 (值错误, 类型错误)：        -> 原样（不重复补）
        核异常 值错误：                    -> 原样（没有顶层逗号）
        核抛出 值错误, 类型错误            -> 核抛出 (值错误, 类型错误)

    `核抛出` 以前没有这一步（P3-28）：`raise ValueError, TypeError` 是
    Python 2 的并列写法，Python 3 直接报 invalid syntax，而 _语法线索
    只能说「看看是不是拼错」——完全指不到真正的原因。

    有 `核作为` 时插入点取它的位置，括号不能把 `核作为` 也包进去。
    """

    def 在串里(位置):
        return any(起 <= 位置 < 止 for 起, 止 in 串区)

    # 找引导词。两个词都要过词边界；`核抛出` 排在后面，
    # 因为 `核异常` 不可能包含它、顺序只影响谁先命中。
    引导 = None
    处 = -1
    for 词 in ("核异常", "核抛出"):
        位 = 行文.find(词)
        if 位 < 0:
            continue
        if not (词左界(行文, 位) and 词右界(行文, 位 + len(词))):
            continue
        if 在串里(位) or (注释起 is not None and 注释起 >= 0 and 位 >= 注释起):
            continue
        引导, 处 = 词, 位
        break
    if 引导 is None:
        return 行文
    起点 = 处 + len(引导)
    止 = 注释起 if (注释起 is not None and 注释起 > 起点) else len(行文)
    段 = 行文[起点:止]

    深度 = 0
    插点 = -1
    有顶层逗号 = False
    写过括号 = False

    if 引导 == "核抛出":
        # `核抛出` 是一条独立语句，异常表达式到行尾为止；
        # 没有块冒号、也没有 `核作为`。末尾空白留给 右空。
        头 = 段.rstrip()
        for c in 头:
            if c in "([{（［｛":
                if 深度 == 0 and not 写过括号:
                    写过括号 = True
                深度 += 1
            elif c in ")]}）］｝":
                深度 = max(0, 深度 - 1)
            elif c in ",，" and 深度 == 0:
                有顶层逗号 = True
        插点 = len(头)
    else:
        作为处 = 段.find("核作为")
        头 = 段[:作为处] if 作为处 >= 0 else 段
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
            elif c in ":：" and 深度 == 0:
                冒号处 = 序
                break
        # 插入点优先取 `核作为` —— 有它的时候块冒号在它后面，
        # 只认冒号会漏掉 `核异常 A, B 核作为 e：` 这种写法。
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

def 转译(源码, 文件名="<源码>", 报告=None, 行=1, 列=1, 绑定名=None, 定义名=None):
    """把核语言源码转译成 Python 源码，行号保持不变。

    `绑定名` 是「全文件范围内被赋过值的名字」集合（见 扫绑定名）。
    正常入口留空，这里自己扫。
    但**递归转译**（f-string 字段 `{…}` 里的表达式）必须由调用方把
    **外层那个集合**传进来 —— 字段表达式是文件的一小片，单独扫它
    看不到外面的赋值，于是 `核正弦 = 5` 之后写 `核"{核正弦}"`
    会被译成 `f"{sin}"`，运行时报 NameError（P1-8）。
    """
    if 源码.startswith("﻿"):
        源码 = 源码[1:]
    规范 = 规范化源码(源码)
    # 并列异常补括号：`核异常 A, B：` -> `核异常 (A, B)：`。
    # Python 3 不接受无括号写法，照字面翻译会得到非法代码（见 补异常括号）。
    规范 = 补异常括号(规范)
    # 绑定名要先全文件扫一遍：翻译标识符 逐字符走，只看得到「这一刻」，
    # 看不到同一个名字在别处是不是被赋过值（见 扫绑定名 的说明）。
    if 绑定名 is None:
        绑定名 = 扫绑定名(规范)
    if 定义名 is None:
        定义名 = 扫定义名(规范)
    return 转译器(文件名, 报告, 行, 列, 绑定名, 定义名).转译(规范)


# ---------------------------------------------------------------------------
# 五、读文件、报告与错误显示
# ---------------------------------------------------------------------------


#: 读源码时会依次尝试的编码。顺序有意义：UTF-8-sig 必须排在 UTF-8 前面，
#: 否则 BOM 会被当成正文留在第一行（`x = 1` 前面多一个不可见字符）。
#: gb18030 排在 gbk 之后：它是 GBK 的超集，能解出 gbk 解不了的
#: 四字节中文（如 𠀀 这类扩展区汉字）。gbk 能解的先按 gbk 标，
#: 保存时仍按原编码写回，不会把普通 GBK 文件悄悄标成 gb18030。
读编码顺序 = ("utf-8-sig", "utf-8", "gbk", "gb18030")


def 写源码文件(路径, 文本, 编码="utf-8", 行尾="\n"):
    """原子写一份源码/文本文件，按指定编码与行尾。

    返回 (成功, 实际编码, 被换掉的编码, 错误消息)：
      · 成功时后两项分别是 "" 与 ""（"被换掉的编码" 非空表示原编码存不下）；
      · 失败时 成功=False，错误消息是一句中文。

    为什么收拢到内核这一处：
      · 核工坊（Qt/Tk）两处「保存」各自抄了一遍原子写 + 编码回退，
        改一处漏一处（Tk 漏掉另存为的编码还原就是这么来的）；
      · **UTF-16/32 的字节序**：`open(encoding="utf-16")` 永远写 LE + LE BOM，
        于是一个「Unicode big endian」的文件存一次就变成 LE（字节序被翻转，
        别的工具再读就是乱码）。这里按 BOM 判断出的具体字节序写，
        并补回同样的 BOM。

    `行尾` 只影响换行符：编辑器内部一律 LF，写盘前转换。
    """
    出文 = (文本 or "").replace("\r\n", "\n").replace("\r", "\n")
    if 行尾 and 行尾 != "\n":
        出文 = 出文.replace("\n", 行尾)
    # 目标被外部换成了文件夹（或用户把文件夹当文件名传进来）：
    # 继续走 open(临时)/os.replace 只会得到 PermissionError / IsADirectoryError
    # 这种英文消息，界面上就是一句语焉不详的「保存失败」。
    if os.path.isdir(路径):
        return False, 编码 or "utf-8", "", "保存失败：「%s」是文件夹，不能当文件名用。" % 路径

    #: utf-16/32 的具体字节序 → 该补的 BOM
    BOM表 = {
        "utf-16-le": b"\xff\xfe",
        "utf-16-be": b"\xfe\xff",
        "utf-32-le": b"\xff\xfe\x00\x00",
        "utf-32-be": b"\x00\x00\xfe\xff",
    }

    def _编码(用="utf-8"):
        try:
            return 出文.encode(用), 用, ""
        except LookupError:
            # 编码名不认识（配置/旧文件里塞了怪名字）：退回 UTF-8，
            # 别让「保存」在最后一步崩在 LookupError 上。
            return 出文.encode("utf-8"), "utf-8", 用
        except UnicodeEncodeError:
            return 出文.encode("utf-8"), "utf-8", 用

    数据, 实编码, 换编码 = _编码(编码 or "utf-8")
    if 实编码 in BOM表:
        # utf-16-le 这类「无 BOM 的显式字节序」编解码器不会自己写 BOM，
        # 而原文件是带 BOM 的 —— 少了 BOM，记事本就不认它是 Unicode 了。
        数据 = BOM表[实编码] + 数据

    临时 = 路径 + ".核工坊.tmp"
    try:
        目录 = os.path.dirname(os.path.abspath(路径))
        if 目录 and not os.path.isdir(目录):
            os.makedirs(目录, exist_ok=True)
        with open(临时, "wb") as f:
            f.write(数据)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
        return True, 实编码, 换编码, ""
    except (OSError, ValueError) as e:
        try:
            if os.path.exists(临时):
                os.remove(临时)
        except OSError:
            pass
        return False, 实编码, 换编码, "保存失败：%s" % e


def 读源码(路径, 返回编码=False, 严格=False):
    """读源码。`返回编码=True` 时返回 (文本, 实际用的编码)。

    `严格=True`：几种候选编码都解不出来时**抛 UnicodeDecodeError**，
    而不是用替换符（U+FFFD）假装读到了。
    给「在项目中查找」这类需要「命中就是真命中」的场景用（P1-13）：
    带替换符的文本里搜「苹果」永远搜不到，还会让人以为文件里没有。
    默认 False 保持老行为 —— 打开文件时用替换符读出来，
    至少用户还能看到大半内容，比打不开强。

    为什么要把编码也告诉调用方：核工坊打开一个 GBK 文件、改一个字、保存，
    以前一律按 UTF-8 写回 —— 文件编码被**静默**改掉了。用别的工具
    （记事本以外的编辑器、批处理脚本、老项目里的其他文件）再打开就乱码。
    编辑器记住原编码、保存时按原编码写回，才不会悄悄改掉用户文件的编码。

    返回的编码名可直接传给 `open(..., encoding=…)`：
      · 有 BOM 的 UTF-8 → `utf-8-sig`（写回时会重新带上 BOM）
      · 无 BOM 的 UTF-8 → `utf-8`
      · GBK 系        → `gbk` / `gb18030`
      · 带 BOM 的 UTF-16/32 → 显式字节序（`utf-16-le` / `utf-16-be` /
        `utf-32-le` / `utf-32-be`）。**保存时请走 写源码文件**：它按这个名字
        补回同样的 BOM；直接 open(encoding=…) 会丢掉 BOM，或（旧的
        `"utf-16"`）把 BE 文件写成 LE。

    注意不能直接用 `utf-8-sig` 试探无 BOM 文件：Python 的 utf-8-sig 解码器
    对**没有** BOM 的字节序列也能成功解码（BOM 是可选的），于是所有
    UTF-8 文件都会被标成 `utf-8-sig`，保存时全部凭空多出一个 BOM。
    所以先按字节判 BOM，再决定用哪个解码器。
    """
    with open(路径, "rb") as f:
        数据 = f.read()
    # —— UTF-16 / UTF-32 先认 BOM ——
    # 记事本的「Unicode」「Unicode big endian」存出来就是这两种，
    # 中文 Windows 上初学者很容易选到。以前只认 UTF-8 BOM，这类文件
    # 会掉进 GBK / 替换符分支，读出来每隔一个字符夹一个 NUL，
    # 编译时报一句英文 `source code string cannot contain null bytes`，
    # 用户完全不知道是「编码选错了」。
    # UTF-32 的 BOM 以 FF FE 开头，必须排在 UTF-16 前面判。
    for BOM, 编码 in (
        (b"\xff\xfe\x00\x00", "utf-32-le"),
        (b"\x00\x00\xfe\xff", "utf-32-be"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
    ):
        if 数据.startswith(BOM):
            try:
                文本 = 数据[len(BOM):].decode(编码)
            except UnicodeDecodeError:
                # 别 break：FF FE 既是 UTF-32LE 的 BOM 也是 UTF-16LE 的，
                # 按 UTF-32 解不开时还要让下面的 UTF-16 再试一次。
                continue
            # 返回**带字节序**的名字：保存时 写源码文件 会按它补回同样的 BOM。
            # 以前一律返回 "utf-16"，写盘永远变成 LE —— 一个「Unicode
            # big endian」的文件存一次字节序就被翻转了。
            return (文本, 编码) if 返回编码 else 文本
    有BOM = 数据.startswith(b"\xef\xbb\xbf")
    顺序 = ("utf-8-sig",) if 有BOM else ("utf-8", "gbk", "gb18030")
    for 编码 in 顺序:
        try:
            文本 = 数据.decode(编码)
            return (文本, 编码) if 返回编码 else 文本
        except UnicodeDecodeError:
            continue
    if 严格:
        raise UnicodeDecodeError(
            "utf-8", 数据, 0, max(0, min(len(数据), 1)),
            "既不是 UTF-8 也不是 GBK，无法安全读取",
        )
    文本 = 数据.decode("utf-8", errors="replace")
    return (文本, "utf-8") if 返回编码 else 文本


def _语法线索(原因):
    """把 Python 的英文语法错误原文，翻译成一句「下一步该改哪儿」。

    只认最常撞上的几条。没命中就返回空串，不硬凑。
    """
    原因 = 原因 or ""
    if "null bytes" in 原因:
        return (
            "文件里混进了 NUL（\\x00）字节，通常不是编码选错就是拿错了文件：\n"
            "        记事本另存为时选「UTF-8」，不要选「Unicode」；"
            "也别把 .exe / 图片这类二进制文件当源码打开。"
        )
    # 未闭合引号的几种英文说法：普通串 / f 串 / 三引号串。
    # 以前只认 "unterminated string"，而 Python 对 f 串报的是
    # `unterminated f-string literal`、对三引号报的是
    # `unterminated triple-quoted string literal` —— 都漏了，
    # 用户只看到空泛的「语法错误」，不知道是自己少打了右引号。
    if (
        "EOL while scanning string" in 原因
        or (
            "unterminated" in 原因
            and ("string" in 原因 or "f-string" in 原因)
        )
    ):
        return (
            "这一行的引号没有配上对。字符串要用成对的引号包起来"
            "（\"…\"  '…'  「…」  或 核\"…\"）；\n"
            "        若本来只是想写说明，请把这一行改成用 核核 开头的注释。"
        )
    if "f-string: expecting" in 原因 or "f-string expression part" in 原因:
        return (
            "核\"…\" 是 f-string（里面 { } 会当成表达式算一遍）。\n"
            "        只想原样输出花括号，请写成 {{ 和 }}；"
            "想输出 { 或 } 之外的内容\n"
            "        也要确认每个 { 都有配对的 }。"
        )
    if "unicode error" in 原因.lower():
        return "转义写法（形如 \\x41）有问题，检查反斜杠后面的字符。"
    if "multiple exception types must be parenthesized" in 原因:
        return (
            "多个异常类型要用括号包起来：\n"
            "        核异常 (值错误, 类型错误)：\n"
            "（Python 3 不再接受 `except A, B:` 这种写法；"
            "写成 `核异常 A, B：` 时转译器一般会替你补上括号，\n"
            "        若仍报到这里，多半是括号或冒号没配对上。）"
        )
    if "invalid character" in 原因 or "invalid syntax" in 原因:
        return (
            "这一行有核语言还不认识、Python 也不认识的写法。\n"
            "        对照表里没有的英文名字会被原样保留 ——"
            "看看是不是拼错，或者用了没进对照表的写法。"
        )
    return ""


def 显示语法错误(源码, 译, e, 文件名, 流=None):
    流 = 流 or sys.stderr
    行号 = e.lineno or 0
    源行 = 源码.splitlines()
    译行 = 译.splitlines()
    原文 = 源行[行号 - 1] if 0 < 行号 <= len(源行) else ""
    译文 = 译行[行号 - 1] if 0 < 行号 <= len(译行) else ""
    流.write("语法错误：%s 第 %d 行\n" % (文件名, 行号))
    if 原文:
        流.write("  原文：%s\n" % 原文)
    if 译文 and 译文 != 原文:
        流.write("  转译：%s\n" % 译文)
    原因 = e.msg or str(e)
    流.write("  原因：%s\n" % 原因)
    提示 = _语法线索(原因) or 异常说明.get(type(e).__name__)
    if 提示:
        流.write("  提示：%s\n" % 提示)
    流.flush()


def 显示运行错误(e, 源码, 文件名, 流=None):
    流 = 流 or sys.stderr
    类型 = type(e).__name__
    流.write("运行出错：%s：%s\n" % (类型, e))
    try:
        帧列表 = traceback.extract_tb(e.__traceback__)
    except Exception:
        帧列表 = []
    源行 = 源码.splitlines()
    相关 = [f for f in 帧列表 if f.filename == 文件名]
    显示 = 相关 if 相关 else 帧列表[-1:]
    for f in 显示[-4:]:
        行号 = f.lineno or 0
        行文 = 源行[行号 - 1].strip() if 0 < 行号 <= len(源行) else ""
        流.write("  第 %d 行，在 %s：%s\n" % (行号, f.name, 行文))
    说明 = 异常说明.get(类型)
    if 说明:
        流.write("  提示：%s\n" % 说明)
    # 「TypeError: 'xxx' object is not callable」多半是把内置名当变量赋值了，
    # 例如写了 `核说 = 3`，之后 `核说（...）` 就会这样。这里点明一下。
    提示 = _覆盖内置的线索(e, 源码) or _抛出并列的线索(e) or _库线索(e)
    if 提示:
        流.write("  线索：%s\n" % 提示)
    流.flush()


def _抛出并列的线索(e):
    """`核抛出 值错误, 类型错误` 这种写法运行时必炸，给一句能照着改的话。

    转译器会给它补上括号变成 `raise (ValueError, TypeError)` —— 语法过得去，
    但 Python 只接受**一个**异常，运行时抛
    `TypeError: exceptions must derive from BaseException`。
    这句英文既没说是哪一行写错、也没说该怎么改，用户完全无从下手。
    """
    if type(e).__name__ != "TypeError":
        return ""
    if "exceptions must derive from BaseException" not in str(e):
        return ""
    return (
        "一次只能抛出一个异常。`核抛出 值错误, 类型错误` 会被当成一个元组，"
        "Python 不接受。\n"
        "        想按情况抛不同的异常，用 核若 / 核否则 分开写；"
        "只抛一个就写 `核抛出 值错误(\"说明\")`。"
    )


def _覆盖内置的线索(e, 源码):
    """出错像是「内置名被当变量赋值后又被当函数用」时，给一句明确提示。

    只看异常文本不够（`'int' object is not callable` 里的 int 是类型名），
    所以改为扫源码：找出「对照表里的名字出现在赋值左边」的行，
    再看出错行有没有把这个名字当函数调用。
    """
    if "not callable" not in str(e) and not isinstance(e, NameError):
        return ""
    引用行 = ""
    类型 = getattr(e, "name", None)
    if not isinstance(e, NameError):
        # 从 traceback 里取最后一行的源码位置
        try:
            帧 = traceback.extract_tb(e.__traceback__)[-1]
            行号 = 帧.lineno or 0
            行集 = 源码.splitlines()
            引用行 = 行集[行号 - 1] if 0 < 行号 <= len(行集) else ""
        except Exception:
            引用行 = ""

    for 中, 英 in 函数表.items():
        # 源码里确实把这个名字赋过值
        if not re.search(r"^\s*%s\s*=" % re.escape(中), 源码, re.M):
            continue
        # 出错行里把它当函数调用（或直接引用）
        if 引用行 and (中 in 引用行 or (类型 and 类型 in 引用行)):
            return (
                "变量「%s」覆盖了内置函数 %s：源码里有 `%s = …` 这样的赋值。\n"
                "        换个变量名即可。" % (中, 英, 中)
            )
    return ""


def _库线索(e):
    """标准库相关的线索：漏写导入（模块名 / 成员名两档）、点号前对象写错。

    库成员表 让 `核正弦` 在裸名位置直接译成 `sin`。用户没写
    `核导入 核数学库` 就写 `核说(核正弦(1))`，产物是 `print(sin(1))`，
    报 `NameError: name 'sin' is not defined` —— 中文源码里凭空冒出一个
    sin，原来的提示只有「检查名字是否写错」，没有任何线索指向该补哪句导入。

    两种名字要分开说，因为**有效的补法不一样**：

        sin  是成员名：`核从 核数学库 核导入 核正弦` 之后裸名 `核正弦` 才成立；
             只写 `核导入 核数学库` 是不够的（import math 不绑定 sin）——
             0.2.0 的提示正是只说这一句，照着做仍然 NameError，是条死胡同。
        math 是模块名：`核导入 核数学库` 之后用 `核数学库.成员` 的写法。
    """
    名字 = getattr(e, "name", None)
    if isinstance(e, NameError):
        # ① 名字是模块名（英文 math / random，或中文 核数学库 / 数学库）
        if 名字 in 模块名反查:
            模块中 = 模块名反查[名字]
            return (
                "`%s` 是标准库模块名。先写 `核导入 %s`，\n"
                "        之后用 `%s.成员名` 的写法（例如 `%s.核平方根(4)`）。"
                % (名字, 模块中, 模块中, 模块中)
            )
        # ② 名字是某个模块的成员（英文名 sin / randint …）
        if 名字 in 库成员反查:
            模块中, 成员中 = 库成员反查[名字]
            return (
                "`%s` 是「%s」的成员。写 `核从 %s 核导入 %s` 之后"
                "就能直接用 `%s`；\n"
                "        或写 `核导入 %s` 并全程用 `%s.%s` 带前缀。"
                % (名字, 模块中, 模块中, 成员中, 成员中, 模块中, 模块中, 成员中)
            )
    if isinstance(e, AttributeError):
        m = re.search("has no attribute '([^']+)'", str(e))
        属性 = m.group(1) if m else ""
        if 属性 in 库成员反查:
            模块中, 成员中 = 库成员反查[属性]
            # 不再说「被同名变量顶掉」：0.2.1 起用户变量根本顶不掉模块
            # （写 `核数学库 = 5` 是普通变量，`核数学库.核正弦` 仍走 math），
            # 这条归因在现在这个语义下已经不成立了。
            return (
                "`%s` 是「%s」的成员。这里点号前面的对象不是%s ——\n"
                "        检查是不是忘了 `核导入 %s`，或者点号前写错了对象。"
                % (属性, 模块中, 模块中, 模块中)
            )
    return ""


# ---------------------------------------------------------------------------
# 六、编译与执行
# ---------------------------------------------------------------------------


def 编译源码(源码, 文件名, 报告=None, 流=None):
    """返回 (code, 译源码)。失败时已打印错误，code 为 None。"""
    译 = 转译(源码, 文件名, 报告)
    try:
        代码 = compile(译, 文件名, "exec")
    except SyntaxError as e:
        显示语法错误(源码, 译, e, 文件名, 流)
        return None, 译
    except ValueError as e:
        (流 or sys.stderr).write("编译失败：%s\n" % e)
        return None, 译
    return 代码, 译


def _当前脚本目录():
    """记住正在运行的主脚本所在目录，供 .xht 导入器兜底查找。"""
    return getattr(_当前脚本目录, "_值", "")


def _装xht导入器():
    """让 `核导入 工具` 能加载同目录的 工具.xht。

    做法是注册一个 meta path finder：遇到 .xht 文件时，用同一个转译器
    把中文源码转成 Python 再执行，得到的模块和普通 Python 模块一样可用。
    只认 .xht，不影响任何正常导入。
    """
    import importlib.abc
    import importlib.util

    if getattr(_装xht导入器, "_已装", False):
        return
    _装xht导入器._已装 = True

    class 加载器(importlib.abc.Loader):
        def __init__(self, 全路径):
            self.全路径 = 全路径

        def create_module(self, spec):
            return None

        def exec_module(self, module):
            源码 = 读源码(self.全路径)
            译 = 转译(源码, self.全路径, None)
            代码 = compile(译, self.全路径, "exec")
            exec(代码, module.__dict__)

    class 查找器(importlib.abc.MetaPathFinder):
        def find_spec(self, 全名, 搜索路径, 目标=None):
            末名 = 全名.rsplit(".", 1)[-1]
            # 搜索路径为 None 时（顶层导入），兜底再看当前工作目录与脚本目录
            目录集 = list(搜索路径) if 搜索路径 else []
            目录集 += [os.getcwd(), _当前脚本目录()]
            for 目录 in 目录集:
                if not 目录 or not os.path.isdir(目录):
                    continue
                候选 = os.path.join(目录, 末名 + 扩展名)
                if os.path.isfile(候选):
                    return importlib.util.spec_from_loader(
                        全名, 加载器(候选), origin=候选
                    )
            return None

    sys.meta_path.insert(0, 查找器())


def 执行代码(代码, 源码, 文件名, 参数=None, 流=None):
    全局 = {"__name__": "__main__", "__file__": 文件名, "__doc__": None}
    旧参数 = sys.argv
    sys.argv = [文件名] + list(参数 or [])
    # 让脚本所在目录可被导入，并按需把同目录的 .xht 当成模块
    脚本目录 = os.path.dirname(os.path.abspath(文件名)) if 文件名 else ""
    _当前脚本目录._值 = 脚本目录
    _旧路径 = list(sys.path)
    if 脚本目录 and os.path.isdir(脚本目录) and 脚本目录 not in sys.path:
        sys.path.insert(0, 脚本目录)
    _装xht导入器()
    try:
        exec(代码, 全局)
    except SystemExit as e:
        码 = e.code
        if 码 is None:
            return 0
        if isinstance(码, int):
            return 码
        print(码, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断", file=sys.stderr)
        return 130
    except BaseException as e:  # noqa: BLE001 - 用户程序的异常都要接住
        显示运行错误(e, 源码, 文件名, 流)
        return 1
    finally:
        sys.argv = 旧参数
        sys.path[:] = _旧路径
    return 0


def 路径问题(路径):
    """路径不能用时返回一句中文说明；能用时返回空串。

    三个入口（运行/检查/转译）都要先过这一关。以前只有 运行 查了
    os.path.exists，检查与转译直接 读源码(路径) —— 路径写错就甩一段
    FileNotFoundError 的英文 traceback 给用户；而三个入口都没拦目录，
    「核 运行 例子」会得到 PermissionError。项目一直要求错误提示中文化，
    这里补齐。
    """
    if not 路径:
        return "没有给出文件路径。"
    if os.path.isdir(路径):
        return "「%s」是一个目录，不是 %s 源文件。" % (路径, 扩展名)
    if not os.path.exists(路径):
        return "找不到文件：%s" % 路径
    if not os.path.isfile(路径):
        return "「%s」不是普通文件，打不开。" % 路径
    return ""


def 运行文件(路径, 参数=None, 报告路径=None):
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    准备输出()
    准备输入()
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了文件：%s（%s）" % (路径, e), file=sys.stderr)
        return 2
    报告 = 取报告(报告路径 or 默认报告路径(路径))
    try:
        代码, _ = 编译源码(源码, 路径, 报告)
        if 代码 is None:
            return 1
        return 执行代码(代码, 源码, 路径, 参数)
    finally:
        报告.保存()


def 检查文件(路径):
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了文件：%s（%s）" % (路径, e), file=sys.stderr)
        return 2
    报告 = 取报告(默认报告路径(路径))
    try:
        代码, _ = 编译源码(源码, 路径, 报告)
    finally:
        报告.保存()
    if 代码 is None:
        return 1
    print("检查通过：%s" % 路径)
    return 0


def 转译文件(路径, 输出路径=None):
    问题 = 路径问题(路径)
    if 问题:
        print(问题, file=sys.stderr)
        return 2
    try:
        源码 = 读源码(路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了文件：%s（%s）" % (路径, e), file=sys.stderr)
        return 2
    报告 = 取报告(默认报告路径(路径))
    try:
        译 = 转译(源码, 路径, 报告)
    finally:
        报告.保存()
    if 输出路径:
        # 防呆：输出路径和源文件是同一个 —— 那会把用户的 .xht 源码
        # 覆盖成转译后的 Python，源码就没了（实测确实会这样）。
        # 这种时候要求显式加 --覆盖，表示用户真要这么干。
        同文件 = False
        try:
            同文件 = os.path.exists(输出路径) and os.path.samefile(路径, 输出路径)
        except OSError:
            同文件 = os.path.normcase(os.path.abspath(路径)) == os.path.normcase(
                os.path.abspath(输出路径)
            )
        if 同文件 and "--覆盖" not in (sys.argv[1:] or []):
            print(
                "输出路径就是源文件本身：这会把 %s 的源码覆盖成转译后的 Python。\n"
                "        确实要这么做，请加 --覆盖。" % 路径,
                file=sys.stderr,
            )
            return 2
        临时 = 输出路径 + ".tmp"
        try:
            # 原子写：`-o` 的目标往往就是用户自己的文件（也可能就是
            # 源文件本身！），写到一半崩了不能把原文件弄没。
            with open(临时, "w", encoding="utf-8", newline="\n") as f:
                f.write(译)
                f.flush()
                os.fsync(f.fileno())
            os.replace(临时, 输出路径)
        except OSError as e:
            try:
                if os.path.exists(临时):
                    os.remove(临时)
            except OSError:
                pass
            print("写不出文件：%s（%s）" % (输出路径, e.strerror or e), file=sys.stderr)
            return 2
        print("已写出：%s" % 输出路径)
    else:
        准备输出()
        sys.stdout.write(译)
        if not 译.endswith("\n"):
            sys.stdout.write("\n")
    return 0


def 查看报告(路径=None):
    """查看未定义清单。

    带路径时看的是**那个文件所在目录**的清单（和运行时写出的位置一致）；
    不带路径时看当前目录的，并提示别的目录里可能也有。
    """
    报告路径 = 默认报告路径(路径) if 路径 else os.path.join(os.getcwd(), 未定义文件名)
    if not os.path.exists(报告路径):
        print("还没有未定义记录：%s" % 报告路径)
        if not 路径:
            print("提示：清单写在**运行的文件所在目录**下。", file=sys.stderr)
            print("      例如「核 报告 D:\\项目\\a.xht」会去看 D:\\项目\\未定义.txt。",
                  file=sys.stderr)
        return 0
    print("未定义清单：%s\n" % 报告路径)
    # 这份清单是给用户手工编辑的：记事本可能存成带 BOM 的 UTF-8 或 ANSI(GBK)。
    # 以前写死 utf-8 直接 open，读这种文件抛 UnicodeDecodeError，
    # 「核 报告」在终端里甩一段英文 traceback。走读源码的同一套编码探测。
    try:
        内容 = 读源码(报告路径)
    except (OSError, UnicodeDecodeError) as e:
        print("读不了未定义清单：%s（%s）" % (报告路径, e), file=sys.stderr)
        return 2
    sys.stdout.write(内容)
    return 0


# ---------------------------------------------------------------------------
# 七、交互模式
# ---------------------------------------------------------------------------

退出词 = ("核退出", "退出", "exit", "exit()", "quit", "quit()")


def 交互模式():
    报告路径 = os.path.join(os.getcwd(), 未定义文件名)
    报告 = 取报告(报告路径)
    全局 = {"__name__": "__main__"}
    编译命令 = codeop.CommandCompiler()
    缓冲 = []
    # 交互会话里之前已经执行过的源码行。翻译当前这一行时，绑定名必须
    # 连历史一起扫：否则第一行写 `核正弦 = 5`、第二行写 `核说(核正弦)`，
    # 第二行单独扫不到赋值，会把 核正弦 译回 sin，运行时报中文名 NameError。
    # 只累计**真正执行过**的行；语法错误/还没写完的缓冲不算。
    历史 = []
    # 缓冲每次重译都要重算一遍，不能直接往 报告 里累加 —— 见 并入快照
    已计 = {}
    print("%s %s" % (程序名, 版本))
    print("交互模式：输入 核退出 结束\n")
    while True:
        try:
            行 = input("核> " if not 缓冲 else "... ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not 缓冲 and 行.strip() in 退出词:
            break
        if not 缓冲 and not 行.strip():
            continue
        缓冲.append(行)
        源 = "\n".join(缓冲)
        # 每一轮都用一份临时快照：缓冲是「整份重译」，同一个实例会被重复计数
        临时 = 未定义报告(None)
        译 = 源
        try:
            # 绑定名要连「本会话之前执行过的行」一起扫，见 历史 的说明。
            # 只把当前缓冲传给 转译 的话，跨行覆盖内置名（第一行赋值、
            # 第二行使用）仍会被译错。
            历史文本 = "\n".join(历史 + 缓冲)
            译 = 转译(
                源, "<交互>", 临时,
                绑定名=扫绑定名(历史文本),
                定义名=扫定义名(历史文本),
            )
            # 用 "single" 而不是 "exec"：交互模式里敲一个表达式就该看到它的值。
            # exec 模式只执行不回显 —— 用户在 核> 后面写 `1 + 1`、`甲`、
            # `核长度("abc")` 全都没有任何输出，看着像解释器卡住了。
            # "single" 走的正是 Python 自带 REPL 那条路（sys.displayhook 回显），
            # 复合语句照样支持，赋值/定义这类没有值的语句仍然不打印。
            代码 = 编译命令(译, "<交互>", "single")
        except SyntaxError as e:
            显示语法错误(源, 译, e, "<交互>")
            缓冲 = []
            已计 = {}
            continue
        except Exception as e:  # noqa: BLE001
            print("无法转译：%s" % e)
            缓冲 = []
            已计 = {}
            continue
        if 代码 is None:
            # 语句还不完整（比如刚写完 核若 …：），继续攒缓冲
            已计 = 报告.并入快照(临时, 已计)
            continue
        已计 = 报告.并入快照(临时, 已计)
        try:
            exec(代码, 全局)
        except SystemExit:
            break
        except BaseException as e:  # noqa: BLE001
            显示运行错误(e, 源, "<交互>")
        # 这段源码已经真的执行过（哪怕运行到一半抛错），其中的赋值/
        # 定义要留给下一行做绑定判断；语法错误和未完成的缓冲不算。
        历史.extend(缓冲)
        缓冲 = []
        已计 = {}
    报告.保存()
    return 0


# ---------------------------------------------------------------------------
# 八、命令行
# ---------------------------------------------------------------------------

帮助文本 = """%(名)s %(版)s —— 一门中文编程语言（源文件后缀 .%(扩展)s）

用法：
  核                          进入交互模式
  核 文件.%(扩展)s            运行程序
  核 运行 文件.%(扩展)s       运行程序（可带命令行参数）
  核 检查 文件.%(扩展)s       只检查语法，不运行
  核 转译 文件.%(扩展)s       打印转译后的 Python 代码
  核 转译 文件.%(扩展)s -o 输出.py
  核 报告                     查看未定义清单
  核 工坊                     打开图形界面（核工坊，Qt 版）
  核 工坊旧                   打开旧界面（tkinter 版，功能停在 0.0.6）
  核 版本                     查看版本
  核 帮助                     显示本帮助

说明：
  · 中英文符号视同，全角括号、冒号、逗号可以直接写；方头括号【】当方括号 [] 用。
  · 源码里出现、但对照表没有定义的英文写法，会原样交给 Python 执行，
    并记入源文件所在目录的 未定义.txt（交互模式记在当前目录），
    方便以后补进语言。
  · 完整的中英对照见仓库里的 对照表.md；界面里按 帮助 → 语法速查 也能看到。
"""


def 打印帮助():
    print(帮助文本 % {"名": 程序名, "版": 版本, "扩展": 扩展名.lstrip(".")})


def 准备输出():
    """重定向到文件/管道时按 UTF-8 输出，控制台里仍用系统编码。"""
    for 流 in (sys.stdout, sys.stderr):
        try:
            if 流 is None:
                continue
            if 流.isatty():
                流.reconfigure(errors="replace")
                continue
            编码 = (getattr(流, "encoding", "") or "").lower().replace("-", "").replace("_", "")
            if 编码 != "utf8":
                流.reconfigure(encoding="utf-8", errors="replace")
            else:
                流.reconfigure(errors="replace")
        except Exception:
            pass


def 准备输入():
    """把标准输入也改成 UTF-8 读取，否则中文输入会变成乱码。

    问题只在打包后的 exe 上出现：源码运行时 stdin 是 utf-8，
    而 PyInstaller 打出来的 exe 里 stdin 的编码是 **gbk**（跟随系统代码页），
    于是 `说核()` 读到的「小明」被按 GBK 解码成「灏忔槑」。
    只修输出不修输入，用户就会觉得「在核工坊里输入中文是乱码」。

    注意：控制台里（isatty）如果改编码，可能与 Windows 控制台实际代码页
    不一致反而更糟，所以只对「非控制台」（管道/重定向，也就是 GUI 运行时
    的样子）改；控制台里保持系统默认。
    """
    流 = getattr(sys, "stdin", None)
    if 流 is None:
        return
    try:
        if 流.isatty():
            return
        编码 = (getattr(流, "encoding", "") or "").lower().replace("-", "").replace("_", "")
        if 编码 != "utf8":
            流.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def 命令行(argv):
    if not argv:
        return 交互模式()

    首 = argv[0]
    if 首 in ("版本", "--版本", "-v", "--version"):
        print("%s %s" % (程序名, 版本))
        print("Python %s" % sys.version.split()[0])
        return 0
    if 首 in ("帮助", "--帮助", "-h", "--help", "-?", "/?"):
        打印帮助()
        return 0
    if 首 in ("工坊", "界面", "gui", "--gui"):
        # 主推 Qt 版（核工坊Qt）。tkinter 版自 0.0.6 起冻结不更新，
        # 没有代码折叠、版本控制面板、帮助菜单 —— 让「核 工坊」进旧版，
        # 用户会把旧版的缺陷当成新版的缺陷报回来。旧版保留成 工坊旧。
        try:
            import 核工坊Qt
        except Exception as e:  # noqa: BLE001 - 缺 Qt/缺 DLL 都要能退回旧界面
            return _开旧工坊(argv[1:], "Qt 界面打不开（%s）" % e)
        return 核工坊Qt.启动(argv[1:])

    if 首 in ("工坊旧", "界面旧", "gui-tk"):
        return _开旧工坊(argv[1:], None)

    if 首 in ("运行", "run"):
        if len(argv) < 2:
            print("用法：核 运行 文件.%(扩展)s [参数...]" % {"扩展": 扩展名.lstrip(".")}, file=sys.stderr)
            return 2
        return 运行文件(argv[1], argv[2:])

    if 首 in ("检查", "check"):
        if len(argv) < 2:
            print("用法：核 检查 文件%s" % 扩展名, file=sys.stderr)
            return 2
        return 检查文件(argv[1])

    if 首 in ("转译", "translate"):
        if len(argv) < 2:
            print("用法：核 转译 文件%s [-o 输出.py]" % 扩展名, file=sys.stderr)
            return 2
        输出 = None
        if "-o" in argv:
            k = argv.index("-o")
            if k + 1 < len(argv):
                输出 = argv[k + 1]
            else:
                print("-o 后面要跟输出文件路径", file=sys.stderr)
                return 2
        elif len(argv) > 2:
            # 常见误用：把输出路径直接当第二个参数写。
            # 直接忽略会让人以为「写了文件却没生成」，这里给个明确提示。
            多余 = argv[2]
            print(
                "提示：要写出到文件请用 -o，例如 核 转译 %s -o %s"
                % (argv[1], 多余),
                file=sys.stderr,
            )
            print("（当前仍只把结果打印到屏幕）", file=sys.stderr)
        return 转译文件(argv[1], 输出)

    if 首 in ("报告", "report"):
        return 查看报告(argv[1] if len(argv) > 1 else None)

    if 首.lower().endswith(扩展名) or os.path.isfile(首):
        return 运行文件(首, argv[1:])

    if os.path.isdir(首):
        print("「%s」是一个目录，不是 %s 源文件。" % (首, 扩展名), file=sys.stderr)
        print("      例如：核 运行 %s" % os.path.join(首, "某个文件" + 扩展名), file=sys.stderr)
        return 2

    print("不认识的命令：%s" % 首, file=sys.stderr)
    打印帮助()
    return 2


def _开旧工坊(参数, 原因):
    """打开 tkinter 版（保留的后门，不推荐）。"""
    if 原因:
        print("提示：%s" % 原因, file=sys.stderr)
        print("      改用 tkinter 旧界面（功能停在 0.0.6）。", file=sys.stderr)
        print("      想让 Qt 界面能用，请安装 PySide6：", file=sys.stderr)
        print("        py -3 -m pip install PySide6-Essentials", file=sys.stderr)
    try:
        import 核工坊
    except Exception as e:  # noqa: BLE001 - 缺 tkinter/DLL 也要给中文提示
        print("打不开图形界面：%s" % e, file=sys.stderr)
        print(
            "请确认 核工坊Qt.py / 核工坊.py 与 核.py 在同一个文件夹。",
            file=sys.stderr,
        )
        return 1
    return 核工坊.启动(参数)


def 主入口():
    准备输出()
    准备输入()
    return 命令行(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(主入口())

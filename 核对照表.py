# -*- coding: utf-8 -*-
"""核语言对照表：关键词、内置函数、方法、异常、模块与标准库成员。

从 核.py 拆出，纯数据与派生表（模块名校验只依赖标准库）。
核.py 重新导出这里的所有旧名字，调用方不需要改 import。
"""

import re
from 异常边界 import 可恢复异常

# ---------------------------------------------------------------------------
# 一、对照表
# ---------------------------------------------------------------------------

#: 语句关键字。标「补」的是规则表之外、为了让第一版可写而补齐的。
关键词表 = {
    # —— 规则表原有 ——
    "核若": "if",
    "核匹配": "match",
    "核情况": "case",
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
    # —— subprocess.run 的关键字参数 ——
    "核捕获输出": "capture_output",
    "核检查返回码": "check",
    "核文本模式": "text",
}

#: 常见英文关键字参数；出现在 `名字=` 位置且没定义时也要记一笔。
英文参数 = {"end", "sep", "file", "flush", "key", "reverse",
             "capture_output", "check", "text"}

#: 字符串前缀：核"..." 等价于 f"..."
字符串前缀 = "核"

# —— 英文侧清单：用于「中英都认」和识别未定义写法 ——

#: Python 关键字。`match` / `case` 是 3.10+ 的**软关键字** ——
#: `keyword.kwlist` 里没有它们（因为还能当变量名），但写进
#: `核匹配` / `核情况` 的英文值时要算合法，所以手工列在这里。
英文关键词 = set("""
False None True and as assert async await break class continue def del elif else
except finally for from global if import in is lambda nonlocal not or pass raise
return try while with yield
match case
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
    "ModuleNotFoundError": "找不到模块。中文名要先在 pypi映射表里映射；英文名要用 pip install 装上",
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
#: 按用途分组 —— 帮助和对照表按这个分组展示。
#: 分组的键是**中文名**，值是组名；没登记的归「其他」。
模块分组 = {
    # —— 数学 ——
    "核数学库": "数学", "数学库": "数学",
    "核随机库": "数学", "随机库": "数学",
    "核小数库": "数学", "小数库": "数学",
    "核统计库": "数学", "统计库": "数学",
    # —— 文本 ——
    "核正则库": "文本", "正则库": "文本",
    "核JSON库": "文本", "JSON库": "文本",
    "核编码库": "文本", "编码库": "文本",
    "核表格库": "文本", "表格库": "文本",
    # —— 系统 ——
    "核系统库": "系统", "系统库": "系统",
    "核路径库": "系统", "路径库": "系统",
    "核命令行库": "系统", "命令行库": "系统",
    "核时间库": "系统", "时间库": "系统",
    "核日期库": "系统", "日期库": "系统",
    "核子进程库": "系统", "子进程库": "系统",
    "核线程库": "系统", "线程库": "系统",
    "核日志库": "系统", "日志库": "系统",
    "核参数库": "系统", "参数库": "系统",
    "核临时库": "系统", "临时库": "系统",
    "核通配库": "系统", "通配库": "系统",
    "核文件库": "系统", "文件库": "系统",
    "核打包库": "系统", "打包库": "系统",
    # —— 数据 ——
    "核哈希库": "数据", "哈希库": "数据",
    "核数据库": "数据", "数据库": "数据",
    "核迭代库": "数据", "迭代库": "数据",
    "核复制库": "数据", "复制库": "数据",
    "核集合库": "数据", "集合库": "数据",
    "核函数库": "数据", "函数库": "数据",
    # —— 网络 ——
    "核网络库": "网络", "网络库": "网络",
}

#: 分组展示顺序（帮助/对照表用）
模块分组顺序 = ("数学", "文本", "系统", "网络", "数据", "其他")


模块表 = {
    # —— 数学 ——
    "核数学库": "math",
    "核随机库": "random",
    "核小数库": "decimal",
    "核统计库": "statistics",
    # —— 文本 ——
    "核正则库": "re",
    "核JSON库": "json",
    "核编码库": "base64",
    "核表格库": "csv",
    # —— 系统 ——
    "核系统库": "os",
    "核路径库": "os.path",
    "核命令行库": "sys",
    "核时间库": "time",
    "核日期库": "datetime",
    "核子进程库": "subprocess",
    "核线程库": "threading",
    "核日志库": "logging",
    "核参数库": "argparse",
    "核临时库": "tempfile",
    "核通配库": "glob",
    "核文件库": "shutil",
    "核打包库": "zipfile",
    # —— 网络 ——
    "核网络库": "urllib.request",
    # —— 数据 ——
    "核哈希库": "hashlib",
    "核数据库": "sqlite3",
    "核迭代库": "itertools",
    "核复制库": "copy",
    "核集合库": "collections",
    "核函数库": "functools",

    # —— 省写（不带「核」前缀，同样认）——
    "数学库": "math",
    "随机库": "random",
    "小数库": "decimal",
    "统计库": "statistics",
    "正则库": "re",
    "JSON库": "json",
    "编码库": "base64",
    "表格库": "csv",
    "系统库": "os",
    "路径库": "os.path",
    "命令行库": "sys",
    "时间库": "time",
    "日期库": "datetime",
    "子进程库": "subprocess",
    "线程库": "threading",
    "日志库": "logging",
    "参数库": "argparse",
    "临时库": "tempfile",
    "通配库": "glob",
    "文件库": "shutil",
    "打包库": "zipfile",
    "网络库": "urllib.request",
    "哈希库": "hashlib",
    "数据库": "sqlite3",
    "迭代库": "itertools",
    "复制库": "copy",
    "集合库": "collections",
    "函数库": "functools",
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

    # —— re（正则）——
    "核查找全部": "findall",
    "核查找": "search",
    "核匹配串": "match",
    "核替换": "sub",
    "核分割": "split",
    "核编译": "compile",
    "核查找逐个": "finditer",
    "核忽略大小写": "IGNORECASE",
    "核多行模式": "MULTILINE",
    "核点匹配换行": "DOTALL",

    # —— collections（集合）——
    "核计数器": "Counter",
    "核默认字典": "defaultdict",
    "核有序字典": "OrderedDict",
    "核双向队列": "deque",
    "核命名元组": "namedtuple",

    # —— itertools（迭代）——
    "核连成串": "chain",
    "核组合": "combinations",
    "核排列": "permutations",
    "核笛卡尔积": "product",
    "核循环取": "cycle",
    "核按组": "groupby",
    "核切片截取": "islice",
    "核重复": "repeat",
    "核累加": "accumulate",

    # —— functools（函数）——
    "核缓存": "lru_cache",
    "核归约": "reduce",
    "核偏函数": "partial",
    "核逐项包裹": "wraps",
    "核全序": "total_ordering",

    # —— datetime（日期）——
    "核日期": "date",
    "核时间戳": "datetime",
    "核时间差": "timedelta",
    "核时区": "timezone",

    # —— decimal（小数）——
    "核小数": "Decimal",
    "核精确上下文": "getcontext",

    # —— statistics（统计）——
    "核均值": "mean",
    "核中位数": "median",
    "核众数": "mode",
    "核标准差": "stdev",
    "核方差": "variance",

    # —— copy（复制）——
    "核浅复制": "copy",
    "核深复制": "deepcopy",

    # —— subprocess（子进程）——
    "核运行命令": "run",
    "核管道": "PIPE",
    "核调起": "Popen",
    "核检查输出": "check_output",

    # —— threading（线程）——
    "核线程对象": "Thread",
    "核锁": "Lock",
    "核事件": "Event",
    "核当前线程": "current_thread",

    # —— logging（日志）——
    "核日志器": "getLogger",
    "核基本信息": "info",
    "核警告": "warning",
    "核错误级": "error",
    "核调试级": "debug",
    "核基本配置": "basicConfig",

    # —— argparse（参数）——
    "核参数解析器": "ArgumentParser",

    # —— tempfile（临时）——
    "核临时文件": "NamedTemporaryFile",
    "核临时目录": "TemporaryDirectory",
    "核取临时目录": "gettempdir",

    # —— glob（通配）——
    "核通配匹配": "glob",
    "核递归通配": "iglob",

    # —— shutil（文件）——
    "核拷贝文件": "copyfile",
    "核拷贝目录树": "copytree",
    "核移动": "move",
    "核删目录树": "rmtree",
    "核磁盘用量": "disk_usage",

    # —— zipfile（打包）——
    "核压缩包": "ZipFile",

    # —— hashlib（哈希）——
    "核SHA256": "sha256",
    "核MD5": "md5",

    # —— base64（编码）——
    "核编码串": "b64encode",
    "核解码串": "b64decode",
    "核URL编码": "urlsafe_b64encode",

    # —— sqlite3（数据库）——
    "核连数据库": "connect",

    # —— csv（表格）——
    "核读表格": "reader",
    "核写表格": "writer",
    "核字典读表": "DictReader",
    "核字典写表": "DictWriter",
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

    模块实例: dict[str, object] = {}
    for 模块英 in 模块表.values():
        if 模块英 in 模块实例:
            continue
        # 任何一个标准库模块在当前环境里缺失（精简版 Python、被裁剪的
        # PyInstaller 包、某些平台的 ssl 缺失）都不该让整个内核**导入失败** ——
        # 那等于「少一个提示」把整个语言废掉。缺了就跳过，反查表少几条而已。
        try:
            模块实例[模块英] = importlib.import_module(模块英)
        except 可恢复异常:  # noqa: BLE001 - 导入失败只影响提示，不影响功能
            模块实例[模块英] = None
    归属: dict[str, tuple[str, str]] = {}
    for 模块中, 模块英 in 模块表.items():
        # 只认带「核」的全称，省写（数学库 / 随机库）不重复记一遍
        if not 模块中.startswith("核"):
            continue
        模块 = 模块实例.get(模块英)
        if 模块 is None:
            continue
        # 用 `dir(模块)` 而不是 `hasattr(模块, 名字)`：
        #   · `dir()` 只返回名字清单，**不取属性值** —— 所以不会触发
        #     `sys.version_info` 那种「一取就发 DeprecationWarning」的东西
        #   · `hasattr` 会真的 `getattr`，Python 3.12 上每次启动都打一行
        #     `DeprecationWarning: version_info is deprecated`，
        #     用户看到莫名其妙（那是我们自己的探测引起的）
        有 = set(dir(模块))
        for 成员中, 成员英 in 库成员表.items():
            if 成员英 in 有:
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
模块名反查: dict[str, str] = {}
for _中, _英 in 模块表.items():
    全称 = _中 if _中.startswith("核") else "核" + _中
    模块名反查.setdefault(_英, 全称)
    模块名反查[_中] = 全称
del _中, _英

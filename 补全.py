# -*- coding: utf-8 -*-
"""编辑器代码补全的纯逻辑（不依赖 Qt）。

候选词表由两部分拼成：

1. 内核对照表里的中文名与英文名（关键字、内置函数、方法、关键字参数、
   异常类型、标准库模块、库成员）；
2. 当前文档里用 `核定义` / `核类`（含英文 `def` / `class` / `async def`）
   定义的名字，以及 `核从 … 核导入 …`、`核导入 …` / `from … import …`、
   `import …`（含 `核作为` / `as` 别名）导入进来的名字。

只做「前缀匹配」这一种最保守的补全，不猜类型、不读 AST ——
核语言本来就把中英文写法混在一张对照表里，这已经能覆盖绝大多数场景。
真实文件里三引号字符串里的「核定义」只是文字，用 核.扫描行 跳过。
"""

import re

import 核

_词字符 = re.compile(r"[0-9A-Za-z_\u4e00-\u9fff]")
_定义行 = re.compile(
    r"^[ \t\u3000]*(?:(?:核异步|async)[ \t\u3000]+)?"
    r"(?P<种类>核定义|def|核类|class)[ \t\u3000]+(?P<名>[^\s(（:：,，]+)"
)
_导入行 = re.compile(
    r"^[ \t\u3000]*(?:核从|from)[ \t\u3000]+\S+[ \t\u3000]+"
    r"(?:核导入|import)[ \t\u3000]+(?P<名们>.+)$"
)
_导入模块行 = re.compile(
    r"^[ \t\u3000]*(?:核导入|import)[ \t\u3000]+(?P<体>.+)$"
)

#: 内置词表缓存：最近一次的内核对象身份 + 词表。
#: 对照表在进程里不会变（补语言改的是磁盘上的 核.py，要重启才生效），
#: 没必要每敲一个字都重新拼七张表。
#: 以前用 id(内核) 作键、却不持有内核引用：临时内核对象被 GC 后，
#: 新对象可能复用同一个 id，从而拿到上一个内核的词表。这里直接比较
#: `is` 并保留强引用（只留最近一个，内存可忽略）。
_内置缓存内核 = None
_内置缓存词 = ()


def 是词字符(字):
    """这个字符算不算「一个词的一部分」——汉字/字母/数字/下划线。"""
    return bool(字) and _词字符.fullmatch(字) is not None


def 取前缀(行文, 列):
    """取行内光标前连续词字符组成的前缀，返回 (前缀, 起点列)。"""
    列 = max(0, min(int(列), len(行文)))
    起 = 列
    while 起 > 0 and 是词字符(行文[起 - 1]):
        起 -= 1
    return 行文[起:列], 起


def _是标识符(词):
    return bool(词) and all(是词字符(字) for 字 in 词)


def 内置词表(内核=None):
    """内核对照表里的全部可输入名字（中英文都算），去重、保序。"""
    global _内置缓存内核, _内置缓存词
    内核 = 内核 if 内核 is not None else 核
    if 内核 is _内置缓存内核:
        return _内置缓存词
    词 = []
    见 = set()
    for 表名 in (
        "关键词表", "函数表", "方法表", "参数表",
        "异常表", "模块表", "库成员表",
    ):
        表 = getattr(内核, 表名, None)
        if not isinstance(表, dict):
            continue
        for 中, 英 in 表.items():
            for 项 in (中, 英):
                if isinstance(项, str) and _是标识符(项) and 项 not in 见:
                    见.add(项)
                    词.append(项)
    缓 = tuple(词)
    _内置缓存内核 = 内核
    _内置缓存词 = 缓
    return 缓


def _导入成员名(文本):
    """从 `甲, 乙 核作为 丙` / `(甲,\n乙)` 里拆出绑定名。"""
    名们 = []
    for 段 in re.split(r"[,，]", 文本 or ""):
        片段 = 段.strip().strip("()（）").strip().split()
        if not 片段:
            continue
        if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
            名 = 片段[2]
        else:
            名 = 片段[0].lstrip("*")
        if 名 and 名 != "*" and _是标识符(名):
            名们.append(名)
    return 名们


def _括号未闭合(文本):
    return (文本.count("(") + 文本.count("（")
            > 文本.count(")") + 文本.count("）"))


def 文档定义名(文本):
    """当前文档里定义的函数/类名，以及从别处导入的名字。"""
    名们 = []
    见 = set()

    def 加(名):
        if _是标识符(名) and 名 not in 见:
            见.add(名)
            名们.append(名)

    起始引号 = None
    待续导入 = None
    续导入 = False
    续模块 = False
    for 行 in (文本 or "").splitlines():
        _, 注释起, 未闭合 = 核.扫描行(行, 起始引号)
        在串里 = 起始引号 is not None
        起始引号 = 未闭合
        if 在串里:
            continue
        码 = 行[:注释起] if 注释起 is not None and 注释起 >= 0 else 行
        if 续导入:
            # `核从 工具 核导入 甲, \` 这种显式反斜杠续行：上一行
            # 结尾的 `\` 已把语句续到本行，本行整行都是导入成员。
            去 = 码.rstrip()
            有续 = 去.endswith("\\")
            if 有续:
                去 = 去[:-1]
            for 名 in _导入成员名(re.split(r"[;；]", 去, 1)[0]):
                加(名)
            续导入 = 有续
            continue
        if 续模块:
            去 = 码.rstrip()
            有续 = 去.endswith("\\")
            if 有续:
                去 = 去[:-1]
            for 段 in re.split(r"[,，]", re.split(r"[;；]", 去, 1)[0]):
                片段 = 段.strip().strip("()（）").strip().split()
                if not 片段:
                    continue
                if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
                    名 = 片段[2]
                else:
                    名 = 片段[0].split(".")[0]
                加(名)
            续模块 = 有续
            continue
        if 待续导入 is not None:
            待续导入 += "\n" + 码
            if ")" in 码 or "）" in 码 or not _括号未闭合(待续导入):
                # 收尾行可能跟在同一行的分号后面接别的语句：
                # `）; 丙 = 1` —— 分号后的内容不是导入成员。
                for 名 in _导入成员名(re.split(r"[;；]", 待续导入, 1)[0]):
                    加(名)
                待续导入 = None
            continue
        m = _定义行.match(码)
        if m:
            加(m.group("名"))
            continue
        m = _导入行.match(码)
        if m:
            体 = m.group("名们")
            去 = 体.rstrip()
            if _括号未闭合(体):
                待续导入 = 体
            elif 去.endswith("\\"):
                for 名 in _导入成员名(re.split(r"[;；]", 去[:-1], 1)[0]):
                    加(名)
                续导入 = True
            else:
                # 分号（含全角）后的赋值等语句不是导入成员，不能整段拿去拆
                for 名 in _导入成员名(re.split(r"[;；]", 体, 1)[0]):
                    加(名)
            continue
        m = _导入模块行.match(码)
        if m:
            体 = m.group("体")
            去尾 = 体.rstrip()
            有续 = 去尾.endswith("\\")
            首体 = 去尾[:-1] if 有续 else 体
            # `import os; import sys` / `核导入 核数学库; 核导入 核时间库`
            # 也要把分号后的模块收进来；但 `import os; x = 1` 里的 `x`
            # 不是导入名，后续分句必须自己以导入关键字开头才算。
            for 序, 语句 in enumerate(re.split(r"[;；]", 首体)):
                语句 = 语句.strip()
                if 序 > 0 and not re.match(r"^(?:核导入|import)\s+", 语句):
                    continue
                语句 = re.sub(r"^\s*(?:核导入|import)\s+", "", 语句).strip()
                for 段 in re.split(r"[,，]", 语句):
                    片段 = 段.strip().strip("()（）").strip().split()
                    if not 片段:
                        continue
                    # `核导入 工具` 绑定模块名；`核导入 核数学库 核作为 数`
                    # 绑定别名；`import os.path` 绑定顶层包 `os`。
                    if len(片段) >= 3 and 片段[1] in ("核作为", "as"):
                        名 = 片段[2]
                    else:
                        名 = 片段[0].split(".")[0]
                    加(名)
            if 有续:
                续模块 = True
            continue
    if 待续导入 is not None:
        for 名 in _导入成员名(待续导入):
            加(名)
    return 名们


def 候选(文本, 前缀, 内核=None, 上限=40):
    """按前缀给出候选词，最长不超过 `上限` 个。

    · 前缀为空（Ctrl+Space 手动触发）时先列当前文档定义的函数/类，再补内置词表；
    · 中文前缀按原文比较；ASCII 前缀不区分大小写（大小写混写更顺手）；
    · 完全等于前缀的词不列出（已经打完了，没有补的意义）。
    """
    # 文档里自己定义的函数/类排在前面：空前缀手动呼出时前 40 个总能看见
    # 用户刚写的定义，不会被几百个内置词淹没（前缀非空时下面还会按长度重排）。
    定义 = 文档定义名(文本)
    池 = list(定义)
    已有 = set(池)
    for 词 in 内置词表(内核):
        if 词 not in 已有:
            已有.add(词)
            池.append(词)
    if not 前缀:
        return 池[:上限]
    低 = 前缀.lower() if 前缀.isascii() else None
    命中 = []
    见 = set()
    for 词 in 池:
        if 词 == 前缀:
            continue
        if 低 is not None:
            ok = 词.isascii() and 词.lower().startswith(低)
        else:
            ok = 词.startswith(前缀)
        if ok and 词 not in 见:
            见.add(词)
            命中.append(词)
    # 短的在前：打「核」时先看到「核若」「核说」，而不是一整排长名字
    命中.sort(key=lambda w: (len(w), w.lower()))
    return 命中[:上限]